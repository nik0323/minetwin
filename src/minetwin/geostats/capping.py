"""Topes de ley: análisis de deciles de Parrish y efecto del tope (tarea 2.4, PLAN §6 M3).

Análisis de deciles (Parrish, 1997): se ordenan las muestras por ley y se reparte el metal
(Σ ley · peso) en deciles de peso acumulado; el decil superior se abre en percentiles. Cada muestra
cae entera en el decil/percentil de su punto medio de peso acumulado. Criterios:

- decil superior con más del 40 % del metal;
- decil superior con más de 2.3 veces el metal del decil 9;
- percentil superior con más del 10 % del metal;
- percentil superior con más de 1.75 veces el metal del percentil 99.

Se considera que hace falta tope cuando lo indica algún criterio de deciles **y** lo confirma alguno
de percentiles (el metal del decil superior está concentrado en pocas muestras). El tope elegido es
un percentil ponderado configurado por dominio (`configs/eda.yaml`).
"""

from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.geostats.stats import weighted_quantile, weighted_stats

FloatArray = NDArray[np.float64]

MIN_SAMPLES: Final = 20


@dataclass(frozen=True)
class ParrishResult:
    """Resultado del análisis de deciles.

    Attributes:
        deciles: `decile` (1–10), `n`, `mean` (unidades de la ley), `metal_pct` (% del metal).
        top_percentiles: `percentile` (91–100), `n`, `mean`, `metal_pct`.
        criteria: nombre del criterio → si se cumple.
        cap_needed: algún criterio de deciles y alguno de percentiles.
    """

    deciles: pd.DataFrame
    top_percentiles: pd.DataFrame
    criteria: dict[str, bool]
    cap_needed: bool


def _sorted_clean(values: FloatArray, weights: FloatArray) -> tuple[FloatArray, FloatArray]:
    values = np.asarray(values, dtype=np.float64)
    weights = np.asarray(weights, dtype=np.float64)
    keep = ~np.isnan(values)
    v, w = values[keep], weights[keep]
    order = np.argsort(v, kind="stable")
    return v[order], w[order]


def _bins(
    v: FloatArray, w: FloatArray, labels: pd.Index, bin_of: NDArray[np.int64]
) -> pd.DataFrame:
    metal = v * w
    frame = pd.DataFrame({"bin": bin_of, "metal": metal, "v": v, "w": w})
    grouped = frame.groupby("bin").agg(n=("v", "size"), metal=("metal", "sum"), weight=("w", "sum"))
    grouped = grouped.reindex(labels, fill_value=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = grouped["metal"] / grouped["weight"]
    return pd.DataFrame(
        {
            "n": grouped["n"].astype(int).to_numpy(),
            "mean": mean.to_numpy(),
            "metal_pct": (100.0 * grouped["metal"] / metal.sum()).to_numpy(),
        }
    )


def parrish_analysis(values: FloatArray, weights: FloatArray) -> ParrishResult:
    """Análisis de deciles de Parrish ponderado.

    Args:
        values: leyes no negativas (unidades de la variable; NaN se ignoran).
        weights: pesos no negativos (largo en m o pesos desagrupados).

    Returns:
        Tablas de deciles y percentiles superiores, criterios y si hace falta tope.
    """
    v, w = _sorted_clean(values, weights)
    if v.size < MIN_SAMPLES:
        raise ValueError(f"se necesitan al menos {MIN_SAMPLES} muestras, hay {v.size}")
    cdf = (np.cumsum(w) - w / 2.0) / w.sum()
    decile_of = np.minimum(np.floor(cdf * 10).astype(np.int64) + 1, 10)
    percentile_of = np.minimum(np.floor(cdf * 100).astype(np.int64) + 1, 100)

    deciles = _bins(v, w, pd.RangeIndex(1, 11), decile_of)
    deciles.insert(0, "decile", range(1, 11))
    top = percentile_of > 90
    top_percentiles = _bins(v[top], w[top], pd.RangeIndex(91, 101), percentile_of[top])
    total_metal = float(np.sum(v * w))
    top_percentiles["metal_pct"] = (
        top_percentiles["metal_pct"] * float(np.sum(v[top] * w[top])) / total_metal
    )
    top_percentiles.insert(0, "percentile", range(91, 101))

    d = deciles["metal_pct"].to_numpy()
    p = top_percentiles["metal_pct"].to_numpy()
    criteria = {
        "top_decile_gt_40pct": bool(d[9] > 40.0),
        "top_decile_gt_2_3x_ninth": bool(d[9] > 2.3 * d[8]),
        "top_percentile_gt_10pct": bool(p[9] > 10.0),
        "top_percentile_gt_1_75x_next": bool(p[9] > 1.75 * p[8]),
    }
    decile_flag = criteria["top_decile_gt_40pct"] or criteria["top_decile_gt_2_3x_ninth"]
    percentile_flag = (
        criteria["top_percentile_gt_10pct"] or criteria["top_percentile_gt_1_75x_next"]
    )
    return ParrishResult(deciles, top_percentiles, criteria, decile_flag and percentile_flag)


@dataclass(frozen=True)
class CapEffect:
    """Efecto de un tope sobre una población.

    Attributes:
        n_capped: muestras con ley mayor que el tope.
        metal_removed_pct: metal (Σ ley · peso) que se quita, en %.
        mean_before: media ponderada sin tope (unidades de la ley).
        mean_after: media ponderada con tope.
        cv_before: coeficiente de variación sin tope.
        cv_after: coeficiente de variación con tope.
    """

    n_capped: int
    metal_removed_pct: float
    mean_before: float
    mean_after: float
    cv_before: float
    cv_after: float


def cap_effect(values: FloatArray, weights: FloatArray, cap: float) -> CapEffect:
    """Efecto de topar las leyes en `cap`.

    Args:
        values: leyes (unidades de la variable; NaN se ignoran).
        weights: pesos no negativos.
        cap: tope (mismas unidades; `inf` = sin tope).

    Returns:
        Muestras topadas, metal removido y media/CV antes y después.
    """
    v, w = _sorted_clean(values, weights)
    capped = np.minimum(v, cap)
    before, after = weighted_stats(v, w), weighted_stats(capped, w)
    metal = float(np.sum(v * w))
    removed = float(np.sum((v - capped) * w))
    return CapEffect(
        n_capped=int(np.sum(v > cap)),
        metal_removed_pct=100.0 * removed / metal if metal > 0 else 0.0,
        mean_before=before.mean,
        mean_after=after.mean,
        cv_before=before.cv,
        cv_after=after.cv,
    )


@dataclass(frozen=True)
class CapDecision:
    """Tope elegido para una población.

    Attributes:
        parrish: análisis de deciles.
        percentile: percentil ponderado configurado (%).
        cap_needed: lo que indica Parrish.
        cap_value: tope (unidades de la ley) o `None` si no hace falta.
        effect: efecto del tope (sin cambios si `cap_value` es `None`).
    """

    parrish: ParrishResult
    percentile: float
    cap_needed: bool
    cap_value: float | None
    effect: CapEffect


def select_cap(values: FloatArray, weights: FloatArray, percentile: float) -> CapDecision:
    """Elige el tope: el percentil ponderado configurado, solo si Parrish indica que hace falta.

    Args:
        values: leyes (unidades de la variable).
        weights: pesos no negativos (m).
        percentile: percentil ponderado del tope, en (0, 100).

    Returns:
        Decisión con el análisis de Parrish, el tope y su efecto.
    """
    if not 0.0 < percentile < 100.0:
        raise ValueError(f"percentile debe estar en (0, 100), es {percentile}")
    parrish = parrish_analysis(values, weights)
    cap = weighted_quantile(values, weights, percentile / 100.0) if parrish.cap_needed else None
    effect = cap_effect(values, weights, cap if cap is not None else float("inf"))
    return CapDecision(parrish, percentile, parrish.cap_needed, cap, effect)


def log_probability_points(values: FloatArray, weights: FloatArray) -> pd.DataFrame:
    """Puntos de la gráfica de probabilidad (ley ordenada vs probabilidad acumulada ponderada).

    Args:
        values: leyes (NaN se ignoran).
        weights: pesos no negativos.

    Returns:
        Tabla `value`, `cum_prob` (punto medio de peso acumulado, en (0, 1)).
    """
    v, w = _sorted_clean(values, weights)
    return pd.DataFrame({"value": v, "cum_prob": (np.cumsum(w) - w / 2.0) / w.sum()})
