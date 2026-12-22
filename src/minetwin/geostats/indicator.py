"""Kriging de indicadores: cortes, indicadores, relaciones de orden y E-type (tarea 4.4).

PLAN §6 M5. Diseño en `docs/superpowers/specs/2026-12-21-ik-design.md`. Convención: el indicador
del corte `z_k` vale 1 si la ley es ≤ `z_k`; la distribución acumulada local `F_k` del bloque es la
estimación OK de ese indicador.
"""

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]


def weighted_quantile(values: FloatArray, weights: FloatArray, probs: FloatArray) -> FloatArray:
    """Cuantiles ponderados (regla del punto medio, interpolación lineal).

    Args:
        values: datos `(n,)`.
        weights: pesos `(n,)` (p. ej. desagrupamiento), positivos.
        probs: probabilidades en [0, 1].

    Returns:
        Cuantiles en la unidad de los datos.
    """
    order = np.argsort(values, kind="stable")
    v, w = values[order], weights[order]
    cum = (np.cumsum(w) - w / 2) / w.sum()
    return np.asarray(np.interp(probs, cum, v), dtype=np.float64)


def ik_cutoffs(
    values: FloatArray,
    weights: FloatArray,
    probabilities: Sequence[float],
    tie_fraction: float,
    min_gap: float = 0.0,
) -> FloatArray:
    """Cortes del IK: valores de los datos en las probabilidades desagrupadas, sin repetir.

    Para cada probabilidad objetivo se toma el primer valor distinto de los datos (mayor que el
    corte anterior) cuya probabilidad acumulada desagrupada la alcanza; así los empates (límite
    de detección, redondeo del laboratorio) no colapsan cortes. Si la fracción desagrupada de
    datos iguales al mínimo supera `tie_fraction` y la primera probabilidad, el mínimo es el
    primer corte y los demás objetivos se reparten a intervalos iguales sobre la parte no
    empatada. El máximo de los datos nunca es corte (su indicador sería siempre 1). Cortes
    consecutivos quedan separados al menos `min_gap` (relativo), que también fija qué cuenta
    como empatado con el mínimo.

    Args:
        values: leyes del dominio.
        weights: pesos de desagrupamiento.
        probabilities: probabilidades crecientes de los cortes.
        tie_fraction: fracción empatada en el mínimo desde la que se aplica el tratamiento.
        min_gap: separación relativa mínima entre cortes (adimensional, p. ej. 0.05 = 5 %).

    Returns:
        Cortes distintos y crecientes (unidad de la ley); menos que las probabilidades solo si
        no hay suficientes valores distintos.
    """
    probs = np.asarray(probabilities, dtype=np.float64)
    unique = np.unique(values)
    cdf = declustered_cdf(values, weights, unique)
    low = float(unique[0])
    tied = float(cdf[unique <= _above(low, min_gap)].max())
    chosen: list[float] = []
    if tied > max(tie_fraction, probs[0]):
        k = len(probs)
        targets = tied + (1 - tied) * np.arange(1, k) / k
        chosen.append(low)
    else:
        targets = probs
    for target in targets:
        floor = _above(chosen[-1], min_gap) if chosen else -np.inf
        candidates = np.flatnonzero((cdf >= target - 1e-12) & (unique > floor) & (cdf < 1))
        if candidates.size == 0:
            break
        chosen.append(float(unique[candidates[0]]))
    return np.asarray(chosen, dtype=np.float64)


def _above(value: float, gap: float) -> float:
    """Límite bajo el cual un valor cuenta como igual a `value` (separación relativa `gap`)."""
    return value + gap * abs(value)


def indicators(values: FloatArray, cutoffs: FloatArray) -> FloatArray:
    """Indicadores `1(z ≤ z_k)`.

    Args:
        values: leyes `(n,)`.
        cutoffs: cortes `(K,)`.

    Returns:
        Matriz `(n, K)` de 0 y 1.
    """
    return (values[:, None] <= cutoffs[None, :]).astype(np.float64)


def declustered_cdf(values: FloatArray, weights: FloatArray, cutoffs: FloatArray) -> FloatArray:
    """Distribución acumulada desagrupada en los cortes.

    Args:
        values: leyes.
        weights: pesos de desagrupamiento.
        cutoffs: cortes.

    Returns:
        `F(z_k)` (fracción ponderada de datos ≤ `z_k`).
    """
    return np.asarray(weights @ indicators(values, cutoffs) / weights.sum(), dtype=np.float64)


def median_cutoff_index(cdf: FloatArray) -> int:
    """Índice del corte cuya probabilidad acumulada está más cerca de 0.5 (IK de la mediana)."""
    return int(np.argmin(np.abs(cdf - 0.5)))


def correct_order(cdf: FloatArray) -> tuple[FloatArray, BoolArray]:
    """Corrige las relaciones de orden de distribuciones locales (GSLIB).

    Recorta a [0, 1] y promedia la corrección hacia arriba (máximo acumulado) y hacia abajo
    (mínimo acumulado desde el último corte), que da una distribución no decreciente.

    Args:
        cdf: probabilidades estimadas `(t, K)` (filas NaN se conservan).

    Returns:
        `(corregidas, cambiadas)`: la matriz corregida y si cada fila cambió.
    """
    clipped = np.clip(cdf, 0.0, 1.0)
    upward = np.fmax.accumulate(clipped, axis=1)
    downward = np.fmin.accumulate(clipped[:, ::-1], axis=1)[:, ::-1]
    fixed = (upward + downward) / 2
    changed = np.nan_to_num(np.abs(fixed - cdf), nan=0.0).max(axis=1) > 1e-9
    return fixed, changed


def class_means(values: FloatArray, weights: FloatArray, cutoffs: FloatArray) -> FloatArray:
    """Media desagrupada de los datos de cada clase entre cortes.

    Clases: `z ≤ z_1`, `z_1 < z ≤ z_2`, …, `z > z_K`. Una clase sin datos toma el punto medio de
    sus límites (los extremos usan el mínimo o el máximo de los datos).

    Args:
        values: leyes.
        weights: pesos de desagrupamiento.
        cutoffs: cortes crecientes.

    Returns:
        `K + 1` medias (unidad de la ley).
    """
    edges = np.r_[values.min(), cutoffs, values.max()]
    which = np.searchsorted(cutoffs, values, side="left")
    out = np.empty(len(cutoffs) + 1)
    for k in range(len(out)):
        mine = which == k
        if mine.any():
            out[k] = float(np.average(values[mine], weights=weights[mine]))
        else:
            out[k] = float((edges[k] + edges[k + 1]) / 2)
    return out


def etype(cdf: FloatArray, means: FloatArray) -> FloatArray:
    """Ley esperada (E-type) de cada distribución local.

    Args:
        cdf: distribuciones corregidas `(t, K)`.
        means: medias de clase `(K + 1,)`.

    Returns:
        `Σ (F_k − F_{k−1}) · m_k` con `F_0 = 0` y `F_{K+1} = 1` (unidad de la ley).
    """
    padded = np.column_stack([np.zeros(len(cdf)), cdf, np.ones(len(cdf))])
    return np.asarray(np.diff(padded, axis=1) @ means, dtype=np.float64)


def prob_above(
    cdf: FloatArray,
    cutoffs: FloatArray,
    threshold: float,
    values: FloatArray,
    weights: FloatArray,
) -> FloatArray:
    """Probabilidad de superar una ley según la distribución local de cada bloque.

    Dentro de la clase que contiene la ley, la probabilidad se reparte como los datos
    desagrupados de esa clase. Interpolar en línea recta la infla en la última: con leyes muy
    asimétricas la clase llega hasta el máximo, pero casi todos sus datos están cerca del corte.

    Args:
        cdf: distribuciones corregidas `(t, K)`.
        cutoffs: cortes crecientes `(K,)`.
        threshold: ley (unidad de los cortes).
        values: leyes de los datos del dominio.
        weights: pesos de desagrupamiento de los datos.

    Returns:
        `1 − F(threshold)` por fila.

    Raises:
        ValueError: si los cortes no son crecientes.
    """
    if np.any(np.diff(cutoffs) <= 0):
        raise ValueError("los cortes deben ser estrictamente crecientes")
    j = int(np.searchsorted(cutoffs, threshold, side="right"))  # cortes ≤ la ley
    data = np.r_[0.0, declustered_cdf(values, weights, cutoffs), 1.0]
    here = float(declustered_cdf(values, weights, np.array([threshold]))[0])
    mass = data[j + 1] - data[j]
    share = (here - data[j]) / mass if mass > 0 else 0.0
    padded = np.column_stack([np.zeros(len(cdf)), cdf, np.ones(len(cdf))])
    value = padded[:, j] + share * (padded[:, j + 1] - padded[:, j])
    return np.asarray(1.0 - value, dtype=np.float64)
