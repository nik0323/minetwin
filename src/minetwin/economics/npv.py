"""VAN, TIR y riesgo de ley y precio (tarea 6.3, PLAN §6 M8).

El año 1 es el primero con gastos y los flujos caen al cierre de cada año. Todo en moneda
constante y antes de impuestos.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.optimize import brentq

from minetwin.config import FinanceConfig

FloatArray = NDArray[np.float64]


def initial_capex(
    plant_mt_y: float, mining_mt_y: float, finance: FinanceConfig
) -> tuple[float, float]:
    """Inversión inicial en planta y en mina.

    Args:
        plant_mt_y: capacidad de planta (Mt/año).
        mining_mt_y: capacidad de mina (Mt/año).
        finance: inversión de referencia y escala.

    Returns:
        Planta con su infraestructura, y mina (USD).
    """
    scale: float = (plant_mt_y / finance.plant_capex_mt_y) ** finance.plant_capex_exponent
    return finance.plant_capex_usd * scale, finance.mine_capex_usd_t_y * mining_mt_y * 1e6


def discount_factors(rate: float, years: int) -> FloatArray:
    """Factores de descuento de los años 1 a `years`.

    Args:
        rate: tasa anual (fracción).
        years: número de años.

    Returns:
        Factor de cada año (adimensional).
    """
    return np.asarray((1 + rate) ** -np.arange(1, years + 1, dtype=np.float64))


def irr(cash_usd: FloatArray) -> float:
    """Tasa interna de retorno.

    Args:
        cash_usd: flujo de cada año (USD).

    Returns:
        Tasa anual (fracción) que hace cero el VAN, la mayor si hay varias; NaN si no hay entre
        −50 % y 1 000 %.
    """

    def value(rate: float) -> float:
        return float(cash_usd @ discount_factors(rate, len(cash_usd)))

    # El cierre es otro cambio de signo: puede haber dos tasas. Interesa la mayor.
    rates = np.concatenate([np.linspace(-0.5, 1.0, 301), np.linspace(1.05, 10.0, 180)])
    positive = np.flatnonzero([value(float(rate)) > 0 for rate in rates])
    if not len(positive) or positive[-1] == len(rates) - 1:
        return float("nan")
    return float(brentq(value, float(rates[positive[-1]]), float(rates[positive[-1] + 1])))


def payback_years(cash_usd: FloatArray, start: int) -> float:
    """Años de producción hasta recuperar la inversión, sin descontar.

    Args:
        cash_usd: flujo de cada año (USD).
        start: años antes de que parta la planta.

    Returns:
        Años desde que parte la planta; NaN si no se recupera.
    """
    total = np.cumsum(cash_usd)
    recovered = np.flatnonzero(total[start:] >= 0)
    if not len(recovered):
        return float("nan")
    year = start + int(recovered[0])
    return float(year - start + 1 - total[year] / cash_usd[year])


def annual_volatility(prices: pd.Series, window_years: int, horizon_years: int) -> float:
    """Volatilidad anual medida en variaciones de varios años.

    Args:
        prices: precio mensual (USD/oz), con índice de fechas ordenado.
        window_years: años de historia, contados desde el último dato.
        horizon_years: plazo de las variaciones (años); se traslapan.

    Returns:
        Desviación estándar de la variación logarítmica, llevada a un año (fracción).

    Raises:
        ValueError: si la serie no cubre la ventana.
    """
    known = prices.dropna()
    start = known.index[-1] - pd.DateOffset(years=window_years)
    if known.index[0] > start:
        raise ValueError(f"la serie de precios no cubre {window_years} años")
    logs = np.log(known[known.index >= start].to_numpy(dtype=np.float64))
    change = logs[12 * horizon_years :] - logs[: -12 * horizon_years]
    return float(change.std(ddof=1) / np.sqrt(horizon_years))


def price_paths(
    base_usd_oz: float, volatility: float, years: int, paths: int, seed: int
) -> FloatArray:
    """Trayectorias de precio: paseo aleatorio lognormal con media constante.

    Args:
        base_usd_oz: precio de partida y media de todos los años (USD/oz).
        volatility: volatilidad anual (fracción).
        years: años desde hoy.
        paths: número de trayectorias.
        seed: semilla.

    Returns:
        Precio `(años, trayectorias)` (USD/oz). La mitad de las trayectorias usa los choques de la
        otra mitad con signo contrario, lo que reduce el ruido de la media.
    """
    half = np.random.default_rng(seed).standard_normal((years, (paths + 1) // 2))
    shocks = np.concatenate([half, -half], axis=1)[:, :paths]
    steps = volatility * shocks - volatility**2 / 2
    return np.asarray(base_usd_oz * np.exp(np.cumsum(steps, axis=0)), dtype=np.float64)


@dataclass(frozen=True)
class NpvRisk:
    """VAN de cada combinación de ley y precio.

    Attributes:
        total: VAN `(realizaciones, trayectorias)` (USD).
        grade: VAN de cada realización con el precio base (USD).
        price: VAN de cada trayectoria con la ley media (USD).
        grade_share: fracción de la varianza que explica la ley por sí sola.
        price_share: fracción de la varianza que explica el precio por sí solo.
    """

    total: FloatArray
    grade: FloatArray
    price: FloatArray
    grade_share: float
    price_share: float


def npv_risk(
    ounces: FloatArray,
    prices: FloatArray,
    base_usd_oz: float,
    refining_usd_oz: float,
    net_share: float,
    costs_usd: FloatArray,
    factors: FloatArray,
) -> NpvRisk:
    """Cruza realizaciones de ley y trayectorias de precio con el plan fijo.

    Args:
        ounces: onzas recuperadas `(años, realizaciones)`.
        prices: precio `(años, trayectorias)` (USD/oz).
        base_usd_oz: precio base (USD/oz).
        refining_usd_oz: cargo de refinación (USD/oz pagable).
        net_share: fracción de cada onza recuperada que se cobra (pagable × (1 − royalty)).
        costs_usd: todo lo que no depende de ley ni precio, por año (USD).
        factors: factores de descuento por año.

    Returns:
        VAN por combinación y reparto de la varianza.
    """
    weighted = (ounces * factors[:, None] * net_share).T
    fixed = float(costs_usd @ factors)
    net = prices - refining_usd_oz
    total = weighted @ net - fixed
    spread = float(total.var())
    by_grade, by_price = total.mean(axis=1), total.mean(axis=0)
    return NpvRisk(
        total,
        weighted.sum(axis=1) * (base_usd_oz - refining_usd_oz) - fixed,
        weighted.mean(axis=0) @ net - fixed,
        float(by_grade.var()) / spread if spread > 0 else float("nan"),
        float(by_price.var()) / spread if spread > 0 else float("nan"),
    )
