"""Estadística univariada ponderada y tratamiento de censurados (tarea 2.4, PLAN §6 M3).

Las leyes de sondaje se ponderan por el largo de cada segmento (m) y, si corresponde, por los
pesos de desagrupamiento (`minetwin.geostats.declustering`). Funciones puras sobre arreglos numpy.
"""

from dataclasses import dataclass
from typing import Final

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]

# Percentiles que se reportan (en %).
QUANTILES: Final = (10, 25, 50, 75, 90, 95, 99)


def _clean(values: FloatArray, weights: FloatArray) -> tuple[FloatArray, FloatArray]:
    """Quita los valores nulos (y sus pesos) y valida los pesos."""
    values = np.asarray(values, dtype=np.float64)
    weights = np.asarray(weights, dtype=np.float64)
    if values.shape != weights.shape:
        raise ValueError("valores y pesos deben tener el mismo largo")
    if np.any(weights < 0) or not np.all(np.isfinite(weights)):
        raise ValueError("los pesos deben ser finitos y no negativos")
    keep = ~np.isnan(values)
    values, weights = values[keep], weights[keep]
    if values.size == 0 or weights.sum() <= 0:
        raise ValueError("sin datos con peso positivo")
    return values, weights


def weighted_quantile(values: FloatArray, weights: FloatArray, q: float) -> float:
    """Cuantil ponderado por interpolación lineal en los puntos medios de la distribución.

    La probabilidad acumulada del dato i (ordenados) es `(Σ_{j<i} w_j + w_i/2) / Σ w`; fuera del
    rango del primer y último punto medio se devuelve el mínimo o el máximo.

    Args:
        values: leyes (unidades de la variable; los NaN se ignoran).
        weights: pesos no negativos (p. ej. largo en m).
        q: probabilidad en [0, 1].

    Returns:
        Cuantil en las unidades de `values`.
    """
    if not 0.0 <= q <= 1.0:
        raise ValueError(f"q debe estar en [0, 1], es {q}")
    values, weights = _clean(values, weights)
    order = np.argsort(values, kind="stable")
    v, w = values[order], weights[order]
    cdf = (np.cumsum(w) - w / 2.0) / w.sum()
    return float(np.interp(q, cdf, v))


@dataclass(frozen=True)
class UnivariateStats:
    """Resumen univariado ponderado.

    Attributes:
        n: número de datos no nulos.
        total_weight: suma de pesos (m si el peso es el largo).
        mean: media ponderada (unidades de la variable).
        std: desviación estándar ponderada poblacional (unidades de la variable).
        cv: coeficiente de variación `std / mean` (adimensional; NaN si la media es 0).
        minimum: mínimo.
        maximum: máximo.
        quantiles: percentil (en %, de `QUANTILES`) → valor.
    """

    n: int
    total_weight: float
    mean: float
    std: float
    cv: float
    minimum: float
    maximum: float
    quantiles: dict[int, float]


def weighted_stats(values: FloatArray, weights: FloatArray) -> UnivariateStats:
    """Estadística univariada ponderada.

    Args:
        values: leyes (unidades de la variable; los NaN se ignoran junto con su peso).
        weights: pesos no negativos (largo en m, o largo × peso de desagrupamiento).

    Returns:
        Resumen con media, desviación, CV, extremos y percentiles ponderados.
    """
    v, w = _clean(values, weights)
    total = float(w.sum())
    mean = float(np.sum(w * v) / total)
    std = float(np.sqrt(np.sum(w * (v - mean) ** 2) / total))
    return UnivariateStats(
        n=int(v.size),
        total_weight=total,
        mean=mean,
        std=std,
        cv=std / mean if mean != 0 else float("nan"),
        minimum=float(v.min()),
        maximum=float(v.max()),
        quantiles={p: weighted_quantile(v, w, p / 100.0) for p in QUANTILES},
    )


def impute_censored(
    values: FloatArray, below_dl: BoolArray, factor: float, detection_limit: float
) -> FloatArray:
    """Reemplaza los valores bajo el límite de detección por `factor · DL`.

    En silver, una ley censurada (`au_below_dl = True`) puede traer el DL o un valor ya imputado
    por el laboratorio (p. ej. 2.5 o 2.0 con DL = 5 ppb); por eso se imputa desde el DL y no desde
    el valor.

    Args:
        values: leyes (p. ej. Au en ppb).
        below_dl: `True` donde la ley está bajo el límite de detección.
        factor: fracción del DL a imputar, en [0, 1] (0.5 = DL/2, PLAN M3).
        detection_limit: límite de detección, en las unidades de `values` (> 0).

    Returns:
        Copia de `values` con las censuradas reemplazadas.
    """
    if not 0.0 <= factor <= 1.0:
        raise ValueError(f"factor debe estar en [0, 1], es {factor}")
    if detection_limit <= 0:
        raise ValueError(f"detection_limit debe ser positivo, es {detection_limit}")
    out = np.array(values, dtype=np.float64, copy=True)
    out[np.asarray(below_dl, dtype=bool)] = factor * detection_limit
    return out
