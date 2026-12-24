"""Plan minero sobre rajos anidados, y casos económicos que lo rehacen en segundos (6.3 y 8.1).

El plan se elige entre todas las combinaciones de rajo final, fases, desfase y margen mínimo
(ADR-030). Para eso no hacen falta los bloques: basta la roca, el mineral y el valor por incremento
de rajo y banco (`UnitTable`).

Un caso (`PlanCase`) cambia el precio, los costos, la inversión, el descuento o las capacidades y
elige de nuevo el plan entre los mismos rajos. `CaseInputs` guarda lo mínimo para armar su
`UnitTable`: la usan la sensibilidad del pipeline y la API, que así dan el mismo resultado.
"""

from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd

from minetwin.config import (
    EconomicsConfig,
    FinanceConfig,
    GeometConfig,
    MinePlanConfig,
    ScheduleConfig,
)
from minetwin.economics.npv import discount_factors, initial_capex
from minetwin.economics.pit_io import FloatArray, block_margins, scaled_costs
from minetwin.economics.schedule import per_year, phase_sums, split_phases, yearly_shares

CASE_BLOCK_COLUMNS: Final = ("shell", "bench", "tonnes", "au_gpt", "as_ppm")
CASE_BENCH_COLUMNS: Final = ("shell", "bench", "rock_t", "haul_usd")


@dataclass(frozen=True)
class UnitTable:
    """Cantidades por incremento de rajo anidado y banco (banco 0 = el más alto).

    Attributes:
        rock_t: roca (t) `(rajos, bancos)`.
        haul_usd: costo de extraerla (USD) `(rajos, bancos)`.
        ore_t: mineral (t) `(rajos, bancos, márgenes mínimos)`.
        gain_usd: margen de planta (USD) `(rajos, bancos, márgenes mínimos)`.
    """

    rock_t: FloatArray
    haul_usd: FloatArray
    ore_t: FloatArray
    gain_usd: FloatArray


@dataclass(frozen=True)
class MinePlan:
    """Un plan minero.

    Attributes:
        bounds: rajo anidado que cierra cada fase.
        lag: desfase entre fases (bancos).
        prestrip: con la planta llena, se sigue sacando estéril de otras fases.
        level: posición del margen mínimo en la lista de la configuración.
        shares: fracción de cada banco extraída cada año de mina `(años, fases, bancos)`.
        wait: años desde el primer gasto hasta que la mina empieza a mover roca.
        plant_start: años de mina antes de que parta la planta; lo que sale antes no se procesa.
        operating_years: años desde que parte la planta; el último cuenta según lo que ocupa de la
            capacidad.
        cash_usd: flujo de cada año, desde el primer gasto hasta el cierre (USD).
        npv_usd: VAN (USD).
    """

    bounds: tuple[int, ...]
    lag: int
    prestrip: bool
    level: int
    shares: FloatArray
    wait: int
    plant_start: int
    operating_years: float
    cash_usd: FloatArray
    npv_usd: float


@dataclass(frozen=True)
class CaseInputs:
    """Lo que un caso económico necesita de los bloques.

    Attributes:
        blocks: bloques que podrían ir a planta, con `CASE_BLOCK_COLUMNS`: rajo anidado y banco
            en que salen, toneladas, ley de Au (g/t) y As (ppm).
        benches: `CASE_BENCH_COLUMNS`: roca (t) y costo de extraerla (USD) de cada incremento
            de rajo y banco, con todas las combinaciones, ordenadas por rajo y banco.
    """

    blocks: pd.DataFrame
    benches: pd.DataFrame


@dataclass(frozen=True)
class PlanCase:
    """Supuestos de un caso económico.

    Attributes:
        price_usd_oz: precio del Au (USD/oz).
        cost_factor: factor sobre los costos de mina, planta y G&A.
        capex_factor: factor sobre la inversión inicial.
        discount_rate: tasa de descuento anual (fracción).
        plant_mt_y: capacidad de planta (Mt/año).
        mining_mt_y: capacidad de mina (Mt/año).
        max_benches_y: bancos que una fase puede bajar en un año (entero).
    """

    price_usd_oz: float
    cost_factor: float
    capex_factor: float
    discount_rate: float
    plant_mt_y: float
    mining_mt_y: float
    max_benches_y: float


def base_case(economics: EconomicsConfig, config: MinePlanConfig) -> PlanCase:
    """Caso con los supuestos vigentes de la configuración."""
    return PlanCase(
        price_usd_oz=economics.revenue.price_usd_oz,
        cost_factor=1.0,
        capex_factor=1.0,
        discount_rate=config.finance.discount_rate,
        plant_mt_y=config.schedule.plant_mt_y,
        mining_mt_y=config.schedule.mining_mt_y,
        max_benches_y=config.schedule.max_benches_y,
    )


def evaluate_plan(
    table: UnitTable,
    bounds: tuple[int, ...],
    lag: int,
    prestrip: bool,
    level: int,
    schedule: ScheduleConfig,
    finance: FinanceConfig,
    capex_factor: float = 1.0,
) -> MinePlan:
    """Programa un plan y calcula su VAN.

    Args:
        table: cantidades por incremento de rajo y banco.
        bounds: rajo anidado que cierra cada fase.
        lag: desfase entre fases (bancos).
        prestrip: con la planta llena, seguir sacando estéril de otras fases.
        level: posición del margen mínimo.
        schedule: capacidades.
        finance: inversión y descuento.
        capex_factor: factor sobre la inversión inicial.

    Returns:
        Plan con su flujo y su VAN.
    """
    rock = phase_sums(table.rock_t, bounds)
    ore = phase_sums(table.ore_t[:, :, level], bounds)
    shares = yearly_shares(
        rock,
        ore,
        lag,
        prestrip,
        schedule.mining_mt_y * 1e6,
        schedule.plant_mt_y * 1e6,
        schedule.max_benches_y,
    )
    costs = per_year(shares, phase_sums(table.haul_usd, bounds) + finance.sustaining_usd_t * rock)
    gain = per_year(shares, phase_sums(table.gain_usd[:, :, level], bounds))
    capex = initial_capex(schedule.plant_mt_y, schedule.mining_mt_y, finance)
    plant, mine = (capex_factor * part for part in capex)
    closure = finance.closure_usd_t * float(rock.sum())
    first = int(np.argmax(gain > 0))
    last = max(
        float((shares[-1] * rock).sum()) / (schedule.mining_mt_y * 1e6),
        float((shares[-1] * ore).sum()) / (schedule.plant_mt_y * 1e6),
    )
    options = []
    for start in range(first, min(first + schedule.plant_start_options, len(gain))):
        wait = max(1, finance.build_years - start)
        cash = np.zeros(wait + len(gain) + 1)
        cash[wait - 1] = -mine
        cash[wait + start - finance.build_years : wait + start] -= plant / finance.build_years
        cash[wait:-1] -= costs
        cash[wait + start : -1] += gain[start:]
        cash[-1] = -closure
        npv = float(cash @ discount_factors(finance.discount_rate, len(cash)))
        years = len(gain) - start - 1 + min(last, 1.0)
        options.append(
            MinePlan(bounds, lag, prestrip, level, shares, wait, start, years, cash, npv)
        )
    return max(options, key=lambda plan: plan.npv_usd)


def best_plans(
    table: UnitTable,
    schedule: ScheduleConfig,
    finance: FinanceConfig,
    capex_factor: float = 1.0,
) -> dict[int, MinePlan]:
    """Mejor plan para cada rajo final.

    Args:
        table: cantidades por incremento de rajo y banco.
        schedule: capacidades y alternativas.
        finance: inversión y descuento.
        capex_factor: factor sobre la inversión inicial.

    Returns:
        Rajo final → plan de mayor VAN. Sin los rajos vacíos.
    """
    ore = np.cumsum(table.ore_t[:, :, 0].sum(axis=1))
    out: dict[int, MinePlan] = {}
    for final in np.flatnonzero(np.diff(ore, prepend=0.0) > 0).tolist():
        # Un margen mínimo que no deja mineral no es un plan.
        levels = np.flatnonzero(table.ore_t[: final + 1].sum(axis=(0, 1)) > 0).tolist()
        cuts = {split_phases(ore, final, n + 1) for n in range(schedule.max_phases)}
        plans = [
            evaluate_plan(table, bounds, lag, prestrip, level, schedule, finance, capex_factor)
            for bounds in sorted(cuts)
            # Con una sola fase no hay desfase ni otra fase que adelantar.
            for lag in (schedule.lag_benches if len(bounds) > 1 else (0,))
            for prestrip in ((False, True) if len(bounds) > 1 else (False,))
            for level in levels
        ]
        out[final] = max(plans, key=lambda plan: plan.npv_usd)
    return out


def _applied(
    case: PlanCase, economics: EconomicsConfig, config: MinePlanConfig
) -> tuple[EconomicsConfig, ScheduleConfig, FinanceConfig]:
    """Configuración con los supuestos del caso."""
    revenue = economics.revenue.model_copy(update={"price_usd_oz": case.price_usd_oz})
    costs = scaled_costs(economics.costs, case.cost_factor)
    schedule = config.schedule.model_copy(
        update={
            "plant_mt_y": case.plant_mt_y,
            "mining_mt_y": case.mining_mt_y,
            "max_benches_y": int(case.max_benches_y),
        }
    )
    finance = config.finance.model_copy(update={"discount_rate": case.discount_rate})
    return economics.model_copy(update={"revenue": revenue, "costs": costs}), schedule, finance


def _case_table(
    inputs: CaseInputs,
    case: PlanCase,
    economics: EconomicsConfig,
    geomet: GeometConfig,
    schedule: ScheduleConfig,
) -> UnitTable:
    """Cantidades por incremento de rajo y banco con los supuestos ya aplicados en `economics`."""
    shape = (int(inputs.benches["shell"].max()) + 1, int(inputs.benches["bench"].max()) + 1)
    columns = {
        c: inputs.blocks[c].to_numpy(dtype=np.float64) for c in ("tonnes", "au_gpt", "as_ppm")
    }
    unit = inputs.blocks["shell"].to_numpy(np.int64) * shape[1] + inputs.blocks["bench"].to_numpy(
        np.int64
    )
    margin = np.nan_to_num(block_margins(columns["as_ppm"], columns["au_gpt"], economics, geomet))
    levels = schedule.min_margin_usd_t
    ore = np.zeros((*shape, len(levels)))
    gain = np.zeros_like(ore)
    for c, minimum in enumerate(levels):
        use = margin > minimum
        for out, weights in ((ore, columns["tonnes"]), (gain, columns["tonnes"] * margin)):
            total = np.bincount(unit[use], weights=weights[use], minlength=shape[0] * shape[1])
            out[:, :, c] = total.reshape(shape)
    rock, haul = (
        inputs.benches[c].to_numpy(dtype=np.float64).reshape(shape) for c in ("rock_t", "haul_usd")
    )
    return UnitTable(rock, haul * case.cost_factor, ore, gain)


def solve_case(
    inputs: CaseInputs,
    case: PlanCase,
    economics: EconomicsConfig,
    geomet: GeometConfig,
    config: MinePlanConfig,
) -> MinePlan | None:
    """Plan de mayor VAN de un caso, entre los mismos rajos anidados.

    Args:
        inputs: tablas de casos.
        case: supuestos.
        economics: `configs/economics.yaml` vigente al calcular las tablas.
        geomet: `configs/geomet.yaml`, ídem.
        config: `configs/mine_plan.yaml`, ídem.

    Returns:
        Plan, o `None` si con esos supuestos ningún bloque paga la planta.
    """
    if inputs.blocks.empty:
        return None
    varied, schedule, finance = _applied(case, economics, config)
    table = _case_table(inputs, case, varied, geomet, schedule)
    plans = best_plans(table, schedule, finance, case.capex_factor)
    return max(plans.values(), key=lambda plan: plan.npv_usd) if plans else None


def case_years(
    inputs: CaseInputs,
    case: PlanCase,
    plan: MinePlan,
    economics: EconomicsConfig,
    geomet: GeometConfig,
    config: MinePlanConfig,
) -> pd.DataFrame:
    """Movimiento y flujo de cada año del plan de un caso.

    Args:
        inputs: tablas de casos.
        case: supuestos.
        plan: salida de `solve_case` con esos supuestos.
        economics: `configs/economics.yaml`.
        geomet: `configs/geomet.yaml`.
        config: `configs/mine_plan.yaml`.

    Returns:
        `year` (1 = primer gasto), `rock_t`, `ore_t`, `cash_usd` y `cumulative_npv_usd`.
    """
    varied, schedule, _ = _applied(case, economics, config)
    table = _case_table(inputs, case, varied, geomet, schedule)
    years = len(plan.cash_usd)
    out = pd.DataFrame({"year": np.arange(1, years + 1), "rock_t": 0.0, "ore_t": 0.0})
    rock = per_year(plan.shares, phase_sums(table.rock_t, plan.bounds))
    ore = per_year(plan.shares, phase_sums(table.ore_t[:, :, plan.level], plan.bounds))
    ore[: plan.plant_start] = 0.0  # lo que sale antes de que parta la planta no se procesa
    out.loc[plan.wait : years - 2, "rock_t"] = rock
    out.loc[plan.wait : years - 2, "ore_t"] = ore
    out["cash_usd"] = plan.cash_usd
    out["cumulative_npv_usd"] = np.cumsum(
        plan.cash_usd * discount_factors(case.discount_rate, years)
    )
    return out
