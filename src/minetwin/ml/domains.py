"""Caso 2 (tarea 7.1): dominio desde la geoquímica, para revisar el logueo."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import DomainModelConfig, MlConfig
from minetwin.ml.boosting import class_predictor
from minetwin.ml.evaluate import classification_metrics
from minetwin.ml.features import log_elements
from minetwin.ml.spatial_cv import OFFICIAL_SCHEME, out_of_fold
from minetwin.utils.seeds import derive_seed

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
METRIC_COLUMNS: Final = ("scheme", "n", "accuracy", "balanced_accuracy", "macro_f1")
CONFUSION_COLUMNS: Final = ("logged", "predicted", "n", "share")
REVIEW_COLUMNS: Final = (
    "hole_id",
    "depth_from",
    "depth_to",
    "length_m",
    "logged",
    "predicted",
    "probability",
)


@dataclass(frozen=True)
class DomainCase:
    """Resultados del caso 2.

    Attributes:
        metrics: `METRIC_COLUMNS` por esquema de validación.
        confusion: `CONFUSION_COLUMNS`, con el esquema oficial; `share` es sobre lo logueado.
        review: `REVIEW_COLUMNS`, tramos donde la geoquímica contradice el logueo.
    """

    metrics: pd.DataFrame
    confusion: pd.DataFrame
    review: pd.DataFrame


def review_runs(
    data: pd.DataFrame,
    classes: NDArray[np.str_],
    probability: FloatArray,
    config: DomainModelConfig,
    measured: NDArray[np.bool_],
) -> pd.DataFrame:
    """Tramos continuos donde la geoquímica contradice el dominio logueado.

    Args:
        data: compósitos (`hole_id`, `depth_from`, `depth_to`, `domain`).
        classes: dominios, en el orden de las columnas de `probability`.
        probability: probabilidad de cada dominio, fuera de grupo; NaN si el modelo no lo vio, y
            entonces no se avisa.
        config: umbrales del aviso y largo mínimo (m).
        measured: compósitos con algún elemento ensayado además del Au. Sin ellos no hay geoquímica
            que contradiga el logueo, y no se avisa.

    Returns:
        `REVIEW_COLUMNS`, del tramo más largo al más corto; `probability` es la media del dominio
        predicho.
    """
    logged = data["domain"].to_numpy(dtype=np.str_)
    own = probability[np.arange(len(data)), np.searchsorted(classes, logged)]
    best = np.nanmax(probability, axis=1)
    table = pd.DataFrame(
        {
            "hole_id": data["hole_id"].astype(str).to_numpy(),
            "depth_from": data["depth_from"].to_numpy(dtype=np.float64),
            "depth_to": data["depth_to"].to_numpy(dtype=np.float64),
            "logged": logged,
            "predicted": classes[np.nanargmax(probability, axis=1)],
            "probability": best,
            "flag": measured
            & (own < config.max_logged_probability)
            & (best > config.min_other_probability),
        }
    ).sort_values(["hole_id", "depth_from"], ignore_index=True)
    same = ["hole_id", "logged", "predicted", "flag"]
    broken = (table[same] != table[same].shift()).any(axis=1)
    broken |= (table["depth_from"] - table["depth_to"].shift()).abs() > 0.01
    runs = (
        table.assign(run=broken.cumsum())[table["flag"]]
        .groupby("run")
        .agg(
            hole_id=("hole_id", "first"),
            depth_from=("depth_from", "min"),
            depth_to=("depth_to", "max"),
            logged=("logged", "first"),
            predicted=("predicted", "first"),
            probability=("probability", "mean"),
        )
    )
    runs["length_m"] = runs["depth_to"] - runs["depth_from"]
    runs = runs[runs["length_m"] >= config.min_run_m - 1e-9]
    ordered = runs.sort_values(["length_m", "hole_id", "depth_from"], ascending=[False, True, True])
    return ordered[list(REVIEW_COLUMNS)].reset_index(drop=True)


def run_domain_case(
    composites: pd.DataFrame,
    folds: Mapping[str, IntArray],
    config: MlConfig,
    seed: int,
) -> DomainCase:
    """Valida el clasificador de dominio y busca tramos mal logueados.

    Args:
        composites: compósitos con dominio de estimación.
        folds: salida de `cv_folds` para `composites`.
        config: `configs/ml.yaml`.
        seed: semilla.

    Returns:
        Métricas, matriz de confusión y tramos para revisar.
    """
    x = log_elements(composites, [config.grade.target, *config.grade.elements], config.log_floor)
    y = composites["domain"].to_numpy(dtype=np.str_)
    classes = np.unique(y)
    predict = class_predictor(classes, config.model, derive_seed(seed, "domain"))
    rows = []
    official = np.empty((0, 0))
    for scheme, fold in folds.items():
        probability = out_of_fold(predict, x, y, fold, config.model.workers)
        values = classification_metrics(y, classes[np.nanargmax(probability, axis=1)])
        rows.append((scheme, len(y), *(values[m] for m in METRIC_COLUMNS[2:])))
        if scheme == OFFICIAL_SCHEME:
            official = probability
    counts = pd.crosstab(y, classes[np.nanargmax(official, axis=1)]).reindex(
        index=classes, columns=classes, fill_value=0
    )
    share = counts.div(counts.sum(axis=1), axis=0)
    confusion = pd.DataFrame(
        [(a, b, int(counts.loc[a, b]), float(share.loc[a, b])) for a in classes for b in classes],
        columns=list(CONFUSION_COLUMNS),
    )
    measured = composites[list(config.grade.elements)].notna().any(axis=1).to_numpy()
    return DomainCase(
        metrics=pd.DataFrame(rows, columns=list(METRIC_COLUMNS)),
        confusion=confusion,
        review=review_runs(composites, classes, official, config.domain, measured),
    )
