"""Métricas de los modelos de ML (tarea 7.1)."""

from typing import Final

import numpy as np
from numpy.typing import NDArray
from scipy.stats import rankdata
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
REGRESSION_METRICS: Final = ("n", "bias", "rmse", "r2", "spearman", "auc")


def ranking_auc(positive: NDArray[np.bool_], score: FloatArray) -> float:
    """Probabilidad de que un caso positivo tenga mayor puntaje que uno negativo (AUC).

    Args:
        positive: casos positivos.
        score: puntaje de cada caso.

    Returns:
        Entre 0 y 1; 0.5 es azar. NaN si falta alguna de las dos clases.
    """
    n = int(positive.sum())
    others = len(positive) - n
    if not n or not others:
        return float("nan")
    ranks = rankdata(score)
    return float((ranks[positive].sum() - n * (n + 1) / 2) / (n * others))


def regression_metrics(true: FloatArray, estimate: FloatArray, cutoff: float) -> dict[str, float]:
    """Métricas de una ley estimada (`REGRESSION_METRICS`).

    Args:
        true: valores reales (ppb).
        estimate: estimaciones (ppb).
        cutoff: ley de corte (ppb).

    Returns:
        `n`; `bias`, diferencia relativa de las medias; `rmse` (ppb); `r2`, varianza explicada;
        `spearman`, correlación de rangos; `auc`, qué tan bien ordena lo que supera el corte.
        NaN donde no se puede calcular.
    """
    nan = float("nan")
    out = dict.fromkeys(REGRESSION_METRICS, nan) | {"n": float(len(true))}
    if len(true) < 2:
        return out
    error = estimate - true
    spread = float(np.var(true))
    mse = float((error**2).mean())
    varies = spread > 0 and float(np.ptp(estimate)) > 0
    return out | {
        "bias": float(estimate.mean() / true.mean() - 1),
        "rmse": float(np.sqrt(mse)),
        "r2": 1 - mse / spread if spread > 0 else nan,
        "spearman": float(np.corrcoef(rankdata(true), rankdata(estimate))[0, 1]) if varies else nan,
        "auc": ranking_auc(true >= cutoff, estimate),
    }


def classification_metrics(true: NDArray[np.str_], predicted: NDArray[np.str_]) -> dict[str, float]:
    """Métricas de una clasificación.

    Args:
        true: clase real.
        predicted: clase predicha.

    Returns:
        `accuracy`, aciertos; `balanced_accuracy`, promedio de aciertos por clase; `macro_f1`,
        promedio del F1 por clase.
    """
    return {
        "accuracy": float(accuracy_score(true, predicted)),
        "balanced_accuracy": float(balanced_accuracy_score(true, predicted)),
        "macro_f1": float(f1_score(true, predicted, average="macro", zero_division=0)),
    }


def conformal_widening(
    true: FloatArray,
    low: FloatArray,
    high: FloatArray,
    folds: IntArray,
    strata: NDArray[np.str_],
    coverage: float,
    min_rows: int,
) -> FloatArray:
    """Cuánto ampliar un rango para que cubra lo que promete (regresión cuantílica conforme).

    La ampliación de cada grupo sale solo de los errores de los demás grupos, y por estrato: sin
    eso, el rango cubre de más en unos dominios y de menos en otros.

    Args:
        true: valores reales.
        low: límite inferior fuera de grupo, en la misma escala.
        high: límite superior fuera de grupo.
        folds: grupo de validación de cada fila.
        strata: estrato de cada fila (dominio).
        coverage: cobertura buscada (fracción).
        min_rows: filas mínimas de los demás grupos para calibrar un estrato por separado.

    Returns:
        Ampliación por fila, que se resta a `low` y se suma a `high`; negativa si el rango sobra.
        Un estrato con menos de `min_rows` filas en los demás grupos usa las de todos.
    """
    miss = np.maximum(low - true, true - high)
    out = np.empty(len(true))
    for fold in np.unique(folds):
        held = folds == fold
        for stratum in np.unique(strata[held]):
            inside = strata == stratum
            known = ~held & inside
            if known.sum() < min_rows:
                known = ~held
            out[held & inside] = np.quantile(miss[known], coverage)
    return out
