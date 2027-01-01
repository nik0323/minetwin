"""Energía de molienda según la tercera ley de Bond (tarea 10.2). Funciones puras."""

from typing import Final

import numpy as np

GRAMS_PER_OUNCE: Final = 31.1034768


def specific_energy(product_um: float, feed_um: float, work_index: float) -> float:
    """Energía específica de Bond: `10 · Wi · (1/√P80 − 1/√F80)`.

    Args:
        product_um: P80 del producto (µm).
        feed_um: F80 de la alimentación (µm).
        work_index: índice de trabajo (kWh/t).

    Returns:
        Energía (kWh/t).

    Raises:
        ValueError: si el producto no es más fino que la alimentación.
    """
    if not 0 < product_um < feed_um:
        raise ValueError("el P80 debe ser positivo y menor que el F80")
    return float(10 * work_index * (1 / np.sqrt(product_um) - 1 / np.sqrt(feed_um)))


def throughput_ratio(size_um: float, new_size_um: float, feed_um: float) -> float:
    """Tonelaje nuevo sobre el actual, si el molino ya usa toda su potencia.

    No depende del índice de trabajo: a potencia fija, el tonelaje es inverso a la energía.

    Args:
        size_um: P80 actual (µm).
        new_size_um: P80 nuevo (µm).
        feed_um: F80 (µm), el mismo en los dos casos.

    Returns:
        Razón de tonelajes (adimensional); bajo 1 al moler más fino.
    """
    return specific_energy(size_um, feed_um, 1.0) / specific_energy(new_size_um, feed_um, 1.0)


def breakeven_grade(
    extra_kwh_t: float, recovery_gain_pct: float, energy_usd_kwh: float, gold_usd_oz: float
) -> float:
    """Ley desde la que el oro adicional paga la energía adicional.

    Args:
        extra_kwh_t: energía adicional (kWh/t).
        recovery_gain_pct: recuperación adicional (puntos de %).
        energy_usd_kwh: precio de la energía (USD/kWh).
        gold_usd_oz: precio del oro (USD/oz).

    Returns:
        Ley de alimentación (g/t); infinito si la recuperación no sube.
    """
    if recovery_gain_pct <= 0:
        return float("inf")
    usd_per_gram = gold_usd_oz / GRAMS_PER_OUNCE
    return extra_kwh_t * energy_usd_kwh / (recovery_gain_pct / 100 * usd_per_gram)
