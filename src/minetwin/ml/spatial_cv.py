"""Validación cruzada espacial (tarea 7.1, ADR-012): grupos anidados que nunca parten un sondaje.

`random` existe solo para medir cuánto infla las métricas la cercanía entre muestras (ADR-032):
nunca se usa para elegir ni para informar un modelo.
"""

from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import CrossValidationConfig
from minetwin.geology.implicit import group_folds, pad_groups
from minetwin.utils.seeds import derive_seed, make_rng

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
BoolArray = NDArray[np.bool_]
Training = Mapping[int, BoolArray]
"""Grupo de validación → filas con que se entrena para predecirlo."""
Predict = Callable[[pd.DataFrame, NDArray[np.generic], pd.DataFrame], FloatArray]
"""`(variables, respuesta, variables nuevas) → predicción`."""

SCHEMES: Final = ("random", "hole", "pad", "block")
SCHEME_LABELS: Final = {
    "random": "Al azar",
    "hole": "Sondaje",
    "pad": "Plataforma",
    "block": "Bloque",
}
OFFICIAL_SCHEME: Final = "block"
"""El esquema cuya métrica se informa: el que más aleja la prueba de los datos. Los bloques son
vecinos, sin franja de separación: el efecto de alejar los datos se mide aparte (ADR-040)."""


def spatial_groups(
    samples: pd.DataFrame, config: CrossValidationConfig
) -> dict[str, NDArray[np.str_]]:
    """Grupo espacial de cada muestra: sondaje ⊂ plataforma ⊂ bloque.

    El bloque se asigna a la plataforma completa, por el promedio de sus collares, para que un
    sondaje inclinado que cruza dos bloques no quede repartido.

    Args:
        samples: `hole_id`, `depth_from` (m) y `x_mid`, `y_mid`, `z_mid` (m, m, msnm).
        config: distancia entre collares de una plataforma y lado del bloque (m).

    Returns:
        `hole`, `pad` y `block`, en el orden de las filas.
    """
    holes = samples["hole_id"].to_numpy(dtype=np.str_)
    pads = pad_groups(samples, config.pad_m)
    collars = (
        samples.assign(pad=pads)
        .sort_values(["hole_id", "depth_from"])
        .groupby("hole_id")
        .head(1)
        .groupby("pad")[["x_mid", "y_mid"]]
        .mean()
    )
    cell = np.floor(collars.to_numpy(dtype=np.float64) / config.block_m).astype(np.int64)
    of_pad = dict(zip(collars.index, (f"B{i}_{j}" for i, j in cell), strict=True))
    blocks = np.asarray([of_pad[p] for p in pads], dtype=np.str_)
    return {"hole": holes, "pad": pads, "block": blocks}


def cv_folds(
    groups: Mapping[str, NDArray[np.str_]], config: CrossValidationConfig, seed: int
) -> dict[str, IntArray]:
    """Grupo de validación de cada muestra en cada esquema.

    Args:
        groups: salida de `spatial_groups`.
        config: número de grupos de validación.
        seed: semilla.

    Returns:
        Esquema (`SCHEMES`) → número de grupo, desde 0.

    Raises:
        ValueError: si algún esquema tiene menos de dos grupos espaciales.
    """
    n = len(groups["hole"])
    folds = {"random": make_rng(seed, "random").permutation(n).astype(np.int64) % config.folds}
    for scheme in SCHEMES[1:]:
        available = len(np.unique(groups[scheme]))
        if available < 2:
            label = SCHEME_LABELS[scheme].lower()
            raise ValueError(f"hay {available} {label}: se necesitan al menos dos para validar")
        folds[scheme] = group_folds(
            groups[scheme], min(config.folds, available), derive_seed(seed, scheme)
        )
    return folds


def buffered_training(
    points: FloatArray, holes: NDArray[np.str_], folds: IntArray, buffer_m: float
) -> dict[int, BoolArray]:
    """Filas de entrenamiento de cada grupo con una franja sin datos alrededor de la prueba.

    Args:
        points: coordenadas (m, m, msnm), una fila por muestra.
        holes: sondaje de cada fila.
        folds: grupo de validación de cada fila.
        buffer_m: ancho de la franja (m); 0 = usar todo lo que no es del grupo.

    Returns:
        Grupo → filas. Un sondaje con alguna muestra a menos de `buffer_m` de la prueba sale entero.
    """
    from scipy.spatial import cKDTree

    out = {}
    for fold in np.unique(folds):
        rest = folds != fold
        distance = cKDTree(points[~rest]).query(points[rest])[0]
        near = np.unique(holes[rest][distance < buffer_m])
        out[int(fold)] = rest & ~np.isin(holes, near)
    return out


def thinned_training(
    groups: NDArray[np.str_], folds: IntArray, training: Training, rng: np.random.Generator
) -> dict[int, BoolArray]:
    """Control de `buffered_training`: quita la misma cantidad de datos, por grupos al azar.

    Args:
        groups: grupo que sale o se queda entero (el bloque espacial) de cada fila.
        folds: grupo de validación de cada fila.
        training: filas que deja la franja.
        rng: generador aleatorio.

    Returns:
        Grupo de validación → filas. Se agregan grupos al azar mientras quepan en la cantidad que
        dejó la franja; si no cabe ninguno, queda el más chico.
    """
    out = {}
    for fold, kept in training.items():
        rest = folds != fold
        names, sizes = np.unique(groups[rest], return_counts=True)
        room, chosen = int(kept.sum()), []
        for k in rng.permutation(len(names)):
            if sizes[k] <= room:
                chosen.append(names[k])
                room -= int(sizes[k])
        out[fold] = rest & np.isin(groups, chosen or [names[np.argmin(sizes)]])
    return out


def distance_to_training(
    points: FloatArray, folds: IntArray, training: Training | None = None
) -> FloatArray:
    """Distancia de cada muestra al dato de entrenamiento más cercano.

    Args:
        points: coordenadas (m, m, msnm), una fila por muestra.
        folds: grupo de validación de cada fila.
        training: filas de entrenamiento de cada grupo; `None` = las de los demás grupos.

    Returns:
        Distancia (m) a la muestra de entrenamiento más cercana; infinita si no hay.
    """
    from scipy.spatial import cKDTree

    out = np.full(len(points), np.inf)
    for fold in np.unique(folds):
        held = folds == fold
        known = ~held if training is None else training[int(fold)]
        if known.any():
            out[held] = cKDTree(points[known]).query(points[held])[0]
    return out


def out_of_fold(
    predict: Predict,
    x: pd.DataFrame,
    y: NDArray[np.generic],
    folds: IntArray,
    workers: int = 1,
    training: Training | None = None,
) -> FloatArray:
    """Predice cada muestra con un modelo que no vio su grupo.

    Args:
        predict: ajusta con las dos primeras entradas y predice la tercera.
        x: variables.
        y: respuesta.
        folds: grupo de validación de cada fila.
        workers: grupos que se ajustan a la vez (LightGBM suelta el GIL); no cambia el resultado.
        training: filas de entrenamiento de cada grupo; `None` = las de los demás grupos.

    Returns:
        Predicción por fila, en el orden de entrada (una o más columnas); NaN si el grupo se
        quedó sin filas de entrenamiento.
    """
    held = [folds == fold for fold in np.unique(folds)]
    known = (
        [~out for out in held] if training is None else [training[int(f)] for f in np.unique(folds)]
    )

    def fit(out: BoolArray, rows: BoolArray) -> FloatArray:
        return predict(x[rows], y[rows], x[out]) if rows.any() else np.full(out.sum(), np.nan)

    with ThreadPoolExecutor(workers) as pool:
        parts = list(pool.map(fit, held, known))
    order = np.argsort(np.concatenate([np.flatnonzero(out) for out in held]))
    return np.concatenate(parts)[order]
