"""Royalty minero e impuesto a la renta de Chile sobre el flujo de un plan (tarea 6.5, ADR-038).

Reglas, con sus tasas en `configs/mine_plan.yaml`:

- **Royalty minero** (ley 21.591, art. 4: explotadores que no venden cobre). La tasa depende de las
  ventas, medidas en toneladas equivalentes de cobre, promedio de los últimos seis años. Hasta
  12 000 t no se paga; hasta 50 000 t es un promedio por tramos; sobre eso depende del margen. Se
  aplica al resultado operacional con depreciación normal y sin pérdidas de años anteriores. Si
  junto con la renta de la empresa y sus dueños (35 %) pasa del 45.5 % de ese resultado (46.5 %
  sobre 80 000 t), se rebaja hasta ahí (art. 8).
- **Impuesto de primera categoría**: sobre la renta con depreciación acelerada, descontado el
  royalty. Las pérdidas se arrastran sin plazo, y no se devuelve impuesto por ellas.

Todo en moneda constante: la ley reajusta por inflación las pérdidas y el valor de los bienes.
"""

from dataclasses import dataclass

import numpy as np
from numba import njit
from numpy.typing import NDArray

from minetwin.config import TaxConfig

FloatArray = NDArray[np.float64]
type Scalars = tuple[float, float, float, int, float, float, float, float]


@dataclass(frozen=True)
class TaxRules:
    """Parámetros en la forma que usa el cálculo compilado.

    Attributes:
        scalars: tasa de renta, precio del cobre (USD/t), tasa sobre el último tramo de margen,
            años que promedian las ventas, carga de renta hasta los dueños, límite de carga total
            con ventas menores y mayores, y ventas que los separan (t de cobre equivalente).
        sales_t: límites de los tramos de ventas (t de cobre equivalente).
        sales_rates: tasa de cada tramo (fracción); uno menos que `sales_t`.
        margins: límite superior de cada tramo de margen (fracción).
        margin_rates: tasa de cada tramo (fracción).
    """

    scalars: Scalars
    sales_t: FloatArray
    sales_rates: FloatArray
    margins: FloatArray
    margin_rates: FloatArray


def tax_rules(config: TaxConfig) -> TaxRules:
    """Reglas desde la configuración."""
    royalty = config.royalty
    return TaxRules(
        (
            config.income_rate,
            royalty.copper_usd_t,
            royalty.top_margin_rate,
            royalty.averaging_years,
            royalty.owners_rate,
            royalty.burden_limit,
            royalty.burden_limit_large,
            royalty.large_sales_t,
        ),
        np.array(royalty.sales_t, dtype=np.float64),
        np.array(royalty.sales_rates, dtype=np.float64),
        np.array(royalty.margins, dtype=np.float64),
        np.array(royalty.margin_rates, dtype=np.float64),
    )


@njit(cache=True)
def _royalty_rate(
    tonnes: float,
    margin: float,
    top_rate: float,
    sales_t: FloatArray,
    sales_rates: FloatArray,
    margins: FloatArray,
    margin_rates: FloatArray,
) -> float:
    """Tasa del royalty (fracción) según ventas (t de cobre equivalente) y margen (fracción)."""
    if tonnes <= sales_t[0] or margin <= 0:
        return 0.0
    total = 0.0
    if tonnes <= sales_t[-1]:
        for k in range(len(sales_rates)):
            total += sales_rates[k] * max(0.0, min(tonnes, sales_t[k + 1]) - sales_t[k])
        return total / tonnes
    if margin > margins[-1]:
        return top_rate
    low = 0.0
    for k in range(len(margins)):
        total += margin_rates[k] * max(0.0, min(margin, margins[k]) - low)
        low = margins[k]
    return total / margin


@njit(cache=True)
def _taxes(
    sales: FloatArray,
    costs: FloatArray,
    private_royalty: float,
    normal: FloatArray,
    accelerated: FloatArray,
    scalars: Scalars,
    sales_t: FloatArray,
    sales_rates: FloatArray,
    margins: FloatArray,
    margin_rates: FloatArray,
    royalty: FloatArray,
    income_tax: FloatArray,
) -> None:
    """Llena `royalty` e `income_tax` (USD por año)."""
    income_rate, copper, top_rate, window, owners, limit, limit_large, large_t = scalars
    losses, first = 0.0, -1
    for y in range(len(sales)):
        operating = sales[y] - costs[y] - normal[y]
        royalty[y], tonnes = 0.0, 0.0
        if first < 0 and sales[y] > 0:
            first = y
        if operating > 0 and sales[y] > 0:
            start = max(first, y - window + 1)
            tonnes = sales[start : y + 1].mean() / copper
            royalty[y] = operating * _royalty_rate(
                tonnes,
                operating / sales[y],
                top_rate,
                sales_t,
                sales_rates,
                margins,
                margin_rates,
            )
        before = sales[y] * (1 - private_royalty) - costs[y] - accelerated[y] - losses
        if royalty[y] > 0:
            # Límite de carga (art. 8): lo que cede es el royalty, que a su vez rebaja la renta.
            allowed = operating * (limit if tonnes <= large_t else limit_large)
            if royalty[y] + owners * max(0.0, before - royalty[y]) > allowed:
                royalty[y] = max(0.0, (allowed - owners * before) / (1 - owners))
        taxable = before - royalty[y]
        losses = max(0.0, -taxable)
        income_tax[y] = income_rate * max(0.0, taxable)


@njit(cache=True)
def _crossed_npv(
    ounces: FloatArray,
    net_prices: FloatArray,
    charges: FloatArray,
    costs: FloatArray,
    capex: FloatArray,
    private_royalty: float,
    normal: FloatArray,
    accelerated: FloatArray,
    factors: FloatArray,
    scalars: Scalars,
    sales_t: FloatArray,
    sales_rates: FloatArray,
    margins: FloatArray,
    margin_rates: FloatArray,
) -> FloatArray:
    """VAN de cada realización de ley con cada trayectoria de precio."""
    years = len(factors)
    out = np.empty((ounces.shape[1], net_prices.shape[1]))
    sales, royalty, income_tax = np.empty(years), np.empty(years), np.empty(years)
    for r in range(ounces.shape[1]):
        for p in range(net_prices.shape[1]):
            for y in range(years):
                sales[y] = ounces[y, r] * net_prices[y, p] - charges[y]
            _taxes(
                sales,
                costs,
                private_royalty,
                normal,
                accelerated,
                scalars,
                sales_t,
                sales_rates,
                margins,
                margin_rates,
                royalty,
                income_tax,
            )
            total = 0.0
            for y in range(years):
                cash = sales[y] * (1 - private_royalty) - costs[y] - capex[y]
                total += factors[y] * (cash - royalty[y] - income_tax[y])
            out[r, p] = total
    return out


@njit(cache=True)
def _depreciation(amount_usd: float, start: int, life: int, end: int, years: int) -> FloatArray:
    """Cuerpo de `depreciation`, compilado."""
    out = np.zeros(years)
    used = min(life, end - start + 1)
    out[start : start + used] = amount_usd / life
    out[start + used - 1] += amount_usd * (life - used) / life
    return out


def depreciation(amount_usd: float, start: int, life: int, end: int, years: int) -> FloatArray:
    """Depreciación lineal; lo que queda al terminar la operación se carga el último año.

    Args:
        amount_usd: inversión (USD).
        start: primer año en que se deprecia (desde 0).
        life: vida útil (años).
        end: último año de operación (desde 0, ≥ `start`).
        years: largo del flujo (años).

    Returns:
        Cargo de cada año (USD).
    """
    charges: FloatArray = _depreciation(amount_usd, start, life, end, years)
    return charges


@njit(cache=True)
def _per_year(shares: FloatArray, amount: FloatArray) -> FloatArray:
    """`schedule.per_year` para una cantidad `(fases, bancos)`, compilado."""
    out = np.zeros(shares.shape[0])
    for t in range(shares.shape[0]):
        for p in range(shares.shape[1]):
            for b in range(shares.shape[2]):
                out[t] += shares[t, p, b] * amount[p, b]
    return out


@njit(cache=True)
def _best_flow(
    shares: FloatArray,
    rock: FloatArray,
    ore: FloatArray,
    haul: FloatArray,
    gain: FloatArray,
    limits: tuple[float, float, float],
    counts: tuple[int, int, int, int],
    money: tuple[float, ...],
    scalars: Scalars,
    sales_t: FloatArray,
    sales_rates: FloatArray,
    margins: FloatArray,
    margin_rates: FloatArray,
) -> tuple[int, int, float, FloatArray, float, float]:
    """Cuerpo de `best_flow`, compilado."""
    rock_cap, ore_cap, max_benches = limits
    build_years, start_options, life, fast_life = counts
    sustaining, closing, plant, mine, unit_plant, unit_ga, fixed_plant, fixed_ga, private, rate = (
        money
    )
    costs = _per_year(shares, haul + sustaining * rock)
    gain_y, ore_y = _per_year(shares, gain), _per_year(shares, ore)
    mined = len(gain_y)
    first = 0
    while first < mined and gain_y[first] <= 0:
        first += 1
    if first == mined:
        first = 0
    benches = 0.0
    for p in range(shares.shape[1]):
        benches = max(benches, shares[-1, p].sum())
    last = max((shares[-1] * rock).sum() / rock_cap, ore_y[-1] / ore_cap, benches / max_benches)
    unit = unit_plant + unit_ga
    best_npv, best_pretax, best_start, best_wait = -np.inf, -np.inf, -1, 0
    best = np.zeros((7, 1))
    for start in range(first, min(first + start_options, mined)):
        wait = max(1, build_years - start)
        years = wait + mined + 1
        flow = np.zeros((7, years))
        sales, spent, capex, owed, royalty, income, cash = flow
        for t in range(mined):
            # Toneladas de planta llena; el último año cuenta según lo que ocupa de mina, planta o
            # bancos por fase, lo que más demore.
            full = ore_cap * (min(last, 1.0) if t == mined - 1 else 1.0)
            running = t >= start
            milled = ore_y[t] if running else 0.0
            idle = max(full - milled, 0.0)
            sold = (gain_y[t] if running else 0.0) + unit * milled
            sales[wait + t] = sold / (1 - private)
            idle_cost = fixed_ga + (fixed_plant if running else 0.0)
            spent[wait + t] = costs[t] + unit * milled + idle_cost * idle
        spent[-1] = closing * rock.sum()
        capex[wait - 1] = mine
        capex[wait + start - build_years : wait + start] += plant / build_years
        _taxes(
            sales,
            spent,
            private,
            _depreciation(plant + mine, wait + start, life, years - 2, years),
            _depreciation(plant + mine, wait + start, fast_life, years - 2, years),
            scalars,
            sales_t,
            sales_rates,
            margins,
            margin_rates,
            royalty,
            income,
        )
        npv, pretax_npv = 0.0, 0.0
        for y in range(years):
            owed[y] = private * sales[y]
            pretax = sales[y] - owed[y] - spent[y] - capex[y]
            cash[y] = pretax - royalty[y] - income[y]
            factor = (1 + rate) ** -(y + 1.0)
            npv += cash[y] * factor
            pretax_npv += pretax * factor
        if best_start < 0 or npv > best_npv:
            best_npv, best_pretax, best_start, best_wait, best = npv, pretax_npv, start, wait, flow
    return best_wait, best_start, last, best, best_npv, best_pretax


def best_flow(
    shares: FloatArray,
    rock_t: FloatArray,
    ore_t: FloatArray,
    haul_usd: FloatArray,
    gain_usd: FloatArray,
    limits: tuple[float, float, float],
    counts: tuple[int, int, int, int],
    money: tuple[float, ...],
    rules: TaxRules,
) -> tuple[int, int, float, FloatArray, float, float]:
    """Flujo de un programa, con el año de partida de la planta que da mayor VAN.

    Args:
        shares: salida de `schedule.yearly_shares`.
        rock_t: roca por fase y banco (t).
        ore_t: mineral, ídem (t).
        haul_usd: costo de extraer la roca, ídem (USD).
        gain_usd: margen de planta, ídem (USD).
        limits: mina (t/año), planta (t/año) y bancos por fase y año.
        counts: años de construcción, alternativas de partida y vidas útiles normal y acelerada.
        money: sostenimiento y cierre (USD/t de roca), inversión en planta y en mina (USD), costo
            de planta y gastos generales, y la parte fija de cada uno (USD/t), regalía privada y
            tasa de descuento (fracción).
        rules: salida de `tax_rules`.

    Returns:
        Espera, año de partida, ocupación del último año, series anuales en el orden de
        `plan.MinePlan` `(7, años)`, y VAN después y antes de impuestos (USD).
    """
    found: tuple[int, int, float, FloatArray, float, float] = _best_flow(
        shares,
        rock_t,
        ore_t,
        haul_usd,
        gain_usd,
        limits,
        counts,
        money,
        rules.scalars,
        rules.sales_t,
        rules.sales_rates,
        rules.margins,
        rules.margin_rates,
    )
    return found


def yearly_taxes(
    sales_usd: FloatArray,
    costs_usd: FloatArray,
    private_royalty: float,
    normal_usd: FloatArray,
    accelerated_usd: FloatArray,
    rules: TaxRules,
) -> tuple[FloatArray, FloatArray]:
    """Royalty minero e impuesto a la renta de cada año.

    Args:
        sales_usd: ventas de cada año, netas de los cargos de la fundición (USD).
        costs_usd: costos de operación, sostenimiento y cierre (USD).
        private_royalty: regalía privada sobre las ventas (fracción).
        normal_usd: depreciación normal (USD).
        accelerated_usd: depreciación acelerada (USD).
        rules: salida de `tax_rules`.

    Returns:
        Royalty minero e impuesto de primera categoría (USD), ambos ≥ 0.
    """
    royalty, income_tax = np.empty(len(sales_usd)), np.empty(len(sales_usd))
    _taxes(
        sales_usd,
        costs_usd,
        private_royalty,
        normal_usd,
        accelerated_usd,
        rules.scalars,
        rules.sales_t,
        rules.sales_rates,
        rules.margins,
        rules.margin_rates,
        royalty,
        income_tax,
    )
    return royalty, income_tax


def crossed_npv(
    ounces: FloatArray,
    net_prices: FloatArray,
    charges_usd: FloatArray,
    costs_usd: FloatArray,
    capex_usd: FloatArray,
    private_royalty: float,
    normal_usd: FloatArray,
    accelerated_usd: FloatArray,
    factors: FloatArray,
    rules: TaxRules,
) -> FloatArray:
    """VAN después de impuestos de cada combinación de ley y precio.

    Los impuestos no son lineales (pérdidas, tramos del royalty): se calculan caso por caso.

    Args:
        ounces: onzas pagables `(años, realizaciones)`.
        net_prices: precio menos refinación `(años, trayectorias)` (USD/oz).
        charges_usd: tratamiento, flete y penalidades de cada año (USD).
        costs_usd: costos de operación, sostenimiento y cierre (USD).
        capex_usd: inversión de cada año (USD).
        private_royalty: regalía privada sobre las ventas (fracción).
        normal_usd: depreciación normal (USD).
        accelerated_usd: depreciación acelerada (USD).
        factors: factores de descuento.
        rules: salida de `tax_rules`.

    Returns:
        VAN `(realizaciones, trayectorias)` (USD).
    """
    return np.asarray(
        _crossed_npv(
            ounces,
            net_prices,
            charges_usd,
            costs_usd,
            capex_usd,
            private_royalty,
            normal_usd,
            accelerated_usd,
            factors,
            rules.scalars,
            rules.sales_t,
            rules.sales_rates,
            rules.margins,
            rules.margin_rates,
        ),
        dtype=np.float64,
    )
