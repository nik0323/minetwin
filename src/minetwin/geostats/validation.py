"""Validación del modelo de bloques: vecino más cercano, swaths, validación cruzada y QKNA (4.3).

PLAN §6 M5 (puntos 1–4 y 6). Diseño en
`docs/superpowers/specs/2026-12-21-validacion-modelo-design.md`. Todo el kriging pasa por
`minetwin.geostats.kriging.krige` (el mismo núcleo validado contra pykrige y gstools).
"""

from collections.abc import Sequence
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import SearchConfig
from minetwin.geostats.kriging import krige
from minetwin.geostats.variography import VariogramModel

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]

SWATH_COLUMNS: Final = (
    "band_center",
    "blocks",
    "ok_mean",
    "nn_mean",
    "composites",
    "composite_mean",
)
CROSSVAL_METRICS: Final = (
    "n",
    "mean_true",
    "mean_estimate",
    "mean_error",
    "rmse",
    "correlation",
    "slope",
    "z_mean",
    "z_variance",
    "skill",
)
"""Métricas de la validación cruzada: compósitos estimados, medias del valor real y estimado,
error medio (estimado − real) y RMSE (unidad de la ley), correlación, pendiente de la regresión del
real sobre el estimado, media / varianza del error estandarizado `(estimado − real) / σ_OK` y
ganancia frente a la media de los demás grupos (`1 − MSE / MSE de esa media`;
≤ 0: el kriging no aporta)."""
QKNA_COLUMNS: Final = (
    "max_samples",
    "blocks",
    "mean_efficiency",
    "mean_slope",
    "slope_above",
    "mean_samples",
)
_POINT: Final = np.zeros((1, 3))


def nearest_values(data: FloatArray, values: FloatArray, targets: FloatArray) -> FloatArray:
    """Valor del dato más cercano (distancia euclidiana) de cada objetivo.

    Args:
        data: coordenadas de los datos `(n, 3)` (m).
        values: valores de los datos `(n,)`.
        targets: coordenadas de los objetivos `(t, 3)` (m).

    Returns:
        Valores `(t,)` (unidad de los datos).
    """
    from scipy.spatial import KDTree

    _, idx = KDTree(data).query(targets)
    return np.asarray(values, dtype=np.float64)[np.asarray(idx, dtype=np.int64)]


def swath_table(
    blocks: pd.DataFrame, composites: pd.DataFrame, axis: str, width_m: float, min_blocks: int
) -> pd.DataFrame:
    """Medias por franja a lo largo de un eje (swath plot).

    Args:
        blocks: bloques estimados con la coordenada `axis` y columnas `ok` y `nn`.
        composites: compósitos con la coordenada `axis` y la columna `grade`.
        axis: coordenada (`x`, `y` o `z`).
        width_m: ancho de la franja (m).
        min_blocks: bloques mínimos para informar una franja.

    Returns:
        `SWATH_COLUMNS` por franja informada (centro en m o msnm), ordenadas por centro.
    """
    block_band = np.floor(blocks[axis].to_numpy(dtype=np.float64) / width_m).astype(np.int64)
    comp_band = np.floor(composites[axis].to_numpy(dtype=np.float64) / width_m).astype(np.int64)
    by_block = (
        blocks.assign(_band=block_band)
        .groupby("_band")
        .agg(blocks=("ok", "size"), ok_mean=("ok", "mean"), nn_mean=("nn", "mean"))
    )
    by_comp = (
        composites.assign(_band=comp_band)
        .groupby("_band")
        .agg(composites=("grade", "size"), composite_mean=("grade", "mean"))
    )
    table = by_block[by_block["blocks"] >= min_blocks].join(by_comp, how="left")
    table["composites"] = table["composites"].fillna(0).astype(np.int64)
    table = table.reset_index()
    table["band_center"] = (table["_band"] + 0.5) * width_m
    return table[list(SWATH_COLUMNS)].sort_values("band_center", ignore_index=True)


def cross_validate(
    data: FloatArray,
    values: FloatArray,
    holes: IntArray,
    groups: IntArray,
    model: VariogramModel,
    search: SearchConfig,
) -> pd.DataFrame:
    """Validación cruzada agrupada: cada dato se estima por OK puntual sin los de su grupo.

    Args:
        data: coordenadas de los datos `(n, 3)` (m).
        values: valores `(n,)` (unidad de la ley).
        holes: código del sondaje de cada dato (límite por sondaje de la búsqueda).
        groups: grupo de cada dato (sondaje o plataforma) que se deja fuera junto.
        model: modelo de variograma.
        search: vecindario de búsqueda.

    Returns:
        `estimate`, `variance` (varianza OK), `n_samples` y `group_mean` (media de los datos de los
        demás grupos) por dato, en el orden de entrada; NaN donde no quedan vecinos suficientes.
    """
    out = pd.DataFrame(
        {
            "estimate": np.full(len(values), np.nan),
            "variance": np.full(len(values), np.nan),
            "n_samples": np.zeros(len(values), dtype=np.int64),
            "group_mean": np.full(len(values), np.nan),
        }
    )
    for group in np.unique(groups):
        held = groups == group
        train = ~held
        result = krige(
            data[train], values[train], holes[train], data[held], model, _POINT, search, 0.0
        )
        rows = np.flatnonzero(held)
        out.loc[rows, "estimate"] = result["ok"].to_numpy()
        out.loc[rows, "variance"] = result["ok_var"].to_numpy()
        out.loc[rows, "n_samples"] = result["n_samples"].to_numpy()
        if train.any():
            out.loc[rows, "group_mean"] = float(values[train].mean())
    return out


def crossval_metrics(
    true: FloatArray, estimate: FloatArray, variance: FloatArray, group_mean: FloatArray
) -> dict[str, float]:
    """Métricas de la validación cruzada (`CROSSVAL_METRICS`).

    Args:
        true: valores reales.
        estimate: estimaciones (NaN = sin estimar; no cuentan).
        variance: varianzas de kriging.
        group_mean: media de los demás grupos por dato (la referencia de `skill`).

    Returns:
        Métricas; con menos de dos estimaciones, NaN salvo `n`.
    """
    ok = np.isfinite(estimate) & np.isfinite(true)
    t, e = true[ok], estimate[ok]
    v = variance[ok]
    nan = float("nan")
    if t.size < 2:
        return dict.fromkeys(CROSSVAL_METRICS, nan) | {"n": float(t.size)}
    error = e - t
    spread = float(np.var(e, ddof=1))
    z = error[v > 0] / np.sqrt(v[v > 0])
    reference = float(((group_mean[ok] - t) ** 2).mean())
    return {
        "n": float(t.size),
        "mean_true": float(t.mean()),
        "mean_estimate": float(e.mean()),
        "mean_error": float(error.mean()),
        "rmse": float(np.sqrt((error**2).mean())),
        "correlation": float(np.corrcoef(t, e)[0, 1]),
        "slope": float(np.cov(t, e)[0, 1] / spread) if spread > 0 else nan,
        "z_mean": float(z.mean()) if z.size else nan,
        "z_variance": float(z.var()) if z.size else nan,
        "skill": 1 - float((error**2).mean()) / reference if reference > 0 else nan,
    }


def resampled_interval(
    data: FloatArray,
    values: FloatArray,
    holes: IntArray,
    groups: IntArray,
    targets: FloatArray,
    model: VariogramModel,
    offsets: FloatArray,
    search: SearchConfig,
    draws: int,
    rng: np.random.Generator,
) -> tuple[float, float]:
    """Factores P5–P95 de `media OK / media NN` por el azar de qué plataformas se perforaron.

    Cada sorteo repite las dos estimaciones con la mitad de los grupos y compara `ln(OK / NN)` con
    el de todos los datos en los mismos bloques. Con la mitad sin reposición, el desvío de una media
    de grupos independientes imita al de la muestra completa frente a la verdad; aquí es aproximado
    y tiende a exagerarlo, porque una malla más rala interpola peor. Por lo mismo cambia el nivel, y
    los desvíos se miden desde su mediana. El intervalo es el reflejado: si las mitades se desvían
    hacia arriba, la verdad queda hacia abajo. El variograma queda fijo.

    Args:
        data: coordenadas de los datos `(n, 3)` (m).
        values: valores `(n,)` (unidad de la ley).
        holes: código del sondaje de cada dato.
        groups: grupo de cada dato (plataforma) que se sortea junto.
        targets: centros de los bloques `(t, 3)` (m).
        model: modelo de variograma.
        offsets: discretización del bloque `(d, 3)` (m).
        search: vecindario de búsqueda.
        draws: sorteos.
        rng: generador aleatorio.

    Returns:
        `(bajo, alto)`: factores por los que multiplicar la razón OK / NN; NaN si ningún sorteo
        estima bloques con medias positivas.
    """

    def estimates(keep: NDArray[np.bool_]) -> tuple[FloatArray, FloatArray]:
        x, z = data[keep], values[keep]
        ok = krige(x, z, holes[keep], targets, model, offsets, search, 0.0)["ok"]
        return ok.to_numpy(dtype=np.float64), nearest_values(x, z, targets)

    codes = np.unique(groups)
    full = estimates(np.ones(len(values), dtype=np.bool_))
    deviations = []
    for _ in range(draws):
        half = estimates(np.isin(groups, rng.choice(codes, codes.size // 2, replace=False)))
        both = np.isfinite(half[0]) & np.isfinite(full[0])
        if not both.any():
            continue
        means = np.array([part[both].mean() for part in (*half, *full)])
        if (means > 0).all():
            logs = np.log(means)
            deviations.append(logs[0] - logs[1] - logs[2] + logs[3])
    if not deviations:
        return float("nan"), float("nan")
    low, high = np.quantile(np.array(deviations) - np.median(deviations), [0.05, 0.95])
    return float(np.exp(-high)), float(np.exp(-low))


def qkna_curve(
    data: FloatArray,
    values: FloatArray,
    holes: IntArray,
    targets: FloatArray,
    model: VariogramModel,
    offsets: FloatArray,
    search: SearchConfig,
    max_samples: Sequence[int],
    slope_threshold: float,
) -> pd.DataFrame:
    """Eficiencia y pendiente del OK según el máximo de muestras (QKNA).

    Args:
        data: coordenadas de los datos `(n, 3)` (m).
        values: valores `(n,)` (unidad de la ley).
        holes: código del sondaje de cada dato.
        targets: centros de los bloques de la muestra `(t, 3)` (m).
        model: modelo de variograma.
        offsets: discretización del bloque `(d, 3)` (m).
        search: vecindario base; cambian `max_samples` (y `min_samples` si lo supera) y los
            candidatos, que crecen con el máximo.
        max_samples: máximos a comparar.
        slope_threshold: pendiente mínima de un bloque bien estimado.

    Returns:
        `QKNA_COLUMNS` por máximo: bloques estimados, eficiencia y pendiente medias, fracción con
        pendiente ≥ `slope_threshold` y muestras medias usadas.
    """
    rows = []
    for n in max_samples:
        variant = search.model_copy(
            update={
                "max_samples": n,
                "min_samples": min(search.min_samples, n),
                "candidates": max(search.candidates, 4 * n),
            }
        )
        result = krige(data, values, holes, targets, model, offsets, variant, 0.0)
        done = result[result["ok"].notna()]
        rows.append(
            {
                "max_samples": n,
                "blocks": len(done),
                "mean_efficiency": float(done["efficiency"].mean()),
                "mean_slope": float(done["slope"].mean()),
                "slope_above": float((done["slope"] >= slope_threshold).mean())
                if len(done)
                else float("nan"),
                "mean_samples": float(done["n_samples"].mean()),
            }
        )
    return pd.DataFrame(rows, columns=list(QKNA_COLUMNS))
