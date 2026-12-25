"""Recuperación de Au y penalidad por As, por bloque (tarea 6.1, PLAN §6 M7).

Funciones puras. No hay ensayos metalúrgicos: los parámetros son supuestos de
`configs/geomet.yaml`; `calibrate_recovery` los ajusta cuando existan ensayos.
"""

from typing import Final

import numpy as np
from numpy.typing import NDArray

from minetwin.config import ArsenicPenaltyConfig, RecoveryConfig

FloatArray = NDArray[np.float64]

PPM_PER_PERCENT: Final = 10_000.0


def _curve(
    as_ppm: FloatArray, maximum: float, slope: float, as_ref_ppm: float, minimum: float
) -> FloatArray:
    decades = np.log10(np.maximum(as_ppm, as_ref_ppm) / as_ref_ppm)
    return np.asarray(np.clip(maximum - slope * decades, minimum, maximum), dtype=np.float64)


def gold_recovery(as_ppm: FloatArray, config: RecoveryConfig) -> FloatArray:
    """Recuperación de Au: `maximum − slope · log10(As / As_ref)`, acotada.

    Args:
        as_ppm: As de alimentación (ppm); bajo `as_ref_ppm` no hay castigo.
        config: parámetros de la curva.

    Returns:
        Recuperación (fracción, entre `minimum` y `maximum`); NaN donde falta el As.
    """
    return _curve(
        as_ppm, config.maximum, config.slope_per_decade, config.as_ref_ppm, config.minimum
    )


def arsenic_in_concentrate(as_ppm: FloatArray, config: ArsenicPenaltyConfig) -> FloatArray:
    """As del concentrado por balance de masa.

    Args:
        as_ppm: As de alimentación (ppm).
        config: tirada en peso y recuperación de As.

    Returns:
        As del concentrado (%).
    """
    return np.asarray(
        as_ppm / PPM_PER_PERCENT * config.arsenic_recovery / config.mass_pull, dtype=np.float64
    )


def arsenic_penalty(as_ppm: FloatArray, config: ArsenicPenaltyConfig) -> FloatArray:
    """Penalidad por As, repartida en el mineral tratado.

    Es convexa en el As: sumada por bloques es una cota superior de la que paga su mezcla.

    Args:
        as_ppm: As de alimentación (ppm).
        config: balance del concentrado y tarifa.

    Returns:
        USD por tonelada de mineral (no de concentrado).
    """
    excess = np.maximum(arsenic_in_concentrate(as_ppm, config) - config.threshold_pct, 0.0)
    return np.asarray(
        config.mass_pull * config.usd_per_step * excess / config.step_pct, dtype=np.float64
    )


def calibrate_recovery(
    as_ppm: FloatArray, recovery: FloatArray, as_ref_ppm: float, minimum: float
) -> RecoveryConfig:
    """Ajusta el máximo y la pendiente de la curva a ensayos, por mínimos cuadrados.

    Args:
        as_ppm: As de alimentación de cada ensayo (ppm).
        recovery: recuperación de Au medida (fracción).
        as_ref_ppm: As de referencia, fijo (ppm).
        minimum: piso de la recuperación, fijo (fracción).

    Returns:
        Curva ajustada.

    Raises:
        ValueError: si no hay al menos dos leyes de As distintas (contando como una todas las que
            están bajo la referencia): la pendiente no se puede determinar.
    """
    from scipy.optimize import least_squares

    if len(np.unique(np.maximum(as_ppm, as_ref_ppm))) < 2:
        raise ValueError("faltan ensayos con As distinto sobre la referencia para ajustar la curva")

    def residuals(p: FloatArray) -> FloatArray:
        return _curve(as_ppm, float(p[0]), float(p[1]), as_ref_ppm, minimum) - recovery

    start = [float(np.clip(recovery.max(), minimum + 1e-3, 1.0 - 1e-3)), 0.05]
    fit = least_squares(residuals, start, bounds=([minimum + 1e-6, 0.0], [1.0, 1.0]))
    return RecoveryConfig(
        maximum=float(fit.x[0]),
        slope_per_decade=float(fit.x[1]),
        as_ref_ppm=as_ref_ppm,
        minimum=minimum,
    )
