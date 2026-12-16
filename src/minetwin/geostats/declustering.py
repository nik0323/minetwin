"""Desagrupamiento por celdas (tarea 2.4, PLAN §6 M3; Deutsch y Journel, DECLUS).

El muestreo de sondajes se concentra en las zonas de alta ley: la media simple sobreestima la
media del depósito. Se superpone una grilla de celdas y cada muestra pesa su largo dividido por
el número de muestras de su celda; se promedia sobre varios orígenes desplazados de la grilla.

- Celdas de lado `cell_size` en X e Y y `cell_size · anisotropy_z` en Z.
- Peso de la muestra i: `largo_i / n_celda(i)`, promediado sobre los orígenes y reescalado para
  que la suma de pesos sea la suma de largos (m). Con celdas muy chicas (una muestra por celda) o
  una sola celda gigante se recupera la ponderación por largo.
- Orígenes deterministas: `min − cell_size · k / n_offsets`, k = 0…n_offsets−1 (reproducible).
"""

from collections.abc import Sequence

import numpy as np
import pandas as pd
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]


def cell_declustering_weights(
    coords: FloatArray,
    lengths: FloatArray,
    cell_size: float,
    n_offsets: int = 5,
    anisotropy_z: float = 1.0,
) -> FloatArray:
    """Pesos de desagrupamiento por celdas.

    Args:
        coords: puntos medios (n, 3) en m: X Este, Y Norte, Z msnm.
        lengths: largo de cada muestra (m).
        cell_size: lado de la celda en X e Y (m).
        n_offsets: número de orígenes desplazados que se promedian.
        anisotropy_z: razón alto/lado de la celda (adimensional).

    Returns:
        Pesos (m) por muestra; suman `lengths.sum()`.
    """
    coords = np.asarray(coords, dtype=np.float64)
    lengths = np.asarray(lengths, dtype=np.float64)
    if coords.ndim != 2 or coords.shape[1] != 3 or coords.shape[0] != lengths.shape[0]:
        raise ValueError("coords debe ser (n, 3) y coincidir con lengths")
    if cell_size <= 0 or anisotropy_z <= 0:
        raise ValueError("cell_size y anisotropy_z deben ser positivos")
    if n_offsets < 1:
        raise ValueError("n_offsets debe ser ≥ 1")
    size = np.array([cell_size, cell_size, cell_size * anisotropy_z])
    lowest = coords.min(axis=0)
    total = np.zeros(lengths.shape[0])
    for k in range(n_offsets):
        origin = lowest - size * (k / n_offsets)
        cells = np.floor((coords - origin) / size).astype(np.int64)
        _, inverse, counts = np.unique(cells, axis=0, return_inverse=True, return_counts=True)
        total += lengths / counts[inverse.ravel()]
    weights = total / n_offsets
    return weights * (lengths.sum() / weights.sum())


def declustering_curve(
    coords: FloatArray,
    lengths: FloatArray,
    values: FloatArray,
    cell_sizes: Sequence[float],
    n_offsets: int = 5,
    anisotropy_z: float = 1.0,
) -> pd.DataFrame:
    """Media desagrupada para cada tamaño de celda.

    Args:
        coords: puntos medios (n, 3) en m.
        lengths: largo de cada muestra (m).
        values: ley de cada muestra (unidades de la variable; filas NaN se excluyen).
        cell_sizes: lados de celda a probar (m).
        n_offsets: orígenes desplazados por tamaño.
        anisotropy_z: razón alto/lado de la celda.

    Returns:
        Tabla `cell_size_m`, `declustered_mean` (unidades de la variable), en el orden dado.
    """
    values = np.asarray(values, dtype=np.float64)
    keep = ~np.isnan(values)
    xyz, length, v = np.asarray(coords)[keep], np.asarray(lengths)[keep], values[keep]
    means = []
    for size in cell_sizes:
        w = cell_declustering_weights(
            xyz, length, cell_size=size, n_offsets=n_offsets, anisotropy_z=anisotropy_z
        )
        means.append(float(np.sum(w * v) / w.sum()))
    return pd.DataFrame({"cell_size_m": list(map(float, cell_sizes)), "declustered_mean": means})


def optimal_cell_size(curve: pd.DataFrame) -> float:
    """Tamaño de celda que minimiza la media desagrupada (muestreo preferente en alta ley).

    Args:
        curve: salida de `declustering_curve`.

    Returns:
        Lado de celda (m); en empate, el menor.
    """
    ordered = curve.sort_values(["declustered_mean", "cell_size_m"], kind="stable")
    return float(ordered["cell_size_m"].iloc[0])
