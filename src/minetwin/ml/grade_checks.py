"""Límites del modelo de ley (tarea 7.4, ADR-040): franja sin datos y sesgo por dominio."""

from collections.abc import Mapping, Sequence
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import MlConfig
from minetwin.ml.boosting import mean_predictor, quantile_predictor
from minetwin.ml.evaluate import (
    REGRESSION_METRICS,
    ratio_interval,
    regression_metrics,
    stratum_factors,
)
from minetwin.ml.features import POSITION, grade_features
from minetwin.ml.grade import (
    ALL_DOMAINS,
    EVERYWHERE,
    QUANTILES,
    GradeCase,
    domain_mean_predictor,
)
from minetwin.ml.spatial_cv import (
    OFFICIAL_SCHEME,
    buffered_training,
    distance_to_training,
    out_of_fold,
    spatial_groups,
    thinned_training,
)
from minetwin.utils.seeds import derive_seed, make_rng

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
THINNED: Final = "geochem_thinned"
"""El mismo modelo sin igual cantidad de datos, por bloques al azar: separa cercanía y cantidad."""
RICH: Final = "RICOS"
"""Compósitos de los bloques con más metal."""
REST: Final = "RESTO"
"""Compósitos de los demás bloques."""
BUFFER_COLUMNS: Final = (
    "repeat",
    "buffer_m",
    "model",
    "domain",
    "train_n",
    "distance_m",
    *REGRESSION_METRICS,
    "coverage",
)
BIAS_COLUMNS: Final = (
    "domain",
    "n",
    "blocks",
    "bias",
    "bias_low",
    "bias_high",
    "bias_uncapped",
    "uncapped_low",
    "uncapped_high",
    "corrected_bias",
    "rmse",
    "corrected_rmse",
    "mse_ratio",
    "ratio_low",
    "ratio_high",
)


def _places(domain: NDArray[np.str_], whole: str) -> list[tuple[str, NDArray[np.bool_]]]:
    """Todo el depósito y cada dominio, con sus filas."""
    everything = (whole, np.ones(len(domain), dtype=np.bool_))
    return [everything, *((str(d), domain == d) for d in np.unique(domain))]


def richest_blocks(blocks: NDArray[np.str_], grade: FloatArray, count: int) -> NDArray[np.bool_]:
    """Filas de los `count` bloques con mayor suma de ley (metal; compósitos del mismo largo)."""
    index = np.unique(blocks, return_inverse=True)[1]
    metal = np.bincount(index, weights=grade)
    return np.isin(index, np.argsort(-metal, kind="stable")[:count])


def buffer_table(
    composites: pd.DataFrame,
    intervals: pd.DataFrame,
    repeats: Sequence[Mapping[str, IntArray]],
    case: GradeCase,
    config: MlConfig,
    cutoff: float,
    seed: int,
) -> pd.DataFrame:
    """Métricas del modelo de ley al alejar los datos de entrenamiento (tabla `ml_grade_buffer`).

    Args:
        composites: los compósitos con que se calculó `case`.
        intervals: gold `intervals_merged` (roca logueada).
        repeats: los mismos repartos de los grupos.
        case: salida de `run_grade_case`.
        config: `configs/ml.yaml`.
        cutoff: ley de corte (ppb).
        seed: la misma semilla que recibió `run_grade_case`.

    Returns:
        `BUFFER_COLUMNS` por reparto, franja (m; 0 = bloques vecinos), modelo y lugar (todo, cada
        dominio, `RICH` y `REST`), siempre en los mismos compósitos: una franja que deja algún grupo
        sin datos de entrenamiento no se mide. `train_n`, compósitos de entrenamiento por grupo
        (promedio); `distance_m`, mediana de la distancia al más cercano (m); `coverage`, parte de
        los ensayos dentro del rango P10–P90 que da el modelo (solo `geochem` en el primer reparto;
        NaN en el resto).
    """
    y = composites[config.grade.target].to_numpy(dtype=np.float64)
    log_y = np.log10(y)
    x = grade_features(composites, intervals, config.grade.elements, config.log_floor)
    points = composites[list(POSITION)].to_numpy(dtype=np.float64)
    holes = composites["hole_id"].to_numpy(dtype=np.str_)
    blocks = spatial_groups(composites, config.cv)["block"]
    rich = richest_blocks(blocks, y, config.grade.rich_blocks)
    places = _places(composites["domain"].to_numpy(dtype=np.str_), EVERYWHERE)
    places += [(RICH, rich), (REST, ~rich)]
    boosted = mean_predictor(config.model, derive_seed(seed, "grade"))
    limits = [
        quantile_predictor(QUANTILES[k], config.model, derive_seed(seed, "q", k)) for k in (0, 2)
    ]
    workers = config.model.workers
    official = [folds[OFFICIAL_SCHEME] for folds in repeats]
    kept = {
        b: [buffered_training(points, holes, fold, b) for fold in official]
        for b in (0.0, *config.grade.buffers_m)
    }
    usable = {
        b: trainings
        for b, trainings in kept.items()
        if all(rows.any() for training in trainings for rows in training.values())
    }
    rows: list[tuple[object, ...]] = []
    for repeat, fold in enumerate(official):
        for buffer_m, by_repeat in usable.items():
            near = by_repeat[repeat]
            trainings = {"geochem": near, "domain_mean": near}
            if buffer_m:
                rng = make_rng(seed, "thinned", repeat, int(buffer_m))
                trainings[THINNED] = thinned_training(blocks, fold, near, rng)
            inside: NDArray[np.bool_] | None = None
            if repeat == 0:
                if buffer_m:
                    low, high = (out_of_fold(p, x, log_y, fold, workers, near) for p in limits)
                    # La ampliación es la que ya tiene el modelo: se prueba su rango, no otro.
                    low, high = low - case.widening, high + case.widening
                else:
                    low, high = (np.log10(case.predictions[c]) for c in ("p10", "p90"))
                    low, high = np.asarray(low), np.asarray(high)
                inside = (log_y >= np.minimum(low, high)) & (log_y <= np.maximum(low, high))
            for model, training in trainings.items():
                if model == "domain_mean":
                    estimate = out_of_fold(domain_mean_predictor, x, y, fold, 1, training)
                elif buffer_m:
                    estimate = out_of_fold(boosted, x, y, fold, workers, training)
                else:
                    estimate = case.official[repeat]
                distance = distance_to_training(points, fold, training)
                size = float(np.mean([kept.sum() for kept in training.values()]))
                for place, here in places:
                    values = regression_metrics(y[here], estimate[here], cutoff)
                    covered = float("nan")
                    if inside is not None and model == "geochem" and here.any():
                        covered = float(inside[here].mean())
                    typical = float(np.median(distance[here])) if here.any() else float("nan")
                    measured = (values[m] for m in REGRESSION_METRICS)
                    rows.append((repeat, buffer_m, model, place, size, typical, *measured, covered))
    return pd.DataFrame(rows, columns=list(BUFFER_COLUMNS))


def bias_table(
    composites: pd.DataFrame,
    repeats: Sequence[Mapping[str, IntArray]],
    case: GradeCase,
    config: MlConfig,
    seed: int,
) -> pd.DataFrame:
    """Sesgo por dominio, su intervalo y qué haría corregirlo (tabla `ml_grade_bias`).

    La corrección, que no se aplica, multiplica cada dominio por ensayado / predicho en
    los demás grupos. El intervalo (P5–P95) sortea bloques con reposición y deja fijo el modelo.

    Args:
        composites: los compósitos con que se calculó `case`.
        repeats: los mismos repartos de los grupos.
        case: salida de `run_grade_case`.
        config: `configs/ml.yaml`.
        seed: semilla.

    Returns:
        `BIAS_COLUMNS` para el total y cada dominio: sesgos como fracción de la ley media, contra el
        Au con tope (el que se predice) y sin tope (`uncapped`); `rmse`
        en ppb; `mse_ratio`, error cuadrático corregido sobre el original, con su intervalo. Los
        intervalos son NaN con menos de `min_bias_blocks` bloques.
    """
    y = composites[config.grade.target].to_numpy(dtype=np.float64)
    uncapped = composites[config.grade.target.removesuffix("_cap")].to_numpy(dtype=np.float64)
    domain = composites["domain"].to_numpy(dtype=np.str_)
    blocks = pd.factorize(spatial_groups(composites, config.cv)["block"])[0].astype(np.int64)
    grade = config.grade
    corrected = np.stack(
        [
            estimate
            * stratum_factors(
                y, estimate, folds[OFFICIAL_SCHEME], domain, config.grade.min_calibration
            )
            for estimate, folds in zip(case.official, repeats, strict=True)
        ]
    )
    before, after = (((e - y) ** 2).mean(axis=0) for e in (case.official, corrected))
    mean, fixed = case.official.mean(axis=0), corrected.mean(axis=0)
    rows = []
    for place, here in _places(domain, ALL_DOMAINS):
        groups = blocks[here]
        (low, high), (low_uncapped, high_uncapped), error = (
            ratio_interval(
                top[here], bottom[here], groups, grade.bias_draws, grade.min_bias_blocks, seed
            )
            for top, bottom in ((mean, y), (mean, uncapped), (after, before))
        )
        total = float(y[here].sum())
        rows.append(
            (
                place,
                int(here.sum()),
                len(np.unique(groups)),
                float(mean[here].sum()) / total - 1,
                low - 1,
                high - 1,
                float(mean[here].sum() / uncapped[here].sum()) - 1,
                low_uncapped - 1,
                high_uncapped - 1,
                float(fixed[here].sum()) / total - 1,
                float(np.sqrt(before[here].mean())),
                float(np.sqrt(after[here].mean())),
                float(after[here].sum() / before[here].sum()),
                *error,
            )
        )
    return pd.DataFrame(rows, columns=list(BIAS_COLUMNS))
