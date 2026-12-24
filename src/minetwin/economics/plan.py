"""Plan minero sobre rajos anidados, y casos que lo rehacen en segundos (6.3, 6.5 y 8.1).

El plan se elige entre todas las combinaciones de rajo final, fases, desfase y margen mínimo
(ADR-030), por su VAN después de impuestos (ADR-038). Para eso no hacen falta los bloques: basta la
roca, el mineral y el valor por incremento de rajo y banco (`UnitTable`).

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
    FixedCostsConfig,
    GeometConfig,
    MinePlanConfig,
    ScheduleConfig,
)
from minetwin.economics.npv import discount_factors, initial_capex
from minetwin.economics.pit_io import FloatArray, block_margins, scaled_costs
from minetwin.economics.schedule import per_year, phase_sums, split_phases, yearly_shares
from minetwin.economics.taxes import TaxRules, depreciation, tax_rules, yearly_taxes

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
        sales_usd: ventas de cada año, desde el primer gasto hasta el cierre, netas de los cargos
            de la fundición (USD). Igual largo tienen las series que siguen.
        costs_usd: mina, planta, gastos generales, sostenimiento y cierre (USD).
        capex_usd: inversión inicial (USD).
        private_royalty_usd: regalía privada (USD).
        mining_royalty_usd: royalty minero (USD).
        income_tax_usd: impuesto de primera categoría (USD).
        cash_usd: flujo después de impuestos (USD).
        npv_usd: VAN después de impuestos (USD).
        npv_pretax_usd: VAN del mismo plan antes de royalty minero e impuesto a la renta (USD).
    """

    bounds: tuple[int, ...]
    lag: int
    prestrip: bool
    level: int
    shares: FloatArray
    wait: int
    plant_start: int
    operating_years: float
    sales_usd: FloatArray
    costs_usd: FloatArray
    capex_usd: FloatArray
    private_royalty_usd: FloatArray
    mining_royalty_usd: FloatArray
    income_tax_usd: FloatArray
    cash_usd: FloatArray
    npv_usd: float
    npv_pretax_usd: float

    @property
    def pretax_usd(self) -> FloatArray:
        """Flujo de cada año antes de royalty minero e impuesto a la renta (USD)."""
        return self.cash_usd + self.mining_royalty_usd + self.income_tax_usd

    def depreciation_usd(self, terms: "PlanTerms") -> tuple[FloatArray, FloatArray]:
        """Depreciación normal y acelerada de cada año (USD)."""
        years, start = len(self.cash_usd), self.wait + self.plant_start
        total = float(self.capex_usd.sum())
        normal, fast = (depreciation(total, start, life, years - 2, years) for life in terms.lives)
        return normal, fast


@dataclass(frozen=True)
class PlanTerms:
    """Supuestos con que se evalúa un plan.

    Attributes:
        schedule: capacidades y alternativas.
        finance: inversión y descuento.
        fixed: parte de los costos que se paga con la planta a media carga.
        rules: impuestos.
        lives: vida útil normal y acelerada de la inversión (años).
        processing_usd_t: costo de planta a plena carga (USD/t procesada).
        ga_usd_t: gastos generales a plena carga (USD/t procesada).
        private_royalty: regalía privada sobre las ventas (fracción).
        capex_factor: factor sobre la inversión inicial.
    """

    schedule: ScheduleConfig
    finance: FinanceConfig
    fixed: FixedCostsConfig
    rules: TaxRules
    lives: tuple[int, int]
    processing_usd_t: float
    ga_usd_t: float
    private_royalty: float
    capex_factor: float = 1.0


def plan_terms(
    economics: EconomicsConfig, config: MinePlanConfig, capex_factor: float = 1.0
) -> PlanTerms:
    """Supuestos desde la configuración.

    Args:
        economics: `configs/economics.yaml`.
        config: `configs/mine_plan.yaml`.
        capex_factor: factor sobre la inversión inicial.
    """
    return PlanTerms(
        config.schedule,
        config.finance,
        config.fixed_costs,
        tax_rules(config.tax),
        (config.tax.depreciation_years, config.tax.accelerated_years),
        economics.costs.processing_usd_t,
        economics.costs.ga_usd_t,
        economics.revenue.royalty,
        capex_factor,
    )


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
    terms: PlanTerms,
) -> MinePlan:
    """Programa un plan y calcula su VAN después de impuestos.

    Los costos por tonelada valen con la planta llena; si falta mineral, se paga igual su parte
    fija: los gastos generales desde que parte la mina y los de planta desde que parte la planta.

    Args:
        table: cantidades por incremento de rajo y banco.
        bounds: rajo anidado que cierra cada fase.
        lag: desfase entre fases (bancos).
        prestrip: con la planta llena, seguir sacando estéril de otras fases.
        level: posición del margen mínimo.
        terms: salida de `plan_terms`.

    Returns:
        Plan con su flujo y su VAN.
    """
    schedule, finance = terms.schedule, terms.finance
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
    plant, mine = (terms.capex_factor * part for part in capex)
    closure = finance.closure_usd_t * float(rock.sum())
    first = int(np.argmax(gain > 0))
    last = max(
        float((shares[-1] * rock).sum()) / (schedule.mining_mt_y * 1e6),
        float((shares[-1] * ore).sum()) / (schedule.plant_mt_y * 1e6),
        float(shares[-1].sum(axis=1).max()) / schedule.max_benches_y,
    )
    ore_y = per_year(shares, ore)
    # Toneladas de planta llena; el último año cuenta según lo que ocupa de mina, planta o
    # bancos por fase, lo que más demore.
    full = np.full(len(gain), schedule.plant_mt_y * 1e6)
    full[-1] *= min(last, 1.0)
    fixed_plant = terms.fixed.processing_share * terms.processing_usd_t
    fixed_ga = terms.fixed.ga_share * terms.ga_usd_t
    unit = terms.processing_usd_t + terms.ga_usd_t
    options = []
    for start in range(first, min(first + schedule.plant_start_options, len(gain))):
        wait = max(1, finance.build_years - start)
        years = wait + len(gain) + 1
        runs = np.arange(len(gain)) >= start
        milled = runs * ore_y
        idle = np.maximum(full - milled, 0.0)
        sales, spent, capex_y = np.zeros(years), np.zeros(years), np.zeros(years)
        sales[wait:-1] = (runs * gain + unit * milled) / (1 - terms.private_royalty)
        spent[wait:-1] = costs + unit * milled + (fixed_ga + runs * fixed_plant) * idle
        spent[-1] = closure
        capex_y[wait - 1] = mine
        capex_y[wait + start - finance.build_years : wait + start] += plant / finance.build_years
        normal, fast = (
            depreciation(plant + mine, wait + start, life, years - 2, years) for life in terms.lives
        )
        royalty, income_tax = yearly_taxes(
            sales, spent, terms.private_royalty, normal, fast, terms.rules
        )
        private = terms.private_royalty * sales
        pretax = sales - private - spent - capex_y
        cash = pretax - royalty - income_tax
        factors = discount_factors(finance.discount_rate, years)
        options.append(
            MinePlan(
                bounds,
                lag,
                prestrip,
                level,
                shares,
                wait,
                start,
                len(gain) - start - 1 + min(last, 1.0),
                sales,
                spent,
                capex_y,
                private,
                royalty,
                income_tax,
                cash,
                float(cash @ factors),
                float(pretax @ factors),
            )
        )
    return max(options, key=lambda plan: plan.npv_usd)


def best_plans(table: UnitTable, terms: PlanTerms) -> dict[int, MinePlan]:
    """Mejor plan para cada rajo final.

    Args:
        table: cantidades por incremento de rajo y banco.
        terms: salida de `plan_terms`.

    Returns:
        Rajo final → plan de mayor VAN. Sin los rajos vacíos.
    """
    schedule = terms.schedule
    ore = np.cumsum(table.ore_t[:, :, 0].sum(axis=1))
    out: dict[int, MinePlan] = {}
    for final in np.flatnonzero(np.diff(ore, prepend=0.0) > 0).tolist():
        # Un margen mínimo que no deja mineral no es un plan.
        levels = np.flatnonzero(table.ore_t[: final + 1].sum(axis=(0, 1)) > 0).tolist()
        cuts = {split_phases(ore, final, n + 1) for n in range(schedule.max_phases)}
        plans = [
            evaluate_plan(table, bounds, lag, prestrip, level, terms)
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
) -> tuple[EconomicsConfig, MinePlanConfig]:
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
    return (
        economics.model_copy(update={"revenue": revenue, "costs": costs}),
        config.model_copy(update={"schedule": schedule, "finance": finance}),
    )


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
    varied, planned = _applied(case, economics, config)
    table = _case_table(inputs, case, varied, geomet, planned.schedule)
    plans = best_plans(table, plan_terms(varied, planned, case.capex_factor))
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
        `year` (1 = primer gasto), `rock_t`, `ore_t`, `taxes_usd` (royalty minero e impuesto a la
        renta), `cash_usd` (después de impuestos) y `cumulative_npv_usd`.
    """
    varied, planned = _applied(case, economics, config)
    table = _case_table(inputs, case, varied, geomet, planned.schedule)
    years = len(plan.cash_usd)
    out = pd.DataFrame({"year": np.arange(1, years + 1), "rock_t": 0.0, "ore_t": 0.0})
    rock = per_year(plan.shares, phase_sums(table.rock_t, plan.bounds))
    ore = per_year(plan.shares, phase_sums(table.ore_t[:, :, plan.level], plan.bounds))
    ore[: plan.plant_start] = 0.0  # lo que sale antes de que parta la planta no se procesa
    out.loc[plan.wait : years - 2, "rock_t"] = rock
    out.loc[plan.wait : years - 2, "ore_t"] = ore
    out["taxes_usd"] = plan.mining_royalty_usd + plan.income_tax_usd
    out["cash_usd"] = plan.cash_usd
    out["cumulative_npv_usd"] = np.cumsum(
        plan.cash_usd * discount_factors(case.discount_rate, years)
    )
    return out
