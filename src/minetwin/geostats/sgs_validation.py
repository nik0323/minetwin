"""Validación de las realizaciones SGS: histograma y variograma (tarea 5.2).

PLAN §6 M5, punto 5. Diseño en `docs/superpowers/specs/2026-12-21-validacion-sgs-design.md`. Se
valida a soporte de nodo y en normal scores: el promedio a bloque reduce la varianza y no sirve
para ver la reproducción. Los variogramas usan las funciones de la 4.1.
"""

import warnings
from collections.abc import Mapping
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import DirectionsConfig
from minetwin.geostats.variography import (
    Direction,
    VariogramModel,
    direction_mask,
    experimental_variogram,
    find_pairs,
    unit_vector,
    variogram_value,
)

FloatArray = NDArray[np.float64]

HISTOGRAM_COLUMNS: Final = ("realization", "mean", "variance", "p10", "p50", "p90")
VARIOGRAM_COLUMNS: Final = (
    "direction",
    "lag",
    "mean_distance_m",
    "n_pairs",
    "gamma_model",
    "gamma_mean",
    "gamma_p10",
    "gamma_p90",
)
"""Reproducción del variograma por dirección y clase: distancia media (m) y pares (medias entre
realizaciones), γ del modelo en esa distancia y media, P10 y P90 de γ entre realizaciones."""


def histogram_stats(values: FloatArray) -> pd.DataFrame:
    """Media, varianza y cuantiles de cada realización.

    Args:
        values: `(realizaciones, nodos)`.

    Returns:
        `HISTOGRAM_COLUMNS`, una fila por realización.

    Raises:
        ValueError: si `values` no es 2D.
    """
    if values.ndim != 2:
        raise ValueError("values debe ser (realizaciones, nodos)")
    p10, p50, p90 = np.percentile(values, [10, 50, 90], axis=1)
    return pd.DataFrame(
        {
            "realization": np.arange(len(values)),
            "mean": values.mean(axis=1),
            "variance": values.var(axis=1),
            "p10": p10,
            "p50": p50,
            "p90": p90,
        }
    )


def principal_directions(azimuth_deg: float, config: DirectionsConfig) -> dict[str, Direction]:
    """Direcciones mayor, menor y vertical de la 4.1 para un azimut mayor.

    Args:
        azimuth_deg: azimut de la dirección mayor (°).
        config: tolerancias de `configs/variography.yaml`.

    Returns:
        Nombre → dirección (la vertical usa la banda horizontal en sus dos ejes, como la 4.1).
    """
    tol, bw_h, bw_v = (
        config.angle_tolerance_deg,
        config.bandwidth_horizontal_m,
        config.bandwidth_vertical_m,
    )
    return {
        "mayor": Direction("mayor", azimuth_deg, 0.0, tol, bw_h, bw_v),
        "menor": Direction("menor", (azimuth_deg + 90.0) % 360.0, 0.0, tol, bw_h, bw_v),
        "vertical": Direction("vertical", 0.0, -90.0, tol, bw_h, bw_h),
    }


def variogram_reproduction(
    xyz: FloatArray,
    values: FloatArray,
    directions: Mapping[str, Direction],
    lag_m: float,
    max_lag_m: float,
    model: VariogramModel,
) -> pd.DataFrame:
    """Variogramas experimentales de cada realización frente al modelo.

    Args:
        xyz: coordenadas de los nodos de la muestra `(n, 3)` (m).
        values: valores `(realizaciones, n)` (normal scores).
        directions: direcciones a calcular.
        lag_m: ancho de clase (m).
        max_lag_m: distancia máxima (m).
        model: modelo de variograma de referencia.

    Returns:
        `VARIOGRAM_COLUMNS` por dirección y clase.
    """
    pairs = find_pairs(xyz, max_lag_m)
    frames = []
    for name, direction in directions.items():
        mask = direction_mask(pairs, direction)
        runs = [experimental_variogram(v, pairs, lag_m, max_lag_m, mask) for v in values]
        gammas = np.vstack([r["gamma"].to_numpy(dtype=np.float64) for r in runs])
        distances = np.vstack([r["mean_distance_m"].to_numpy(dtype=np.float64) for r in runs])
        # Las clases sin pares quedan en NaN; numpy avisa por cada columna vacía.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            distance = np.nanmean(distances, axis=0)
            mean = np.nanmean(gammas, axis=0)
            p10, p90 = np.nanpercentile(gammas, [10, 90], axis=0)
        u = unit_vector(direction.azimuth_deg, direction.dip_deg)
        model_gamma = variogram_value(model, np.nan_to_num(distance)[:, None] * u)
        frames.append(
            pd.DataFrame(
                {
                    "direction": name,
                    "lag": runs[0]["lag"].to_numpy(),
                    "mean_distance_m": distance,
                    "n_pairs": runs[0]["n_pairs"].to_numpy(dtype=np.int64),
                    "gamma_model": np.where(np.isfinite(distance), model_gamma, np.nan),
                    "gamma_mean": mean,
                    "gamma_p10": p10,
                    "gamma_p90": p90,
                }
            )
        )
    return pd.concat(frames, ignore_index=True)[list(VARIOGRAM_COLUMNS)]


def reproduction_error(table: pd.DataFrame, sill: float, min_pairs: int) -> float:
    """Error medio de reproducción del variograma, relativo a la meseta.

    Args:
        table: salida de `variogram_reproduction`.
        sill: meseta del modelo.
        min_pairs: clases con menos pares no cuentan.

    Returns:
        `Σ N |γ_sim − γ_modelo| / (Σ N · meseta)`; NaN sin clases útiles.
    """
    used = table[(table["n_pairs"] >= min_pairs) & table["gamma_mean"].notna()]
    if used.empty or sill <= 0:
        return float("nan")
    n = used["n_pairs"].to_numpy(dtype=np.float64)
    sim = used["gamma_mean"].to_numpy(dtype=np.float64)
    diff = np.abs(sim - used["gamma_model"].to_numpy(dtype=np.float64))
    return float((n * diff).sum() / n.sum() / sill)
