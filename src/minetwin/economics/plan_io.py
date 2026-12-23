"""Rajos anidados, plan minero y distribución del VAN: tablas y reporte (tarea 6.3, ADR-030).

Usa las mismas entradas y la misma grilla que el rajo de la 6.2 (`minetwin.economics.pit_io`) y los
mismos cuatro escenarios. Para cada uno:

1. optimiza un rajo por factor de ingreso;
2. prueba todas las combinaciones de rajo final, fases, desfase y margen mínimo, y se queda con
   la de mayor VAN;
3. evalúa ese plan, sin cambiarlo, con cada realización de la SGS y cada trayectoria de precio.

Salidas: gold `nested_pits`, `mine_plan`, `plan_summary`, `npv_distribution`, `plan_sensitivity`,
`plan_surface` y `reports/plan_minero.md`.
"""

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
from scipy.sparse import csr_array

from minetwin.block_model.resources import GRAMS_PER_OZ
from minetwin.config import (
    EconomicsConfig,
    FinanceConfig,
    GeometConfig,
    MinePlanConfig,
    ScheduleConfig,
    find_project_root,
    load_mine_plan_config,
)
from minetwin.economics.block_value import fixed_cost, grade_value
from minetwin.economics.npv import (
    NpvRisk,
    annual_volatility,
    discount_factors,
    initial_capex,
    irr,
    npv_risk,
    payback_years,
    price_paths,
)
from minetwin.economics.pit_io import (
    SCENARIO_LABELS,
    SCENARIOS,
    BoolArray,
    FloatArray,
    IntArray,
    PitGrid,
    PitInputs,
    build_pit_grid,
    find_pit,
    fmt,
    load_pit_project,
    markdown_table,
    over_arsenic_limit,
    pit_surface,
    plant_margins,
    scaled_costs,
    slope_offsets,
)
from minetwin.economics.schedule import per_year, phase_sums, split_phases, yearly_shares
from minetwin.geology.contrast_io import PRICES_TABLE
from minetwin.geomet.geomet_io import DISCLAIMER
from minetwin.geomet.recovery import gold_recovery
from minetwin.io.parquet import write_parquet_atomic
from minetwin.utils.seeds import derive_seed

NESTED_TABLE: Final = "nested_pits"
PLAN_TABLE: Final = "mine_plan"
SUMMARY_TABLE: Final = "plan_summary"
DISTRIBUTION_TABLE: Final = "npv_distribution"
SENSITIVITY_TABLE: Final = "plan_sensitivity"
SURFACE_TABLE: Final = "plan_surface"
TABLES: Final = (
    NESTED_TABLE,
    PLAN_TABLE,
    SUMMARY_TABLE,
    DISTRIBUTION_TABLE,
    SENSITIVITY_TABLE,
    SURFACE_TABLE,
)
REPORT_NAME: Final = "plan_minero.md"
SENSITIVITY_SCENARIO: Final = "sgs"
"""Escenario de la sensibilidad: diseñar con la media de la SGS da el mayor valor esperado (6.2)."""
RISKS: Final = ("total", "grade", "price")
PARAMETERS: Final = (
    "price_usd_oz",
    "cost_factor",
    "capex_factor",
    "discount_rate",
    "plant_mt_y",
    "mining_mt_y",
    "max_benches_y",
)
BINS: Final = 60
"""Intervalos aproximados del histograma del VAN."""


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
class PlanResult:
    """Tablas del plan y datos para el reporte.

    Attributes:
        nested: tabla `nested_pits`.
        plan: tabla `mine_plan`.
        summary: tabla `plan_summary`.
        distribution: tabla `npv_distribution`.
        sensitivity: tabla `plan_sensitivity`.
        surface: tabla `plan_surface`.
        volatility: volatilidad anual del precio (fracción).
    """

    nested: pd.DataFrame
    plan: pd.DataFrame
    summary: pd.DataFrame
    distribution: pd.DataFrame
    sensitivity: pd.DataFrame
    surface: pd.DataFrame
    volatility: float


def nested_shells(
    inputs: PitInputs,
    grid: PitGrid,
    economics: EconomicsConfig,
    geomet: GeometConfig,
    source: str,
    saleable: BoolArray,
    factors: Sequence[float],
) -> IntArray:
    """Rajo más chico que contiene cada bloque de rajo.

    Args:
        inputs: bloques del modelo.
        grid: grilla de rajo.
        economics: `configs/economics.yaml`.
        geomet: `configs/geomet.yaml`.
        source: leyes de diseño (`ok` o `sgs`).
        saleable: bloques que se pueden vender.
        factors: factores de ingreso, crecientes.

    Returns:
        Índice del factor por bloque de rajo, con la forma de la grilla; `len(factors)` si ningún
        rajo lo saca.
    """
    offsets = slope_offsets(grid, economics)
    shell = np.full(grid.shape, len(factors), dtype=np.int64)
    # Del mayor al menor: con el precio más alto, cada rajo queda dentro del siguiente.
    within = grid.rock_t > 0
    for k in range(len(factors) - 1, -1, -1):
        price = economics.revenue.price_usd_oz * factors[k]
        revenue = economics.revenue.model_copy(update={"price_usd_oz": price})
        varied = economics.model_copy(update={"revenue": revenue})
        margin = plant_margins(inputs, inputs.grades[source], varied, geomet)
        within = find_pit(inputs, grid, margin, saleable, offsets, within).mined
        shell[within] = k
    return shell


def unit_table(
    inputs: PitInputs,
    grid: PitGrid,
    shell: IntArray,
    shells: int,
    margin_usd_t: FloatArray,
    saleable: BoolArray,
    min_margin_usd_t: Sequence[float],
) -> UnitTable:
    """Agrega roca, mineral y valor por incremento de rajo y banco.

    Args:
        inputs: bloques del modelo.
        grid: grilla de rajo.
        shell: salida de `nested_shells`.
        shells: número de rajos anidados.
        margin_usd_t: margen de planta por bloque del modelo (USD/t; NaN = sin ley).
        saleable: bloques que se pueden vender.
        min_margin_usd_t: márgenes mínimos para ir a planta (USD/t).

    Returns:
        Tabla de unidades.
    """
    benches = grid.shape[2]
    depth = np.broadcast_to(np.arange(benches)[::-1], grid.shape)
    unit = np.where(shell < shells, shell * benches + depth, -1)
    size = shells * benches
    mined = unit >= 0

    def by_cell(values: FloatArray) -> FloatArray:
        total = np.bincount(unit[mined], weights=values[mined], minlength=size)
        return np.asarray(total, dtype=np.float64).reshape(shells, benches)

    where = unit.ravel()[grid.cell]
    margin = np.nan_to_num(margin_usd_t)
    can = grid.in_rock & inputs.classified & saleable & (where >= 0)
    ore = np.zeros((shells, benches, len(min_margin_usd_t)))
    gain = np.zeros_like(ore)
    for c, minimum in enumerate(min_margin_usd_t):
        use = can & (margin > minimum)
        for out, weights in ((ore, inputs.tonnes), (gain, inputs.tonnes * margin)):
            out[:, :, c] = np.bincount(where[use], weights=weights[use], minlength=size).reshape(
                shells, benches
            )
    return UnitTable(by_cell(grid.rock_t), by_cell(grid.mining_usd), ore, gain)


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


def _nested_rows(
    name: str,
    table: UnitTable,
    ounces: FloatArray,
    plans: dict[int, MinePlan],
    best: MinePlan,
    economics: EconomicsConfig,
    config: MinePlanConfig,
) -> list[dict[str, object]]:
    """Filas de `nested_pits`: un rajo por factor de ingreso, con dos secuencias de referencia."""
    rows: list[dict[str, object]] = []
    benches = table.rock_t.shape[1]
    ore = np.cumsum(table.ore_t[:, :, 0].sum(axis=1))
    for final, plan in plans.items():
        distinct = tuple(k for k in plans if k <= final)
        cases = {
            "phased": evaluate_plan(
                table, distinct, benches, False, 0, config.schedule, config.finance
            ),
            "level": evaluate_plan(table, (final,), 0, False, 0, config.schedule, config.finance),
        }
        total = float(table.rock_t[: final + 1].sum())
        factor = config.nested.revenue_factors[final]
        value = table.gain_usd[: final + 1, :, 0].sum() - table.haul_usd[: final + 1].sum()
        rows.append(
            {
                "scenario": name,
                "revenue_factor": factor,
                "price_usd_oz": economics.revenue.price_usd_oz * factor,
                "total_t": total,
                "ore_t": float(ore[final]),
                "strip_ratio": (total - float(ore[final])) / float(ore[final]),
                "recovered_ounces": float(ounces[: final + 1].sum()),
                "value_usd": float(value),
                "npv_phased_usd": cases["phased"].npv_usd,
                "npv_level_usd": cases["level"].npv_usd,
                "npv_plan_usd": plan.npv_usd,
                "phase": best.bounds.index(final) + 1 if final in best.bounds else 0,
            }
        )
    return rows


@dataclass(frozen=True)
class _Yearly:
    """Un plan llevado a años de mina; antes de que parta la planta no hay mineral."""

    rock_t: FloatArray
    ore_t: FloatArray
    au_gpt: FloatArray
    ounces: FloatArray  # onzas recuperadas (años, realizaciones)
    design_ounces: FloatArray


def _yearly(
    plan: MinePlan,
    inputs: PitInputs,
    grid: PitGrid,
    shell: IntArray,
    source: str,
    saleable: BoolArray,
    minimum: float,
    economics: EconomicsConfig,
    geomet: GeometConfig,
) -> _Yearly:
    """Reparte la roca, el mineral y las onzas de cada realización entre los años del plan."""
    phases, benches = plan.shares.shape[1:]
    units = phases * benches
    phase = np.searchsorted(plan.bounds, shell)  # igual a `phases` fuera del rajo final
    depth = np.broadcast_to(np.arange(benches)[::-1], grid.shape)
    unit = np.where(phase < phases, phase * benches + depth, -1)
    mined = unit >= 0

    def spread(values: FloatArray) -> FloatArray:
        """De `(unidades, ...)` a `(años, ...)`."""
        return per_year(plan.shares, values.reshape(phases, benches, *values.shape[1:]))

    rock = np.bincount(unit[mined], weights=grid.rock_t[mined], minlength=units)

    margin = np.nan_to_num(plant_margins(inputs, inputs.grades[source], economics, geomet))
    where = unit.ravel()[grid.cell]
    ore = grid.in_rock & inputs.classified & saleable & (margin > minimum) & (where >= 0)
    tonnes, at = inputs.tonnes[ore], where[ore]
    recovered = tonnes * gold_recovery(inputs.as_ppm[ore], geomet.recovery) / GRAMS_PER_OZ
    grade = inputs.grades[source][ore]
    rows = np.flatnonzero(ore[inputs.classified])
    simulated = inputs.realizations[rows].astype(np.float64)
    to_unit = csr_array((recovered, (at, np.arange(len(at)))), shape=(units, len(at)))

    processed = np.arange(len(plan.shares)) >= plan.plant_start

    def yearly(values: FloatArray) -> FloatArray:
        return processed * spread(np.bincount(at, weights=values, minlength=units))

    rock_y, ore_y, metal = spread(rock), yearly(tonnes), yearly(tonnes * grade)
    return _Yearly(
        rock_y,
        ore_y,
        np.divide(metal, ore_y, out=np.full(len(ore_y), np.nan), where=ore_y > 0),
        processed[:, None] * spread(np.asarray(to_unit @ simulated)),
        yearly(recovered * grade),
    )


def _plan_rows(
    name: str, plan: MinePlan, yearly: _Yearly, config: MinePlanConfig
) -> list[dict[str, object]]:
    """Filas de `mine_plan`: un año por fila, del primer gasto al cierre."""
    start = plan.wait + plan.plant_start
    factors = discount_factors(config.finance.discount_rate, len(plan.cash_usd))
    total = np.cumsum(plan.cash_usd * factors)
    percentiles = np.percentile(yearly.ounces, [10, 50, 90], axis=1)
    rows: list[dict[str, object]] = []
    for k, cash in enumerate(plan.cash_usd):
        year = k - plan.wait
        operating = 0 <= year < len(yearly.rock_t)
        rows.append(
            {
                "scenario": name,
                "year": k + 1,
                "stage": "preproduccion" if k < start else "operacion" if operating else "cierre",
                "rock_t": float(yearly.rock_t[year]) if operating else 0.0,
                "ore_t": float(yearly.ore_t[year]) if operating else 0.0,
                "au_gpt": float(yearly.au_gpt[year]) if operating else np.nan,
                "recovered_ounces": float(yearly.design_ounces[year]) if operating else 0.0,
                **{
                    f"recovered_ounces_p{p}": float(row[year]) if operating else 0.0
                    for p, row in zip((10, 50, 90), percentiles, strict=True)
                },
                "cash_usd": float(cash),
                "cumulative_npv_usd": float(total[k]),
            }
        )
    return rows


def _risk(
    plan: MinePlan,
    yearly: _Yearly,
    economics: EconomicsConfig,
    config: MinePlanConfig,
    prices: FloatArray,
) -> NpvRisk:
    """VAN del plan fijo en cada combinación de ley y precio."""
    years, wait = len(plan.cash_usd), plan.wait
    ounces = np.zeros((years, yearly.ounces.shape[1]))
    ounces[wait:-1] = yearly.ounces
    revenue = economics.revenue
    net_share = revenue.payable * (1 - revenue.royalty)
    # Lo que no es venta de oro: el flujo del plan sin los ingresos de sus leyes de diseño.
    costs = -plan.cash_usd.copy()
    costs[wait:-1] += (
        yearly.design_ounces * net_share * (revenue.price_usd_oz - revenue.refining_usd_oz)
    )
    return npv_risk(
        ounces,
        prices[:years],
        revenue.price_usd_oz,
        revenue.refining_usd_oz,
        net_share,
        costs,
        discount_factors(config.finance.discount_rate, years),
    )


def _summary_row(
    name: str,
    plan: MinePlan,
    yearly: _Yearly,
    risk: NpvRisk,
    economics: EconomicsConfig,
    geomet: GeometConfig,
    config: MinePlanConfig,
    last_price_usd_oz: float,
) -> dict[str, object]:
    """Fila de `plan_summary`."""
    schedule, finance = config.schedule, config.finance
    minimum = schedule.min_margin_usd_t[plan.level]
    clean = np.zeros(1)  # sin As
    per_gram = grade_value(gold_recovery(clean, geomet.recovery), economics.revenue)
    fixed = fixed_cost(clean, geomet.penalty.mass_pull, economics.revenue, economics.costs)
    ore_t, rock_t = float(yearly.ore_t.sum()), float(yearly.rock_t.sum())
    row: dict[str, object] = {
        "scenario": name,
        "revenue_factor": config.nested.revenue_factors[plan.bounds[-1]],
        "phases": len(plan.bounds),
        "lag_benches": plan.lag,
        "min_margin_usd_t": minimum,
        "cutoff_gpt": float((fixed + minimum)[0] / per_gram[0]),
        "total_t": rock_t,
        "ore_t": ore_t,
        "strip_ratio": (rock_t - ore_t) / ore_t,
        "au_gpt": float(np.nansum(yearly.au_gpt * yearly.ore_t)) / ore_t,
        "recovered_ounces": float(yearly.design_ounces.sum()),
        "operating_years": plan.operating_years,
        "prestrip": plan.prestrip,
        "plant_use": float(yearly.ore_t.sum()) / (plan.operating_years * schedule.plant_mt_y * 1e6),
        "plant_start_year": plan.wait + plan.plant_start + 1,
        "capex_usd": sum(initial_capex(schedule.plant_mt_y, schedule.mining_mt_y, finance)),
        "npv_usd": plan.npv_usd,
        "irr": irr(plan.cash_usd),
        "payback_years": payback_years(plan.cash_usd, plan.wait + plan.plant_start),
        "last_price_usd_oz": last_price_usd_oz,
        "npv_mean_usd": float(risk.total.mean()),
        "negative_share": float((risk.total < 0).mean()),
        "grade_share": risk.grade_share,
        "price_share": risk.price_share,
    }
    for kind in RISKS:
        for p, value in zip(
            (10, 50, 90), np.percentile(getattr(risk, kind), [10, 50, 90]), strict=True
        ):
            row[f"npv_{kind}_p{p}_usd"] = float(value)
    return row


def _distribution(name: str, risk: NpvRisk) -> pd.DataFrame:
    """Histograma del VAN con los mismos intervalos para las tres fuentes de riesgo.

    Lo que cae fuera del rango central (99 %) se suma a los intervalos de los extremos. El cero es
    siempre un borde, para separar los planes que pierden de los que ganan.
    """
    low, high = np.percentile(risk.total, [0.5, 99.5])
    width = max(high - low, 1.0) / BINS
    edges = width * np.arange(np.floor(low / width), np.ceil(high / width) + 1)
    frames = []
    for kind in RISKS:
        values = np.clip(getattr(risk, kind).ravel(), edges[0], edges[-1])
        count, _ = np.histogram(values, bins=edges)
        frames.append(
            pd.DataFrame(
                {
                    "scenario": name,
                    "risk": kind,
                    "low_usd": edges[:-1],
                    "high_usd": edges[1:],
                    "share": count / len(values),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def _current(parameter: str, economics: EconomicsConfig, config: MinePlanConfig) -> float:
    return {
        "price_usd_oz": economics.revenue.price_usd_oz,
        "discount_rate": config.finance.discount_rate,
        "plant_mt_y": config.schedule.plant_mt_y,
        "mining_mt_y": config.schedule.mining_mt_y,
        "max_benches_y": config.schedule.max_benches_y,
    }.get(parameter, 1.0)


def _sensitivity(
    base: MinePlan,
    shell: IntArray,
    inputs: PitInputs,
    grid: PitGrid,
    economics: EconomicsConfig,
    geomet: GeometConfig,
    config: MinePlanConfig,
) -> pd.DataFrame:
    """Mejor plan con cada valor alternativo, entre los mismos rajos anidados."""
    saleable = np.ones(len(inputs.tonnes), dtype=np.bool_)
    source = SCENARIOS[SENSITIVITY_SCENARIO][0]

    def solve(parameter: str, value: float) -> MinePlan:
        varied, on, schedule, finance, capex_factor = (
            economics,
            grid,
            config.schedule,
            config.finance,
            1.0,
        )
        if parameter == "price_usd_oz":
            revenue = economics.revenue.model_copy(update={"price_usd_oz": value})
            varied = economics.model_copy(update={"revenue": revenue})
        elif parameter == "cost_factor":
            costs = scaled_costs(economics.costs, value)
            varied = economics.model_copy(update={"costs": costs})
            on = replace(grid, mining_usd=grid.mining_usd * value)
        elif parameter == "capex_factor":
            capex_factor = value
        elif parameter == "discount_rate":
            finance = finance.model_copy(update={"discount_rate": value})
        else:
            schedule = schedule.model_copy(update={parameter: value})
        table = unit_table(
            inputs,
            on,
            shell,
            len(config.nested.revenue_factors),
            plant_margins(inputs, inputs.grades[source], varied, geomet),
            saleable,
            schedule.min_margin_usd_t,
        )
        plans = best_plans(table, schedule, finance, capex_factor)
        return max(plans.values(), key=lambda plan: plan.npv_usd)

    rows = []
    for parameter in PARAMETERS:
        current = _current(parameter, economics, config)
        cases = [(current, base)]
        cases += [(v, solve(parameter, v)) for v in getattr(config.sensitivity, parameter)]
        rows += [
            {
                "parameter": parameter,
                "value": value,
                "current": value == current,
                "npv_usd": plan.npv_usd,
                "irr": irr(plan.cash_usd),
                "revenue_factor": config.nested.revenue_factors[plan.bounds[-1]],
                "years": plan.operating_years,
            }
            for value, plan in sorted(cases, key=lambda case: case[0])
        ]
    return pd.DataFrame(rows)


def build_plans(
    inputs: PitInputs,
    grid: PitGrid,
    economics: EconomicsConfig,
    geomet: GeometConfig,
    config: MinePlanConfig,
    prices: pd.Series,
    seed: int,
) -> PlanResult:
    """Rajos anidados, plan de cada escenario y su riesgo.

    Args:
        inputs: bloques del modelo.
        grid: grilla de rajo.
        economics: `configs/economics.yaml`.
        geomet: `configs/geomet.yaml`.
        config: `configs/mine_plan.yaml`.
        prices: precio mensual del Au (USD/oz), con índice de fechas.
        seed: semilla global.

    Returns:
        Tablas del plan, sin los escenarios en que ningún rajo paga su desmonte.

    Raises:
        ValueError: si la serie de precios es más corta que la ventana.
    """
    factors = config.nested.revenue_factors
    thresholds = config.schedule.min_margin_usd_t
    volatility = annual_volatility(
        prices, config.price_risk.window_years, config.price_risk.horizon_years
    )
    too_high = over_arsenic_limit(inputs, geomet)
    nested: list[dict[str, object]] = []
    rows: list[dict[str, object]] = []
    summary: list[dict[str, object]] = []
    distribution: list[pd.DataFrame] = []
    mined: dict[str, BoolArray] = {}
    labels: dict[str, IntArray] = {}
    sensitivity = pd.DataFrame()
    for name, (source, unsaleable) in SCENARIOS.items():
        saleable = ~too_high if unsaleable else np.ones(len(too_high), dtype=np.bool_)
        shell = nested_shells(inputs, grid, economics, geomet, source, saleable, factors)
        margin = plant_margins(inputs, inputs.grades[source], economics, geomet)
        table = unit_table(inputs, grid, shell, len(factors), margin, saleable, thresholds)
        plans = best_plans(table, config.schedule, config.finance)
        if not plans:
            continue
        best = max(plans.values(), key=lambda plan: plan.npv_usd)
        recovery = gold_recovery(inputs.as_ppm, geomet.recovery)
        ounces = unit_table(
            replace(inputs, tonnes=inputs.tonnes * np.nan_to_num(recovery) / GRAMS_PER_OZ),
            grid,
            shell,
            len(factors),
            np.where(margin > 0, inputs.grades[source], np.nan),
            saleable,
            (0.0,),
        ).gain_usd[:, :, 0]
        nested += _nested_rows(name, table, ounces, plans, best, economics, config)
        yearly = _yearly(
            best,
            inputs,
            grid,
            shell,
            source,
            saleable,
            thresholds[best.level],
            economics,
            geomet,
        )
        rows += _plan_rows(name, best, yearly, config)
        # Mismos precios en todos los escenarios: sus diferencias no son ruido.
        paths = price_paths(
            economics.revenue.price_usd_oz,
            volatility,
            len(best.cash_usd),
            config.price_risk.paths,
            derive_seed(seed, "price_paths"),
        )
        risk = _risk(best, yearly, economics, config, paths)
        last_price = float(prices.dropna().iloc[-1])
        summary.append(
            _summary_row(name, best, yearly, risk, economics, geomet, config, last_price)
        )
        distribution.append(_distribution(name, risk))
        mined[name] = shell <= best.bounds[-1]
        labels[name] = np.where(mined[name], np.searchsorted(best.bounds, shell) + 1, 0)
        if name == SENSITIVITY_SCENARIO:
            sensitivity = _sensitivity(best, shell, inputs, grid, economics, geomet, config)
    if not summary:
        empty = pd.DataFrame({"scenario": pd.Series(dtype=object)})
        return PlanResult(empty, empty, empty, empty, empty, empty, volatility)
    return PlanResult(
        pd.DataFrame(nested),
        pd.DataFrame(rows),
        pd.DataFrame(summary),
        pd.concat(distribution, ignore_index=True),
        sensitivity,
        pit_surface(mined, grid, labels),
        volatility,
    )


def result_frames(result: PlanResult) -> tuple[pd.DataFrame, ...]:
    """Tablas gold de un resultado, en el orden de `TABLES`."""
    return (
        result.nested,
        result.plan,
        result.summary,
        result.distribution,
        result.sensitivity,
        result.surface,
    )


def plan_label(parameter: str, value: float) -> str:
    """Rótulo de un valor de la sensibilidad, p. ej. `Descuento 8 %`.

    Args:
        parameter: uno de `PARAMETERS`.
        value: valor del parámetro.

    Returns:
        Texto para tablas y figuras.
    """
    if parameter == "price_usd_oz":
        return f"Precio {fmt(value)} USD/oz"
    if parameter == "discount_rate":
        return f"Descuento {100 * value:g} %"
    if parameter == "max_benches_y":
        return f"{value:g} bancos por fase y año"
    if parameter in ("plant_mt_y", "mining_mt_y"):
        return f"{'Planta' if parameter == 'plant_mt_y' else 'Mina'} {value:g} Mt/año"
    name = "Costos" if parameter == "cost_factor" else "Inversión"
    return f"{name} {100 * (value - 1):+.0f} %" if value != 1 else f"{name} base"


def build_plan_report(
    result: PlanResult, economics: EconomicsConfig, config: MinePlanConfig
) -> str:
    """Reporte Markdown del plan.

    Args:
        result: salida de `build_plans`.
        economics: `configs/economics.yaml`.
        config: `configs/mine_plan.yaml`.

    Returns:
        Texto de `reports/plan_minero.md`.
    """
    schedule, finance = config.schedule, config.finance
    rows = {str(x["scenario"]): x for x in result.summary.to_dict("records")}

    def f(name: str, column: str, scale: float = 1.0, digits: int = 0) -> str:
        return fmt(float(rows[name][column]) / scale, digits)

    def band(name: str, kind: str) -> str:
        p10, p50, p90 = (f(name, f"npv_{kind}_p{p}_usd", 1e6) for p in (10, 50, 90))
        return f"{p50} ({p10} a {p90})"

    title = "# Rajos anidados, plan minero y VAN (tarea 6.3)"
    if not rows:
        return f"{title}\n\n> **{DISCLAIMER}.**\n\nNingún rajo paga su desmonte.\n"
    main_row = SENSITIVITY_SCENARIO if SENSITIVITY_SCENARIO in rows else next(iter(rows))
    base = result.nested[result.nested["scenario"] == main_row]
    sections = [
        title,
        f"> **{DISCLAIMER}.** VAN antes de impuestos y en moneda constante. Ritmo, inversión, "
        "costos, precio y talud son supuestos, y todo el recurso es Inferido: esto no sustenta una "
        "decisión de inversión.",
        "## Método\n\n"
        "**Rajos anidados.** El rajo óptimo de la 6.2 con el precio multiplicado por factores de "
        f"{config.nested.revenue_factors[0]:g} a {config.nested.revenue_factors[-1]:g}.\n\n"
        f"**Plan.** Planta de {schedule.plant_mt_y:g} Mt/año, mina de {schedule.mining_mt_y:g} "
        f"Mt/año y hasta {schedule.max_benches_y} bancos por fase y año. Se prueban todas las "
        f"combinaciones de rajo final, 1 a {schedule.max_phases} fases, desfase, destape "
        "adelantado y margen mínimo, y se elige la de mayor VAN (ADR-030). Es una búsqueda entre "
        "planes, no un óptimo demostrado.\n\n"
        f"**Inversión.** {f(main_row, 'capex_usd', 1e6)} MUSD iniciales, más "
        f"{finance.sustaining_usd_t:g} USD/t movida para sostener y {finance.closure_usd_t:g} para "
        f"el cierre. La mina parte antes que la planta, que toma {finance.build_years} años de "
        "construcción y se pone en marcha cuando da el mayor VAN; el mineral que sale antes se "
        f"pierde. Descuento de {100 * finance.discount_rate:g} %.\n\n"
        f"**Riesgo.** Cada plan, sin cambiarlo, con cada realización de ley y "
        f"{fmt(config.price_risk.paths)} trayectorias de precio. El precio es un paseo aleatorio "
        f"con media de {fmt(economics.revenue.price_usd_oz)} USD/oz y volatilidad de "
        f"{100 * result.volatility:.1f} % anual, medida en {config.price_risk.window_years} años "
        "del Pink Sheet (nominal). El último precio de la serie es "
        f"{f(main_row, 'last_price_usd_oz')} USD/oz: partir de ahí daría un "
        "VAN mayor. La distribución es asimétrica: pocos precios muy altos suben la media, y por "
        "eso el VAN mediano queda bajo el del caso base.",
        "## Plan de cada escenario\n\n"
        + markdown_table(
            [
                "Escenario",
                "Factor de ingreso",
                "Fases",
                "Corte sin As (g/t)",
                "Mineral (Mt)",
                "Estéril/mineral",
                "koz recuperables",
                "Años",
                "VAN (MUSD)",
                "TIR (%)",
                "Recuperación (años)",
            ],
            [
                [
                    SCENARIO_LABELS[name],
                    f(name, "revenue_factor", 1, 2),
                    f(name, "phases"),
                    f(name, "cutoff_gpt", 1, 2),
                    f(name, "ore_t", 1e6, 1),
                    f(name, "strip_ratio", 1, 1),
                    f(name, "recovered_ounces", 1e3),
                    f(name, "operating_years", 1, 1),
                    f(name, "npv_usd", 1e6),
                    f(name, "irr", 0.01, 1),
                    f(name, "payback_years", 1, 1),
                ]
                for name in rows
            ],
        )
        + "\n\nCon las leyes de diseño de cada escenario y el precio base. Un VAN negativo "
        "rinde menos que la tasa de descuento: no se haría.",
        "## Riesgo del VAN\n\n"
        + markdown_table(
            [
                "Escenario",
                "Ley y precio, P50 (P10 a P90)",
                "Solo ley",
                "Solo precio",
                "Prob. de VAN negativo (%)",
                "Varianza por precio (%)",
                "Varianza por ley (%)",
            ],
            [
                [
                    SCENARIO_LABELS[name],
                    *(band(name, kind) for kind in RISKS),
                    f(name, "negative_share", 0.01),
                    f(name, "price_share", 0.01),
                    f(name, "grade_share", 0.01, 1),
                ]
                for name in rows
            ],
        )
        + "\n\nMUSD. El plan no se adapta: con precios bajos una mina real recortaría o cerraría, "
        "y con altos crecería. Eso exagera las pérdidas y se queda corto en las ganancias.",
        f"## Rajos anidados ({SCENARIO_LABELS[main_row]})\n\n"
        + markdown_table(
            [
                "Factor",
                "Mineral (Mt)",
                "Estéril/mineral",
                "Valor sin descontar (MUSD)",
                "VAN fase por fase",
                "VAN banco a banco",
                f"VAN mejor plan (hasta {schedule.max_phases} fases)",
                "Fase",
            ],
            [
                [
                    f"{float(row['revenue_factor']):.2f}",
                    fmt(float(row["ore_t"]) / 1e6, 1),
                    fmt(float(row["strip_ratio"]), 1),
                    *(
                        fmt(float(row[c]) / 1e6)
                        for c in ("value_usd", "npv_phased_usd", "npv_level_usd", "npv_plan_usd")
                    ),
                    str(row["phase"] or "—"),
                ]
                for row in base.to_dict("records")
            ],
        )
        + "\n\nFase por fase: cada rajo anidado es una fase y se terminan en orden. Banco a banco: "
        "todo el rajo a la vez. Ambos con la ley de corte marginal; el mejor plan puede exigir un "
        f"margen mínimo, pero tiene a lo más {schedule.max_phases} fases. Fase por fase lo supera "
        "en algunos rajos porque usa muchas más, quizá muy angostas para operar.",
        f"## Sensibilidad ({SCENARIO_LABELS[SENSITIVITY_SCENARIO]})\n\n"
        + markdown_table(
            ["Caso", "VAN (MUSD)", "TIR (%)", "Factor de ingreso", "Años"],
            [
                [
                    plan_label(str(row["parameter"]), float(row["value"]))
                    + (" (vigente)" if row["current"] else ""),
                    fmt(float(row["npv_usd"]) / 1e6),
                    fmt(100 * float(row["irr"]), 1),
                    f"{float(row['revenue_factor']):.2f}",
                    fmt(float(row["years"]), 1),
                ]
                for row in result.sensitivity.to_dict("records")
            ],
        )
        + "\n\nUn parámetro a la vez, eligiendo de nuevo el plan entre los mismos rajos anidados.",
        "## Qué no incluye\n\n"
        "- Impuestos, financiamiento, capital de trabajo y valor de rescate.\n"
        "- Acopios: el mineral bajo el margen mínimo se pierde, y la planta para cuando le "
        "falta.\n"
        "- Costos fijos por año: con la planta a media carga el costo real por tonelada subiría.\n"
        "- Rampas, ancho mínimo de fase, dilución y pérdidas de minado.\n"
        "- Riesgo de terreno, densidad, recuperación, As, costos e inversión en la distribución.",
    ]
    return "\n\n".join(sections) + "\n"


def write_plans(root: Path) -> PlanResult:
    """Lee las entradas gold, arma los planes y escribe tablas y reporte.

    Args:
        root: raíz del repositorio.

    Returns:
        Tablas del plan.

    Raises:
        FileNotFoundError: si falta alguna entrada.
        ValueError: si las entradas no calzan entre sí o la serie de precios es muy corta.
    """
    p = load_pit_project(root)
    config = load_mine_plan_config(root / "configs" / "mine_plan.yaml")
    path = p.gold / f"{PRICES_TABLE}.parquet"
    if not path.is_file():
        raise FileNotFoundError(f"falta {path}: corre antes `make contrast`")
    prices = pd.read_parquet(path).set_index("month")["gold_usd_oz"]
    grid = build_pit_grid(p.inputs, p.terrain, p.economics)
    result = build_plans(p.inputs, grid, p.economics, p.geomet, config, prices, p.seed)
    for name, frame in zip(TABLES, result_frames(result), strict=True):
        write_parquet_atomic(frame, p.gold / f"{name}.parquet")
    p.reports.mkdir(parents=True, exist_ok=True)
    (p.reports / REPORT_NAME).write_text(
        build_plan_report(result, p.economics, config), encoding="utf-8", newline="\n"
    )
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make plan`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una entrada o no corresponde.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.economics.plan_io",
        description="Rajos anidados, plan minero y VAN → reports/plan_minero.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        result = write_plans(root)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for row in result.summary.to_dict("records"):
        print(
            f"plan {row['scenario']}: {fmt(float(row['ore_t']) / 1e6, 1)} Mt en "
            f"{fmt(float(row['operating_years']), 1)} años, VAN {fmt(float(row['npv_usd']) / 1e6)} "
            f"MUSD, prob. de VAN negativo {fmt(100 * float(row['negative_share']))} %"
        )
    print(f"reporte en reports/{REPORT_NAME}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
