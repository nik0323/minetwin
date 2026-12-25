"""Ensayos anómalos (tarea 7.1, caso 3): cada muestra frente a sus vecinas del mismo sondaje.

En un depósito mineralizado una ley alta no es un error. Lo raro es que una muestra no se parezca a
las que tiene al lado. Se miden dos métodos con errores inyectados: Isolation Forest sobre todas las
diferencias a la vez y una regla simple, la mayor diferencia. Cada uno encuentra errores que el otro
no ve, así que la lista para revisar junta los primeros de ambos.
"""

from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import AnomalyConfig
from minetwin.ml.evaluate import ranking_auc
from minetwin.ml.features import log_elements
from minetwin.utils.seeds import derive_seed, make_rng

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
ERROR_KINDS: Final = {
    "decimal": "Coma corrida (×10) en un elemento",
    "gold_units": "Au en otra unidad (×1 000)",
    "gold_arsenic": "Au y As intercambiados",
    "arsenic_copper": "As y Cu intercambiados",
    "other_sample": "Resultado de otra muestra",
}
METHODS: Final = {
    "isolation_forest": "Isolation Forest",
    "largest_deviation": "Mayor diferencia",
    "combined": "Ambos",
}
DETECTION_COLUMNS: Final = ("error", "method", "auc", "recall")


def local_deviation(logs: pd.DataFrame, holes: pd.Series, neighbors: int) -> pd.DataFrame:
    """Diferencia de cada muestra con la mediana de sus vecinas del sondaje.

    Args:
        logs: elementos en log10, ordenados por sondaje y profundidad.
        holes: sondaje de cada fila.
        neighbors: vecinas a cada lado.

    Returns:
        Diferencias en log10 (1 = diez veces mayor); 0 donde falta la muestra o no hay vecinas.
    """
    grouped = logs.groupby(holes.to_numpy())
    steps = [k for k in range(-neighbors, neighbors + 1) if k]
    around = pd.concat([grouped.shift(k) for k in steps], keys=steps)
    middle = around.groupby(level=1).median()
    return (logs - middle).fillna(0.0)


def largest_deviation(deviation: pd.DataFrame, min_scale: float) -> tuple[FloatArray, pd.Series]:
    """Mayor diferencia de cada muestra, en unidades de la dispersión de cada elemento.

    Args:
        deviation: salida de `local_deviation`.
        min_scale: dispersión mínima (log10); evita dividir por cero en elementos casi siempre bajo
            detección.

    Returns:
        Tamaño de la mayor diferencia y el elemento que la tiene.
    """
    scale = (1.4826 * deviation.abs().median()).clip(lower=min_scale)
    size = deviation.abs() / scale
    return size.max(axis=1).to_numpy(dtype=np.float64), size.idxmax(axis=1)


def isolation_scores(deviation: pd.DataFrame, config: AnomalyConfig, seed: int) -> FloatArray:
    """Rareza de cada muestra según Isolation Forest.

    Args:
        deviation: salida de `local_deviation`.
        config: parámetros del caso 3.
        seed: semilla.

    Returns:
        Entre 0 y 1; mayor es más raro.
    """
    from sklearn.ensemble import IsolationForest

    values = deviation.to_numpy(dtype=np.float64)
    forest = IsolationForest(
        n_estimators=config.trees,
        max_samples=min(config.samples_per_tree, len(values)),
        random_state=seed,
    ).fit(values)
    return -np.asarray(forest.score_samples(values), dtype=np.float64)


def combined_score(one: FloatArray, two: FloatArray) -> FloatArray:
    """Une dos listas: cada muestra vale por su mejor puesto en cualquiera de las dos.

    Args:
        one: puntaje de un método (mayor = más raro).
        two: puntaje del otro.

    Returns:
        Entre 0 y 1; 1 es el primer puesto en alguna lista.
    """
    ranks = [np.argsort(np.argsort(-score, kind="stable"), kind="stable") for score in (one, two)]
    return np.asarray(1 - np.minimum(*ranks) / len(one), dtype=np.float64)


def inject_errors(
    logs: pd.DataFrame, kind: str, rows: IntArray, rng: np.random.Generator
) -> pd.DataFrame:
    """Copia con un error típico de laboratorio o de planilla en las filas elegidas.

    Args:
        logs: elementos en log10.
        kind: clave de `ERROR_KINDS`.
        rows: filas que se alteran.
        rng: generador.

    Returns:
        Tabla nueva; la original no cambia.
    """
    values = logs.to_numpy(dtype=np.float64, copy=True)
    at = {str(name): k for k, name in enumerate(logs.columns)}
    if kind == "decimal":
        values[rows, rng.integers(0, len(at), len(rows))] += 1.0
    elif kind == "gold_units":
        values[rows, at["au_ppb"]] += 3.0
    elif kind == "other_sample":
        others = np.setdiff1d(np.arange(len(values)), rows)
        values[rows] = values[rng.choice(others, len(rows), replace=False)]
    else:
        one, two = ("au_ppb", "as_ppm") if kind == "gold_arsenic" else ("as_ppm", "cu_ppm")
        pair = [at[one], at[two]]
        values[np.ix_(rows, pair)] = values[np.ix_(rows, pair[::-1])]
    return pd.DataFrame(values, columns=logs.columns, index=logs.index)


def unique_assays(intervals: pd.DataFrame) -> pd.DataFrame:
    """Una fila por ensayo, ordenada por sondaje y profundidad.

    `intervals_merged` parte un ensayo que cruza un contacto litológico: aquí cuenta una vez, con su
    largo completo y el dominio de su trozo más largo.
    """
    keys = ["hole_id", "sample_id"]
    pieces = intervals[intervals["sample_id"].notna()]
    length = pieces["depth_to"] - pieces["depth_from"]
    longest = pieces.assign(length=length).sort_values("length", ascending=False, kind="stable")
    limits = pieces.groupby(keys).agg(
        depth_from=("depth_from", "min"), depth_to=("depth_to", "max")
    )
    assays = longest.drop_duplicates(keys).drop(columns=["length", "depth_from", "depth_to"])
    return assays.merge(limits, left_on=keys, right_index=True).sort_values(
        ["hole_id", "depth_from"], ignore_index=True
    )


def detection_table(
    assays: pd.DataFrame, config: AnomalyConfig, floor: float, seed: int
) -> pd.DataFrame:
    """Qué parte de los errores inyectados encuentra cada método.

    Args:
        assays: salida de `unique_assays`.
        config: parámetros del caso 3.
        floor: piso antes del logaritmo (unidad del elemento).
        seed: semilla.

    Returns:
        `DETECTION_COLUMNS`, promedio de `repeats` sorteos: `recall` es la parte de los errores que
        cae entre las muestras que se alcanza a revisar (`review_share`). Una alteración que no
        cambia ningún valor no cuenta como error; sin ninguno, queda en NaN.
    """
    logs = log_elements(assays, config.elements, floor)
    total = len(logs)
    altered, reviewed = (
        max(1, round(share * total)) for share in (config.injected_share, config.review_share)
    )
    rows = []
    for kind in ERROR_KINDS:
        for repeat in range(config.repeats):
            rng = make_rng(seed, "inject", kind, repeat)
            chosen = rng.choice(total, altered, replace=False)
            changed = inject_errors(logs, kind, chosen, rng)
            wrong = (changed.fillna(-np.inf) != logs.fillna(-np.inf)).any(axis=1).to_numpy()
            deviation = local_deviation(changed, assays["hole_id"], config.neighbors)
            forest = isolation_scores(deviation, config, derive_seed(seed, kind, repeat))
            largest = largest_deviation(deviation, config.min_scale)[0]
            scores = (forest, largest, combined_score(forest, largest))
            for method, score in zip(METHODS, scores, strict=True):
                top = np.argsort(-score, kind="stable")[:reviewed]
                recall = wrong[top].sum() / wrong.sum() if wrong.any() else np.nan
                rows.append((kind, method, ranking_auc(wrong, score), recall))
    table = pd.DataFrame(rows, columns=list(DETECTION_COLUMNS))
    return table.groupby(["error", "method"], sort=False).mean().reset_index()


ANOMALY_COLUMNS: Final = (
    "hole_id",
    "sample_id",
    "depth_from",
    "depth_to",
    "domain",
    "score",
    "element",
    "times_neighbors",
)


def find_anomalies(
    assays: pd.DataFrame, config: AnomalyConfig, floor: float, seed: int
) -> pd.DataFrame:
    """Ensayos que conviene revisar primero.

    Args:
        assays: salida de `unique_assays`.
        config: parámetros del caso 3.
        floor: piso antes del logaritmo (unidad del elemento).
        seed: semilla.

    Returns:
        `ANOMALY_COLUMNS` y las leyes, de más a menos raro (`combined_score`); `element` es
        el que más se aparta y `times_neighbors`, cuántas veces es su valor el de sus vecinas.
    """
    deviation = local_deviation(
        log_elements(assays, config.elements, floor), assays["hole_id"], config.neighbors
    )
    largest, element = largest_deviation(deviation, config.min_scale)
    at = deviation.columns.get_indexer(pd.Index(element))
    table = assays.assign(
        score=combined_score(isolation_scores(deviation, config, seed), largest),
        element=element,
        times_neighbors=10 ** deviation.to_numpy()[np.arange(len(deviation)), at],
    )
    top = table.sort_values("score", ascending=False, kind="stable")
    top = top.head(round(config.review_share * len(table)))
    return top[[*ANOMALY_COLUMNS, *config.elements]].reset_index(drop=True)
