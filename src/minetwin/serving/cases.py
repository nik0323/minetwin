"""Casos económicos que pide la API: cola de un hilo y resultados en la base (tarea 8.1, ADR-036).

Un caso rehace el plan del escenario `sgs` con otros supuestos entre los mismos rajos anidados
(`minetwin.economics.plan`), igual que la sensibilidad del pipeline. No vuelve a optimizar los
rajos ni a simular el riesgo.

La cola vive en el proceso: la API debe correr con un solo proceso.
"""

import hashlib
import json
import math
import threading
import uuid
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from typing import Any, Final

import pandas as pd
from sqlalchemy import Engine, delete, func, insert, select, update

from minetwin.config import CaseLimitsConfig, EconomicsConfig, GeometConfig, MinePlanConfig
from minetwin.economics.npv import irr, payback_years
from minetwin.economics.plan import (
    CASE_BENCH_COLUMNS,
    CASE_BLOCK_COLUMNS,
    CaseInputs,
    PlanCase,
    base_case,
    case_years,
    solve_case,
)
from minetwin.serving.database import current_load, reading, translated_errors
from minetwin.serving.queries import InvalidFilterError, NotFoundError
from minetwin.serving.schema import economics_run, load_info, plan_case_bench, plan_case_block
from minetwin.utils.logging import get_logger

_LOG = get_logger(__name__)
_PENDING: Final = ("queued", "running")


class QueueFullError(RuntimeError):
    """Hay demasiados casos en espera."""


@dataclass(frozen=True)
class CaseModel:
    """Datos y configuración de una carga, para resolver casos.

    Attributes:
        load_id: huella de la carga.
        inputs: tablas de casos.
        economics: `configs/economics.yaml` con que se calcularon.
        geomet: `configs/geomet.yaml`, ídem.
        config: `configs/mine_plan.yaml`, ídem.
    """

    load_id: str
    inputs: CaseInputs
    economics: EconomicsConfig
    geomet: GeometConfig
    config: MinePlanConfig

    @property
    def base(self) -> PlanCase:
        """Supuestos vigentes."""
        return base_case(self.economics, self.config)


def _number(value: float) -> float | None:
    """JSON no tiene NaN ni infinito."""
    return value if math.isfinite(value) else None


def case_result(model: CaseModel, case: PlanCase) -> dict[str, Any]:
    """Resuelve un caso.

    Args:
        model: datos de la carga.
        case: supuestos.

    Returns:
        `feasible` y, si algún bloque paga la planta, el VAN y la inversión (USD), TIR (fracción),
        años, toneladas, factor de ingreso del rajo final y el flujo de cada año.
    """
    args = (model.economics, model.geomet, model.config)
    plan = solve_case(model.inputs, case, *args)
    if plan is None:
        return {"feasible": False}
    years = case_years(model.inputs, case, plan, *args)
    return {
        "feasible": True,
        "npv_usd": plan.npv_usd,
        "irr": _number(irr(plan.cash_usd)),
        "payback_years": _number(payback_years(plan.cash_usd, plan.wait + plan.plant_start)),
        "operating_years": plan.operating_years,
        "revenue_factor": model.config.nested.revenue_factors[plan.bounds[-1]],
        "phases": len(plan.bounds),
        "ore_t": float(years["ore_t"].sum()),
        "total_t": float(years["rock_t"].sum()),
        "years": years.to_dict("records"),
    }


class CaseRunner:
    """Recibe casos, los resuelve de a uno y guarda el resultado."""

    def __init__(self, engine: Engine, limits: CaseLimitsConfig, timeout_s: int) -> None:
        """Prepara la cola; no se conecta todavía.

        Args:
            engine: motor de la base, con permiso para escribir en `app`.
            limits: cola y casos guardados.
            timeout_s: tiempo máximo de cada consulta (s).
        """
        self.engine = engine
        self.limits = limits
        self._timeout_s = timeout_s
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="casos")
        self._lock = threading.Lock()
        self._recovered = False
        self._model: CaseModel | None = None

    def close(self) -> None:
        """Termina el caso en curso y descarta los que esperan."""
        self._pool.shutdown(wait=True, cancel_futures=True)

    def model(self) -> CaseModel:
        """Datos de la carga vigente; se leen una vez por carga."""
        with reading(self.engine, self._timeout_s) as connection:
            load_id = current_load(connection)
            known = self._model
            if known is not None and known.load_id == load_id:
                return known
            config = connection.execute(select(load_info.c.config)).scalar_one()
            b, r = plan_case_block.c, plan_case_bench.c
            blocks = select(*(b[c] for c in CASE_BLOCK_COLUMNS)).order_by(b.id)
            benches = select(*(r[c] for c in CASE_BENCH_COLUMNS)).order_by(r.shell, r.bench)
            tables = CaseInputs(
                pd.DataFrame(connection.execute(blocks).all(), columns=list(CASE_BLOCK_COLUMNS)),
                pd.DataFrame(connection.execute(benches).all(), columns=list(CASE_BENCH_COLUMNS)),
            )
        model = CaseModel(
            load_id,
            tables,
            EconomicsConfig.model_validate(config["economics"]),
            GeometConfig.model_validate(config["geomet"]),
            MinePlanConfig.model_validate(config["mine_plan"]),
        )
        self._model = model
        return model

    def submit(self, changes: Mapping[str, float]) -> dict[str, Any]:
        """Encola un caso, o devuelve el mismo si ya se pidió con estos datos.

        Args:
            changes: supuestos distintos de los vigentes, con los nombres de `PlanCase`.

        Returns:
            Fila de `economics_run`.

        Raises:
            InvalidFilterError: si un supuesto sale de su rango.
            QueueFullError: si hay demasiados en espera.
            DataUnavailableError: si la base no responde o no tiene datos.
        """
        for name, value in changes.items():
            low, high = self.limits.ranges[name]
            if not low <= value <= high:
                raise InvalidFilterError(f"{name} debe estar entre {low:g} y {high:g}")
        model = self.model()
        params = {**asdict(model.base), **{k: float(v) for k, v in changes.items()}}
        key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
        table = economics_run.c
        same = (table.load_id == model.load_id, table.params_key == key)
        with self._lock, translated_errors():
            self._recover()
            with self.engine.begin() as connection:
                connection.execute(delete(economics_run).where(*same, table.status == "failed"))
                found = connection.execute(select(economics_run).where(*same)).mappings().first()
                if found is not None:
                    return dict(found)
                waiting = connection.execute(
                    select(func.count()).where(table.status.in_(_PENDING))
                ).scalar_one()
                if waiting >= self.limits.max_queued:
                    raise QueueFullError("hay demasiados casos en espera: prueba en unos segundos")
                run_id = uuid.uuid4()
                row = connection.execute(
                    insert(economics_run)
                    .values(
                        id=run_id,
                        load_id=model.load_id,
                        params=params,
                        params_key=key,
                        status="queued",
                    )
                    .returning(economics_run)
                ).mappings()
                created = dict(row.one())
                old = (
                    select(table.id)
                    .where(table.status.not_in(_PENDING))
                    .order_by(table.created_at.desc())
                    .offset(self.limits.max_stored)
                )
                connection.execute(delete(economics_run).where(table.id.in_(old)))
        self._pool.submit(self._run, run_id, model, PlanCase(**params))
        return created

    def get(self, run_id: uuid.UUID) -> dict[str, Any]:
        """Estado y resultado de un caso.

        Raises:
            NotFoundError: si no existe o ya se borró.
            DataUnavailableError: si la base no responde.
        """
        with self._lock, translated_errors():
            self._recover()
        with reading(self.engine, self._timeout_s) as connection:
            query = select(economics_run).where(economics_run.c.id == run_id)
            found = connection.execute(query).mappings().first()
        if found is None:
            raise NotFoundError(f"no hay un caso {run_id}")
        return dict(found)

    def _recover(self) -> None:
        """Al arrancar, los casos pendientes son de un proceso que ya no existe."""
        if self._recovered:
            return
        self._finish(economics_run.c.status.in_(_PENDING), "failed", error="la API se reinició")
        self._recovered = True

    def _finish(self, where: Any, status: str, **values: Any) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                update(economics_run)
                .where(where)
                .values(status=status, finished_at=func.now(), **values)
            )

    def _run(self, run_id: uuid.UUID, model: CaseModel, case: PlanCase) -> None:
        """Resuelve un caso en el hilo de trabajo; nunca lanza."""
        mine = economics_run.c.id == run_id
        try:
            with self.engine.begin() as connection:
                connection.execute(update(economics_run).where(mine).values(status="running"))
            self._finish(mine, "done", result=case_result(model, case))
        except Exception as exc:
            _LOG.error("caso_fallido", run_id=str(run_id), exc_info=exc)
            try:
                self._finish(mine, "failed", error="error al resolver el caso")
            except Exception as also:
                _LOG.error("caso_sin_registrar", run_id=str(run_id), exc_info=also)
