"""Valor económico de un bloque (tarea 6.2, PLAN §6 M8).

El material que va a planta se vende como concentrado de Au. Su margen por tonelada es lineal en la
ley, así que promediar leyes entre realizaciones y promediar márgenes da lo mismo.
"""

import numpy as np
from numpy.typing import NDArray

from minetwin.block_model.resources import GRAMS_PER_OZ
from minetwin.config import CostsConfig, RevenueConfig

FloatArray = NDArray[np.float64]


def grade_value(recovery: FloatArray, revenue: RevenueConfig) -> FloatArray:
    """Lo que aporta cada g/t de Au a una tonelada enviada a planta.

    Args:
        recovery: recuperación de Au (fracción).
        revenue: condiciones de venta.

    Returns:
        USD/t de mineral por g/t de Au, neto de refinación y royalty.
    """
    per_ounce = revenue.payable * (revenue.price_usd_oz - revenue.refining_usd_oz)
    return np.asarray(recovery * per_ounce * (1 - revenue.royalty) / GRAMS_PER_OZ, dtype=np.float64)


def fixed_cost(
    penalty_usd_t: FloatArray, mass_pull: float, revenue: RevenueConfig, costs: CostsConfig
) -> FloatArray:
    """Costo de enviar una tonelada a planta que no depende de su ley de Au.

    El tratamiento, el flete y la penalidad por As se descuentan antes del royalty.

    Args:
        penalty_usd_t: penalidad por As (USD/t de mineral).
        mass_pull: masa que va al concentrado (fracción).
        revenue: condiciones de venta.
        costs: costos de operación.

    Returns:
        USD/t de mineral, sin el costo de mina.
    """
    selling = mass_pull * revenue.concentrate_usd_t + penalty_usd_t
    return np.asarray(
        selling * (1 - revenue.royalty) + costs.processing_usd_t + costs.ga_usd_t,
        dtype=np.float64,
    )


def plant_margin(
    au_gpt: FloatArray,
    recovery: FloatArray,
    penalty_usd_t: FloatArray,
    mass_pull: float,
    revenue: RevenueConfig,
    costs: CostsConfig,
) -> FloatArray:
    """Margen de enviar una tonelada ya extraída a planta en vez de a botadero.

    Args:
        au_gpt: ley de Au (g/t).
        recovery: recuperación de Au (fracción).
        penalty_usd_t: penalidad por As (USD/t de mineral).
        mass_pull: masa que va al concentrado (fracción).
        revenue: condiciones de venta.
        costs: costos de operación.

    Returns:
        USD/t, sin el costo de mina; NaN donde falta la ley.
    """
    return np.asarray(
        au_gpt * grade_value(recovery, revenue)
        - fixed_cost(penalty_usd_t, mass_pull, revenue, costs),
        dtype=np.float64,
    )


def marginal_cutoff(
    recovery: FloatArray,
    penalty_usd_t: FloatArray,
    mass_pull: float,
    revenue: RevenueConfig,
    costs: CostsConfig,
) -> FloatArray:
    """Ley de corte marginal: desde ella conviene la planta para material que se extrae igual.

    Args:
        recovery: recuperación de Au (fracción, > 0).
        penalty_usd_t: penalidad por As (USD/t de mineral).
        mass_pull: masa que va al concentrado (fracción).
        revenue: condiciones de venta.
        costs: costos de operación.

    Returns:
        Ley de Au con margen cero (g/t).
    """
    return np.asarray(
        fixed_cost(penalty_usd_t, mass_pull, revenue, costs) / grade_value(recovery, revenue),
        dtype=np.float64,
    )


def mining_cost(depth_m: FloatArray, costs: CostsConfig) -> FloatArray:
    """Costo de extraer una tonelada.

    Args:
        depth_m: profundidad bajo el terreno (m); sobre él cuenta como 0.
        costs: costos de operación.

    Returns:
        USD/t extraída.
    """
    return np.asarray(
        costs.mining_usd_t + costs.mining_depth_usd_t_m * np.maximum(depth_m, 0.0),
        dtype=np.float64,
    )
