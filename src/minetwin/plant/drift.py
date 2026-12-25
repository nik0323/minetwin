"""Cambio del proceso: índice de estabilidad (PSI) de los sensores (tarea 10.1, ADR-041)."""

from collections.abc import Sequence
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
DRIFT_COLUMNS: Final = ("month", "control", "sensor", "hours", "psi")
_EMPTY_SHARE: Final = 1e-3
"""Parte mínima de cada clase: una clase vacía daría un índice infinito."""


def population_stability(reference: FloatArray, current: FloatArray, bins: int) -> float:
    """PSI entre dos muestras de un sensor.

    Args:
        reference: valores del período de referencia.
        current: valores del período que se revisa, en la misma unidad.
        bins: clases de igual frecuencia en la referencia.

    Returns:
        `Σ (p − q) ln(p / q)`, adimensional: 0 si las distribuciones son iguales. NaN sin datos.
    """
    before, after = reference[np.isfinite(reference)], current[np.isfinite(current)]
    if not len(before) or not len(after):
        return float("nan")
    edges = np.unique(np.quantile(before, np.linspace(0, 1, bins + 1)[1:-1]))
    shares = []
    for values in (before, after):
        counts = np.bincount(np.searchsorted(edges, values, side="right"), minlength=len(edges) + 1)
        share = np.maximum(counts / len(values), _EMPTY_SHARE)
        shares.append(share / share.sum())
    p, q = shares
    return float(((q - p) * np.log(q / p)).sum())


def drift_table(
    hourly: pd.DataFrame, sensors: Sequence[str], reference_end: pd.Timestamp, bins: int
) -> pd.DataFrame:
    """PSI de cada sensor en cada mes posterior a la referencia, con un control.

    El control compara cada mes completo de la referencia con el resto de ella: dice cuánto cambia
    el proceso sin salir del entrenamiento.

    Args:
        hourly: salida de `hourly_table`.
        sensors: columnas que se revisan.
        reference_end: primera hora fuera del período de referencia.
        bins: clases del PSI.

    Returns:
        `DRIFT_COLUMNS`; `month` es el primer día del mes y `control` marca los de la referencia.
    """
    before = hourly[hourly.index < reference_end]
    after = hourly[hourly.index >= reference_end]
    months = before.index.to_series().dt.to_period("M")
    whole = [
        m
        for m in months.unique()
        if m.start_time >= hourly.index[0]
        and (m + 1).start_time <= reference_end
        and (months != m).any()
    ]
    cases = [(m.start_time, True, before[months != m], before[months == m]) for m in whole]
    cases += [
        (month, False, before, part)
        for month, part in after.groupby(after.index.to_series().dt.to_period("M").dt.start_time)
    ]
    rows = [
        (
            month,
            control,
            sensor,
            len(part),
            population_stability(
                base[sensor].to_numpy(dtype=np.float64),
                part[sensor].to_numpy(dtype=np.float64),
                bins,
            ),
        )
        for month, control, base, part in cases
        for sensor in sensors
    ]
    return pd.DataFrame(rows, columns=list(DRIFT_COLUMNS))
