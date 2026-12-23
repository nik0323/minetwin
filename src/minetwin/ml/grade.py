"""Caso 1 (tarea 7.1): ley de Au desde la geoquímica, frente al kriging con los mismos grupos."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import GradeModelConfig, MlConfig, SearchConfig
from minetwin.geostats.validation import cross_validate
from minetwin.geostats.variography import VariogramModel
from minetwin.ml.boosting import contributions, fit_mean, mean_predictor, quantile_predictor
from minetwin.ml.evaluate import REGRESSION_METRICS, conformal_widening, regression_metrics
from minetwin.ml.features import POSITION, grade_features
from minetwin.ml.spatial_cv import OFFICIAL_SCHEME, Predict, distance_to_training, out_of_fold
from minetwin.utils.seeds import derive_seed, make_rng

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
ALL_DOMAINS: Final = "TOTAL"
"""Los compósitos que todos los modelos estiman."""
EVERYWHERE: Final = "TODOS"
"""Todos los compósitos, también los que el kriging no alcanza: solo modelos que estiman todo."""
FAR: Final = "LEJOS"
"""Compósitos a más de un bloque del dato de entrenamiento más cercano (esquema oficial)."""
MODELS: Final = {
    "kriging": "Kriging ordinario",
    "domain_mean": "Media del dominio",
    "geochem": "ML con geoquímica y roca",
    "geochem_position": "ML más posición",
}
METRIC_COLUMNS: Final = ("repeat", "scheme", "model", "domain", *REGRESSION_METRICS)
PREDICTION_COLUMNS: Final = (
    "hole_id",
    "depth_from",
    "depth_to",
    "domain",
    "true",
    "estimate",
    "p10",
    "p50",
    "p90",
    "distance_m",
)
SHAP_COLUMNS: Final = ("sample", "feature", "value", "contribution")
INTERVAL_COLUMNS: Final = (
    "domain",
    "n",
    "raw_coverage",
    "coverage",
    "median_ratio",
    "bias",
    "bias_uncapped",
    "widening",
)
QUANTILES: Final = (0.1, 0.5, 0.9)


@dataclass(frozen=True)
class GradeCase:
    """Resultados del caso 1.

    Attributes:
        metrics: `METRIC_COLUMNS` por reparto de los grupos, esquema, modelo y dominio.
        predictions: `PREDICTION_COLUMNS` (ppb), fuera de grupo con el esquema oficial
            y el primer reparto; `distance_m` es la distancia al dato de entrenamiento más cercano.
        intervals: `INTERVAL_COLUMNS`, cobertura del rango P10–P90 antes y después de corregirlo,
            sesgo relativo de la media (promedio de los repartos) contra el Au con tope y sin
            tope, y ampliación del rango (log10) para muestras nuevas.
        shap: `SHAP_COLUMNS`, aporte de cada variable en una muestra de compósitos.
    """

    metrics: pd.DataFrame
    predictions: pd.DataFrame
    intervals: pd.DataFrame
    shap: pd.DataFrame


def domain_mean_predictor(x: pd.DataFrame, y: NDArray[np.generic], new: pd.DataFrame) -> FloatArray:
    """Media de la ley de cada dominio; la media general si el dominio no se vio."""
    values = pd.Series(np.asarray(y, dtype=np.float64), index=x.index)
    means = values.groupby(x["domain"].astype(str)).mean()
    known = new["domain"].astype(str).map(means).astype(np.float64)
    return np.asarray(known.fillna(values.mean()), dtype=np.float64)


def kriging_out_of_fold(
    data: pd.DataFrame,
    target: str,
    folds: IntArray,
    models: Mapping[str, VariogramModel],
    search: SearchConfig,
) -> FloatArray:
    """Kriging ordinario puntual de cada compósito sin los de su grupo.

    Args:
        data: compósitos (`hole_id`, `domain`, `x_mid`, `y_mid`, `z_mid` y `target`).
        target: ley (ppb).
        folds: grupo de validación de cada fila.
        models: variograma por dominio.
        search: vecindario de búsqueda.

    Returns:
        Ley estimada (ppb); NaN sin variograma o sin vecinos suficientes.
    """
    out = np.full(len(data), np.nan)
    domain = data["domain"].astype(str).to_numpy()
    holes = pd.factorize(data["hole_id"])[0].astype(np.int64)
    points = data[list(POSITION)].to_numpy(dtype=np.float64)
    values = data[target].to_numpy(dtype=np.float64)
    for name, model in models.items():
        rows = np.flatnonzero(domain == name)
        if len(rows):
            out[rows] = cross_validate(
                points[rows], values[rows], holes[rows], folds[rows], model, search
            )["estimate"]
    return out


def _metrics(
    scheme: str,
    estimates: Mapping[str, FloatArray],
    data: pd.DataFrame,
    target: str,
    cutoff: float,
    far: NDArray[np.bool_] | None,
) -> list[tuple[object, ...]]:
    """Métricas sobre los compósitos que todos estiman, sobre todos y sobre los lejanos."""
    usable = {name: e for name, e in estimates.items() if np.isfinite(e).sum() > 1}
    common = np.all([np.isfinite(e) for e in usable.values()], axis=0)
    true = data[target].to_numpy(dtype=np.float64)
    domain = data["domain"].astype(str).to_numpy()
    rows: list[tuple[object, ...]] = []
    for place in (ALL_DOMAINS, *np.unique(domain[common])):
        here = common if place == ALL_DOMAINS else common & (domain == place)
        for name, estimate in usable.items():
            values = regression_metrics(true[here], estimate[here], cutoff)
            rows.append((scheme, name, str(place), *(values[m] for m in REGRESSION_METRICS)))
    for name, estimate in usable.items():
        if np.isfinite(estimate).all():
            for place, here in ((EVERYWHERE, np.ones(len(true), dtype=np.bool_)), (FAR, far)):
                if here is not None:
                    values = regression_metrics(true[here], estimate[here], cutoff)
                    rows.append((scheme, name, place, *(values[m] for m in REGRESSION_METRICS)))
    return rows


def _intervals(
    data: pd.DataFrame,
    raw: tuple[FloatArray, FloatArray],
    fixed: tuple[FloatArray, FloatArray],
    log_true: FloatArray,
    uncapped: FloatArray,
    estimates: Sequence[FloatArray],
    grade: GradeModelConfig,
) -> pd.DataFrame:
    """Cobertura, sesgo y ampliación final por dominio, con predicciones fuera de grupo.

    La ampliación final usa los errores de todos los grupos: es la que corresponde a una muestra
    nueva. Un dominio con menos de `min_calibration` compósitos toma la del total.
    """
    true = 10**log_true
    miss = np.maximum(raw[0] - log_true, log_true - raw[1])
    general = float(np.quantile(miss, grade.coverage))
    domain = data["domain"].astype(str).to_numpy()
    rows = []
    for place in (ALL_DOMAINS, *np.unique(domain)):
        here = np.ones(len(data), dtype=np.bool_) if place == ALL_DOMAINS else domain == place
        covered = [
            float(((log_true >= low) & (log_true <= high))[here].mean())
            for low, high in (raw, fixed)
        ]
        ratio = float(np.median(10 ** (fixed[1] - fixed[0])[here]))
        mean = float(np.mean([e[here].mean() for e in estimates]))
        bias, bias_uncapped = (mean / float(v[here].mean()) - 1 for v in (true, uncapped))
        own = here.sum() >= grade.min_calibration
        widening = float(np.quantile(miss[here], grade.coverage)) if own else general
        rows.append((str(place), int(here.sum()), *covered, ratio, bias, bias_uncapped, widening))
    return pd.DataFrame(rows, columns=list(INTERVAL_COLUMNS))


def run_grade_case(
    composites: pd.DataFrame,
    intervals: pd.DataFrame,
    repeats: Sequence[Mapping[str, IntArray]],
    models: Mapping[str, VariogramModel],
    config: MlConfig,
    search: SearchConfig,
    cutoff: float,
    seed: int,
) -> GradeCase:
    """Valida los modelos de ley en todos los esquemas y arma rangos e importancia.

    Args:
        composites: compósitos estimables con ley de Au > 0.
        intervals: gold `intervals_merged` (roca logueada).
        repeats: salidas de `cv_folds` para `composites`, una por reparto.
        models: variograma por dominio.
        config: `configs/ml.yaml`.
        search: vecindario del kriging.
        cutoff: ley de corte (ppb).
        seed: semilla.

    Returns:
        Métricas, predicciones, cobertura e importancia.
    """
    target, workers = config.grade.target, config.model.workers
    y = composites[target].to_numpy(dtype=np.float64)
    x = grade_features(composites, intervals, config.grade.elements, config.log_floor)
    located = x.join(composites[list(POSITION)].astype(np.float64))
    boosted = mean_predictor(config.model, derive_seed(seed, "grade"))
    candidates: dict[str, tuple[Predict, pd.DataFrame]] = {
        "domain_mean": (domain_mean_predictor, x),
        "geochem": (boosted, x),
        "geochem_position": (boosted, located),
    }
    rows: list[tuple[object, ...]] = []
    official: list[FloatArray] = []
    points = composites[list(POSITION)].to_numpy(dtype=np.float64)
    distances = [distance_to_training(points, folds[OFFICIAL_SCHEME]) for folds in repeats]
    for repeat, folds in enumerate(repeats):
        for scheme, fold in folds.items():
            estimates = {"kriging": kriging_out_of_fold(composites, target, fold, models, search)}
            for name, (predict, table) in candidates.items():
                estimates[name] = out_of_fold(predict, table, y, fold, workers)
            far = distances[repeat] > config.cv.block_m if scheme == OFFICIAL_SCHEME else None
            found = _metrics(scheme, estimates, composites, target, cutoff, far)
            rows += [(repeat, *row) for row in found]
            if scheme == OFFICIAL_SCHEME:
                official.append(estimates["geochem"])

    uncapped = composites[target.removesuffix("_cap")].to_numpy(dtype=np.float64)
    log_y, fold = np.log10(y), repeats[0][OFFICIAL_SCHEME]
    low, middle, high = (
        out_of_fold(
            quantile_predictor(level, config.model, derive_seed(seed, "q", k)),
            x,
            log_y,
            fold,
            workers,
        )
        for k, level in enumerate(QUANTILES)
    )
    strata = composites["domain"].to_numpy(dtype=np.str_)
    extra = conformal_widening(
        log_y, low, high, fold, strata, config.grade.coverage, config.grade.min_calibration
    )
    # Los tres cuantiles se ajustan por separado y pueden cruzarse: se ordenan por fila.
    p10, p50, p90 = np.sort(np.column_stack([low - extra, middle, high + extra]), axis=1).T
    predictions = composites[["hole_id", "depth_from", "depth_to", "domain"]].assign(
        true=y, estimate=official[0], p10=10**p10, p50=10**p50, p90=10**p90, distance_m=distances[0]
    )

    chosen = np.sort(make_rng(seed, "shap").permutation(len(x))[: config.grade.shap_samples])
    model = fit_mean(x, y, config.model, derive_seed(seed, "grade"))
    shap = contributions(model, x.iloc[chosen])
    numbers = 10 ** x.iloc[chosen][list(config.grade.elements)]
    parts = [
        pd.DataFrame(
            {
                "sample": np.arange(len(chosen)),
                "feature": name,
                "value": numbers[name].to_numpy() if name in numbers else np.nan,
                "contribution": shap[name].to_numpy(),
            }
        )
        for name in shap.columns
    ]
    return GradeCase(
        metrics=pd.DataFrame(rows, columns=list(METRIC_COLUMNS)),
        predictions=predictions[list(PREDICTION_COLUMNS)].reset_index(drop=True),
        intervals=_intervals(
            composites, (low, high), (p10, p90), log_y, uncapped, official, config.grade
        ),
        shap=pd.concat(parts, ignore_index=True)[list(SHAP_COLUMNS)],
    )
