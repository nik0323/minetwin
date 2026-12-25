"""Casos de machine learning: tablas gold y reporte (tarea 7.1, ADR-032).

Entradas: compósitos del largo principal (3.3), `intervals_merged` (2.2) y `variogram_models` (4.1).

Salidas: gold `ml_grade_metrics`, `ml_grade_predictions`, `ml_grade_intervals`, `ml_grade_shap`,
`ml_grade_buffer` y `ml_grade_bias` (7.4, ADR-040), `ml_domain_metrics`, `ml_domain_confusion`,
`ml_domain_review`, `ml_anomaly_detection`,
`ml_anomalies` y `reports/ml.md`.
"""

import argparse
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

from minetwin.config import (
    MlConfig,
    SearchConfig,
    find_project_root,
    load_composites_config,
    load_contrast_config,
    load_kriging_config,
    load_ml_config,
    load_project_config,
)
from minetwin.economics.pit_io import markdown_table
from minetwin.geostats.kriging_io import domain_models
from minetwin.geostats.variography import VariogramModel
from minetwin.io.parquet import write_parquet_atomic
from minetwin.ml.anomalies import (
    ANOMALY_COLUMNS,
    DETECTION_COLUMNS,
    ERROR_KINDS,
    METHODS,
    detection_table,
    find_anomalies,
    unique_assays,
)
from minetwin.ml.domains import (
    CONFUSION_COLUMNS,
    REVIEW_COLUMNS,
    DomainCase,
    run_domain_case,
)
from minetwin.ml.domains import METRIC_COLUMNS as DOMAIN_METRIC_COLUMNS
from minetwin.ml.grade import (
    ALL_DOMAINS,
    EVERYWHERE,
    INTERVAL_COLUMNS,
    METRIC_COLUMNS,
    MODELS,
    PREDICTION_COLUMNS,
    SHAP_COLUMNS,
    GradeCase,
    run_grade_case,
)
from minetwin.ml.grade_checks import (
    BIAS_COLUMNS,
    BUFFER_COLUMNS,
    REST,
    RICH,
    THINNED,
    bias_table,
    buffer_table,
)
from minetwin.ml.spatial_cv import OFFICIAL_SCHEME, SCHEME_LABELS, SCHEMES, cv_folds, spatial_groups
from minetwin.utils.seeds import derive_seed

GRADE_METRICS_TABLE: Final = "ml_grade_metrics"
PREDICTIONS_TABLE: Final = "ml_grade_predictions"
INTERVALS_TABLE: Final = "ml_grade_intervals"
BUFFER_TABLE: Final = "ml_grade_buffer"
BIAS_TABLE: Final = "ml_grade_bias"
SHAP_TABLE: Final = "ml_grade_shap"
DOMAIN_METRICS_TABLE: Final = "ml_domain_metrics"
CONFUSION_TABLE: Final = "ml_domain_confusion"
REVIEW_TABLE: Final = "ml_domain_review"
DETECTION_TABLE: Final = "ml_anomaly_detection"
ANOMALIES_TABLE: Final = "ml_anomalies"
TABLES: Final = (
    GRADE_METRICS_TABLE,
    PREDICTIONS_TABLE,
    INTERVALS_TABLE,
    SHAP_TABLE,
    BUFFER_TABLE,
    BIAS_TABLE,
    DOMAIN_METRICS_TABLE,
    CONFUSION_TABLE,
    REVIEW_TABLE,
    DETECTION_TABLE,
    ANOMALIES_TABLE,
)
REPORT_NAME: Final = "ml.md"
DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"
UNCLASSIFIED: Final = "NR"
"""Dominio "no reconocido": no es una clase que se pueda aprender."""
FEATURE_LABELS: Final = {
    "ag_ppm_cap": "Ag",
    "as_ppm_cap": "As",
    "cu_ppm_cap": "Cu",
    "zn_ppm_cap": "Zn",
    "rock_type": "Roca",
    "domain": "Dominio",
}


@dataclass(frozen=True)
class MlResult:
    """Tablas de los tres casos; las de los casos 1 y 2 quedan vacías sin grupos suficientes."""

    grade_metrics: pd.DataFrame
    grade_predictions: pd.DataFrame
    grade_intervals: pd.DataFrame
    grade_shap: pd.DataFrame
    grade_buffer: pd.DataFrame
    grade_bias: pd.DataFrame
    domain_metrics: pd.DataFrame
    domain_confusion: pd.DataFrame
    domain_review: pd.DataFrame
    anomaly_detection: pd.DataFrame
    anomalies: pd.DataFrame


def result_frames(result: MlResult) -> tuple[pd.DataFrame, ...]:
    """Tablas del resultado, en el orden de `TABLES`."""
    return (
        result.grade_metrics,
        result.grade_predictions,
        result.grade_intervals,
        result.grade_shap,
        result.grade_buffer,
        result.grade_bias,
        result.domain_metrics,
        result.domain_confusion,
        result.domain_review,
        result.anomaly_detection,
        result.anomalies,
    )


@dataclass(frozen=True)
class MlInputs:
    """Entradas de los tres casos.

    Attributes:
        composites: compósitos del largo principal.
        intervals: gold `intervals_merged`.
        models: variograma del Au por dominio.
        config: `configs/ml.yaml`.
        cutoff: ley de corte (ppb).
        seed: semilla global.
    """

    composites: pd.DataFrame
    intervals: pd.DataFrame
    models: Mapping[str, VariogramModel]
    config: MlConfig
    cutoff: float
    seed: int


def usable_composites(composites: pd.DataFrame, target: str) -> pd.DataFrame:
    """Compósitos con que se entrenan los modelos: estimables, con Au > 0 y dominio conocido."""
    usable = composites["estimable"] & (composites[target] > 0)
    usable &= composites["domain"] != UNCLASSIFIED
    return composites[usable].reset_index(drop=True)


def _empty(*columns: Sequence[str]) -> list[pd.DataFrame]:
    return [pd.DataFrame(columns=list(names)) for names in columns]


def build_ml(
    composites: pd.DataFrame,
    intervals: pd.DataFrame,
    models: Mapping[str, VariogramModel],
    config: MlConfig,
    search: SearchConfig,
    cutoff: float,
    seed: int,
) -> MlResult:
    """Corre los tres casos (determinista).

    Args:
        composites: compósitos del largo principal.
        intervals: gold `intervals_merged`.
        models: variograma del Au por dominio.
        config: `configs/ml.yaml`.
        search: vecindario del kriging.
        cutoff: ley de corte (ppb).
        seed: semilla global.

    Returns:
        Tablas de los tres casos.
    """
    data = usable_composites(composites, config.grade.target)
    grade_tables = (METRIC_COLUMNS, PREDICTION_COLUMNS, INTERVAL_COLUMNS, SHAP_COLUMNS)
    metrics, predictions, ranges, shap = _empty(*grade_tables)
    grade = GradeCase(metrics, predictions, ranges, shap, np.empty((0, 0)), np.empty(0))
    buffer, bias = _empty(BUFFER_COLUMNS, BIAS_COLUMNS)
    domains = DomainCase(*_empty(DOMAIN_METRIC_COLUMNS, CONFUSION_COLUMNS, REVIEW_COLUMNS))
    groups = spatial_groups(data, config.cv) if len(data) else {}
    if groups and len(np.unique(groups[OFFICIAL_SCHEME])) > 1:
        repeats = [
            cv_folds(groups, config.cv, derive_seed(seed, "ml", "cv", k))
            for k in range(config.cv.repeats)
        ]
        grade = run_grade_case(
            data, intervals, repeats, models, config, search, cutoff, derive_seed(seed, "ml")
        )
        buffer = buffer_table(
            data, intervals, repeats, grade, config, cutoff, derive_seed(seed, "ml")
        )
        bias = bias_table(data, repeats, grade, config, derive_seed(seed, "ml", "bias"))
        domains = run_domain_case(data, repeats[0], config, derive_seed(seed, "ml"))
    assays = unique_assays(intervals)
    detection, anomalies = _empty(DETECTION_COLUMNS, [*ANOMALY_COLUMNS, *config.anomaly.elements])
    if len(assays) > 2 * config.anomaly.neighbors:
        detection = detection_table(
            assays, config.anomaly, config.log_floor, derive_seed(seed, "ml", "detection")
        )
        anomalies = find_anomalies(
            assays, config.anomaly, config.log_floor, derive_seed(seed, "ml", "anomalies")
        )
    return MlResult(
        grade_metrics=grade.metrics,
        grade_predictions=grade.predictions,
        grade_intervals=grade.intervals,
        grade_shap=grade.shap,
        grade_buffer=buffer,
        grade_bias=bias,
        domain_metrics=domains.metrics,
        domain_confusion=domains.confusion,
        domain_review=domains.review,
        anomaly_detection=detection,
        anomalies=anomalies,
    )


def total_metric(
    metrics: pd.DataFrame, metric: str, how: str = "mean", place: str = ALL_DOMAINS
) -> pd.DataFrame:
    """Una métrica del caso 1 para todo el depósito, por modelo (filas) y esquema (columnas).

    Args:
        metrics: tabla `ml_grade_metrics`.
        metric: columna.
        how: resumen entre repartos de los grupos (`mean`, `min` o `max`).
        place: `ALL_DOMAINS`, `EVERYWHERE` o un dominio.

    Returns:
        Tabla en el orden de `MODELS` y `SCHEMES`; NaN si un modelo no estima en un esquema.
    """
    total = metrics[metrics["domain"] == place]
    wide = total.groupby(["model", "scheme"])[metric].agg(how).unstack("scheme")
    return wide.reindex(
        index=[m for m in MODELS if m in wide.index], columns=[s for s in SCHEMES if s in wide]
    )


def shap_importance(shap: pd.DataFrame) -> pd.Series:
    """Importancia de cada variable: factor medio por el que mueve la ley, de mayor a menor.

    Args:
        shap: tabla `ml_grade_shap`.

    Returns:
        `exp(|aporte| medio)` por variable: 1 = no mueve la predicción.
    """
    size = shap["contribution"].abs().groupby(shap["feature"]).mean()
    factor = pd.Series(np.exp(size.to_numpy()), index=size.index)
    return factor.sort_values(ascending=False)


def _n(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", " ") if np.isfinite(value) else "—"


def _percent(value: float) -> str:
    if not np.isfinite(value):
        return "—"
    rounded = round(100 * value)
    return f"{rounded:+d} %" if rounded else "0 %"


def position_gain(metrics: pd.DataFrame) -> tuple[float, float]:
    """Cuánto cambia el R² al agregar la posición, sobre todos los compósitos.

    Args:
        metrics: tabla `ml_grade_metrics`.

    Returns:
        Cambio con validación al azar y con bloques (media de los repartos).
    """
    r2 = total_metric(metrics, "r2", place=EVERYWHERE).T
    gain = (r2["geochem_position"] - r2["geochem"]).to_dict()
    return float(gain["random"]), float(gain[OFFICIAL_SCHEME])


def _position_note(metrics: pd.DataFrame, config: MlConfig) -> str:
    """Efecto de la posición en todos los compósitos, también en los que el kriging no alcanza."""
    near, far = position_gain(metrics)
    start = "Agregar la posición"
    if (metrics["model"] == "kriging").any():
        start = (
            "La tabla deja fuera los compósitos que el kriging no alcanza, los más lejanos. Con "
            "todos, agregar la posición"
        )
    text = f"{start} cambia el R² en {near:+.2f} al azar y en {far:+.2f} con bloques"
    if near >= config.grade.noticeable_gain > far:
        return f"{text}: la mejora que se ve al azar desaparece fuera del bloque."
    return f"{text}."


def _buffer_means(
    buffer: pd.DataFrame, place: str = EVERYWHERE
) -> dict[tuple[str, float], dict[str, float]]:
    """Media de los repartos en un lugar, por `(modelo, franja en m)`."""
    whole = buffer[buffer["domain"] == place]
    names = ["r2", "bias", "auc", "distance_m", "coverage"]
    mean = whole.groupby(["model", "buffer_m"])[names].mean().reset_index()
    return {
        (str(r["model"]), float(r["buffer_m"])): {name: float(r[name]) for name in names}
        for r in mean.to_dict("records")
    }


def buffer_note(buffer: pd.DataFrame, rich_blocks: int) -> str:
    """Qué pasa con el modelo de ley al alejar los datos de entrenamiento.

    Args:
        buffer: tabla `ml_grade_buffer`.
        rich_blocks: bloques con más metal que la tabla mide aparte.

    Returns:
        Texto para el reporte y la web.
    """
    mean = _buffer_means(buffer)
    wide = max(b for _, b in mean)
    near, far = mean[("geochem", 0.0)], mean[("geochem", wide)]
    text = (
        "Los bloques son vecinos: la mitad de los compósitos tiene un dato de entrenamiento a "
        f"menos de {near['distance_m']:.0f} m."
    )
    if not wide:
        return text
    text += (
        f" Con una franja de {wide:g} m sin datos alrededor de la prueba, el R² pasa de "
        f"{_n(near['r2'], 2)} a {_n(far['r2'], 2)} y el sesgo de {_percent(near['bias'])} a "
        f"{_percent(far['bias'])}. Al quitar la misma cantidad de datos por bloques al azar, el R² "
        f"es {_n(mean[(THINNED, wide)]['r2'], 2)}."
    )
    rest = _buffer_means(buffer, REST)
    before, after = rest[("geochem", 0.0)], rest[("geochem", wide)]
    if np.isfinite(before["r2"]):
        rich = _buffer_means(buffer, RICH)[("geochem", 0.0)]
        text += (
            f"\n\nSin los {rich_blocks} bloques con más metal, el R² pasa de "
            f"{_n(before['r2'], 2)} a {_n(after['r2'], 2)}. Aun sin franja, el sesgo es "
            f"{_percent(rich['bias'])} en esos bloques y {_percent(before['bias'])} en el resto."
        )
    apart = buffer[(buffer["model"] == "geochem") & (buffer["buffer_m"] == wide)]
    apart = apart[~apart["domain"].isin([EVERYWHERE, RICH, REST])]
    covered = apart.groupby("domain")["coverage"].mean()
    return (
        f"{text}\n\nEl orden de las leyes (AUC) pasa de {_n(near['auc'], 2)} a "
        f"{_n(far['auc'], 2)}, y el rango P10–P90 contiene el {100 * near['coverage']:.0f} % de "
        f"los ensayos sin franja y el {100 * far['coverage']:.0f} % con ella (el peor dominio es "
        f"{covered.idxmin()}, con {100 * float(covered.min()):.0f} %)."
    )


def scarce_domain_note(confusion: pd.DataFrame) -> str:
    """El dominio con menos compósitos y cuánto pesa en el promedio por dominio.

    Args:
        confusion: tabla `ml_domain_confusion`.

    Returns:
        Texto para el reporte y la web; vacío si hay un solo dominio.
    """
    counts = confusion.groupby("logged")["n"].sum()
    right = confusion[confusion["logged"] == confusion["predicted"]].set_index("logged")["share"]
    if len(counts) < 2:
        return ""
    scarce = str(counts.idxmin())
    return (
        f"{scarce} es el dominio con menos datos ({_n(float(counts[scarce]))} compósitos) y el "
        f"modelo acierta el {100 * float(right[scarce]):.0f} %. Sin él, el promedio por dominio es "
        f"{100 * float(right.drop(scarce).mean()):.0f} %."
    )


def _interval(low: float, high: float) -> str:
    return f"{_percent(low)} a {_percent(high)}" if np.isfinite(low) else "—"


def bias_note(bias: pd.DataFrame) -> str:
    """Sesgo del modelo de ley, si se distingue de 0 y qué haría corregirlo por dominio.

    Args:
        bias: tabla `ml_grade_bias`.

    Returns:
        Texto para el reporte y la web.
    """
    row = bias[bias["domain"] == ALL_DOMAINS].to_dict("records")[0]
    total = {str(k): float(v) for k, v in row.items() if k != "domain"}
    low, high = total["bias_low"], total["bias_high"]
    text = f"El sesgo del ML con geoquímica es {_percent(total['bias'])}."
    if np.isfinite(low):
        span = f"El intervalo ({_interval(low, high)})"
        if low <= 0 <= high:
            text += (
                f" {span} incluye el 0, pero es ancho: con {total['blocks']:.0f} bloques no se "
                "puede medir mejor."
            )
        else:
            text += f" {span} no incluye el 0."
    text += (
        "\n\nContra el Au sin tope, el que corresponde al completar ensayos, es "
        f"{_percent(total['bias_uncapped'])}"
    )
    if np.isfinite(total["uncapped_low"]):
        text += f" ({_interval(total['uncapped_low'], total['uncapped_high'])})"
    text += ": el modelo aprende leyes con tope, que tienen menos metal."
    change = 100 * (total["mse_ratio"] - 1)
    if not np.isfinite(total["ratio_low"]) or total["ratio_low"] <= 1 <= total["ratio_high"]:
        effect = "no cambia el error de forma clara"
    elif change > 0:
        effect = f"sube el error cuadrático {change:.0f} %"
    else:
        effect = f"baja el error cuadrático {-change:.0f} %"
    return (
        f"{text}\n\nMultiplicar además cada dominio por su propio factor lo dejaría en "
        f"{_percent(total['corrected_bias'])} y {effect}; no se aplica."
    )


def _buffer_rows(buffer: pd.DataFrame) -> list[list[str]]:
    """Métricas por franja, con el control que quita datos al azar."""
    mean = _buffer_means(buffer)
    return [
        [
            f"{b:g} m",
            f"{row['distance_m']:.0f} m",
            _n(row["r2"], 2),
            _n(mean[(THINNED, b)]["r2"], 2) if b else "—",
            _percent(row["bias"]),
            _n(row["auc"], 2),
            f"{100 * row['coverage']:.0f} %",
        ]
        for (model, b), row in mean.items()
        if model == "geochem"
    ]


def _bias_rows(bias: pd.DataFrame) -> list[list[str]]:
    """Sesgo de cada dominio con sus intervalos y lo que haría corregirlo."""
    rows = []
    for record in bias.to_dict("records"):
        r = {str(k): float(v) for k, v in record.items() if k != "domain"}
        rows.append(
            [
                str(record["domain"]),
                f"{r['blocks']:.0f}",
                _percent(r["bias"]),
                _interval(r["bias_low"], r["bias_high"]),
                _percent(r["bias_uncapped"]),
                _interval(r["uncapped_low"], r["uncapped_high"]),
                _percent(r["corrected_bias"]),
                f"× {_n(r['mse_ratio'], 2)}",
            ]
        )
    return rows


def _unmeasured(buffer: pd.DataFrame, config: MlConfig) -> list[str]:
    """Aviso de las franjas que dejan algún grupo sin datos de entrenamiento."""
    missing = [b for b in config.grade.buffers_m if b not in set(buffer["buffer_m"])]
    if not missing:
        return []
    names = ", ".join(f"{_n(b)} m" for b in missing)
    return [f"Sin medir: {names}. Esa franja deja algún grupo sin datos de entrenamiento."]


def _domain_grade_rows(metrics: pd.DataFrame) -> list[list[str]]:
    """R² y sesgo del ML con geoquímica por dominio, con bloques, junto al R² del kriging."""
    official = metrics[metrics["scheme"] == OFFICIAL_SCHEME]
    mean = official.groupby(["domain", "model"])[["n", "r2", "bias"]].mean()
    places = [d for d in official["domain"].unique() if d not in (ALL_DOMAINS, EVERYWHERE)]
    r2 = mean["r2"].to_dict()
    return [
        [
            str(d),
            _n(float(mean["n"].to_dict()[(d, "geochem")])),
            _n(float(r2[(d, "geochem")]), 2),
            _percent(float(mean["bias"].to_dict()[(d, "geochem")])),
            _n(float(r2.get((d, "kriging"), np.nan)), 2),
        ]
        for d in places
    ]


def _missing_variograms(metrics: pd.DataFrame, intervals: pd.DataFrame) -> list[str]:
    """Aviso de los dominios que la comparación deja fuera por no tener variograma."""
    kriged = metrics[metrics["model"] == "kriging"]
    missing = sorted(set(intervals["domain"]) - {ALL_DOMAINS} - set(kriged["domain"]))
    if kriged.empty or not missing:
        return []
    return [f"Sin variograma o sin vecinos, fuera de la comparación: {', '.join(missing)}."]


def _grade_sections(result: MlResult, config: MlConfig, cutoff: float) -> list[str]:
    metrics = result.grade_metrics
    r2, least, most = (total_metric(metrics, "r2", how) for how in ("mean", "min", "max"))
    counts = total_metric(metrics, "n").iloc[0]
    labels = [SCHEME_LABELS[str(s)] for s in r2.columns]
    r2_rows = [
        [
            MODELS[str(m)],
            *(
                f"{_n(mean, 2)} ({_n(low, 2)} a {_n(high, 2)})"
                for mean, low, high in zip(r2.loc[m], least.loc[m], most.loc[m], strict=True)
            ),
        ]
        for m in r2.index
    ]
    r2_rows.append(["Compósitos comparados", *(_n(float(v)) for v in counts)])
    bias, rmse, ranks, auc = (
        total_metric(metrics, m)[OFFICIAL_SCHEME].astype(np.float64)
        for m in ("bias", "rmse", "spearman", "auc")
    )
    detail = [
        [MODELS[str(m)], _percent(bias[m]), _n(rmse[m]), _n(ranks[m], 2), _n(auc[m], 2)]
        for m in bias.index
    ]
    ranges = [
        [
            str(r["domain"]),
            f"{100 * float(r['raw_coverage']):.0f} %",
            f"{100 * float(r['coverage']):.0f} %",
            _n(float(r["median_ratio"])),
        ]
        for r in result.grade_intervals.to_dict("records")
    ]
    importance = [
        [FEATURE_LABELS.get(str(name), str(name)), f"× {value:.2f}"]
        for name, value in shap_importance(result.grade_shap).items()
    ]
    return [
        "## 1. Ley de Au desde la geoquímica",
        "Varianza explicada (R²; 1 es perfecto, 0 no mejora a la media) según qué se deja fuera al "
        "validar. Todos los modelos usan los mismos grupos y se comparan en los mismos compósitos. "
        f"Media de {config.cv.repeats} repartos de los grupos y, entre paréntesis, el rango.",
        markdown_table(["Modelo", *labels], r2_rows),
        'La columna "Al azar" está inflada: la muestra vecina, casi idéntica, queda en el '
        "entrenamiento. Solo sirve para ver el tamaño del engaño. La cifra que se informa es la de "
        f"bloques de {config.cv.block_m:g} m.",
        *_missing_variograms(metrics, result.grade_intervals),
        _position_note(metrics, config),
        f"Detalle con bloques (error en ppb; AUC para la ley de corte de {cutoff / 1000:g} g/t):",
        markdown_table(["Modelo", "Sesgo", "RMSE (ppb)", "Rangos (ρ)", "AUC"], detail),
        "Por dominio, con bloques. Un R² negativo es peor que usar la media del dominio:",
        markdown_table(
            ["Dominio", "Compósitos", "R² ML", "Sesgo ML", "R² kriging"],
            _domain_grade_rows(metrics),
        ),
        "El ML y el kriging no hacen lo mismo. El ML necesita el ensayo de Ag, As, Cu y Zn de la "
        "misma muestra: sirve para completar Au faltante o revisar ensayos. El kriging estima "
        "donde no hay muestra, y por eso sigue siendo el que llena el modelo de bloques.",
        "### Con los datos más lejos",
        buffer_note(result.grade_buffer, config.grade.rich_blocks),
        "Sobre todos los compósitos. La franja saca del entrenamiento los sondajes que tienen "
        "alguna muestra a menos de esa distancia de la prueba. El control quita la misma cantidad "
        "de datos, por bloques enteros al azar: la diferencia entre ambos es, a lo más, lo que "
        "aporta la cercanía, porque la franja también puede quitar tipos de roca o leyes que no "
        "hay en otra parte. El kriging no se mide: con una franja igual a su radio de búsqueda no "
        "le quedan vecinos.",
        markdown_table(
            ["Franja", "Dato más cercano", "R²", "R² control", "Sesgo", "AUC", "Dentro de P10–P90"],
            _buffer_rows(result.grade_buffer),
        ),
        *_unmeasured(result.grade_buffer, config),
        "### Sesgo por dominio",
        bias_note(result.grade_bias),
        "Bloques vecinos, sobre todos los compósitos; las tablas de arriba usan solo los que el "
        "kriging alcanza, y por eso su sesgo es otro. La predicción ya lleva un factor único que "
        "iguala la media en el entrenamiento. El intervalo (P5–P95) sortea bloques y deja fijo el "
        f"modelo; no se informa con menos de {config.grade.min_bias_blocks} bloques. Las dos "
        "últimas columnas son lo que pasaría al multiplicar cada dominio por un factor medido en "
        "los otros grupos.",
        markdown_table(
            [
                "Dominio",
                "Bloques",
                "Sesgo",
                "Intervalo",
                "Sin tope",
                "Intervalo sin tope",
                "Con factor propio",
                "Error cuadrático",
            ],
            _bias_rows(result.grade_bias),
        ),
        "### Rango P10–P90",
        f"Debe contener el {100 * config.grade.coverage:.0f} % de los valores. La última columna "
        "es cuántas veces es P90 el valor de P10.",
        markdown_table(["Dominio", "Sin corregir", "Corregido", "P90 / P10"], ranges),
        "### Qué variables pesan",
        "Factor medio por el que cada variable sube o baja la ley predicha (SHAP).",
        markdown_table(["Variable", "Factor"], importance),
    ]


_HOLES_APART: Final = "La tabla por sondaje está solo en el `reports/ml.md` local."


def _domain_sections(result: MlResult, config: MlConfig, with_holes: bool) -> list[str]:
    metrics = [
        [
            SCHEME_LABELS[str(r["scheme"])],
            _n(float(r["accuracy"]), 2),
            _n(float(r["balanced_accuracy"]), 2),
            _n(float(r["macro_f1"]), 2),
        ]
        for r in result.domain_metrics.to_dict("records")
    ]
    wide = result.domain_confusion.pivot(index="logged", columns="predicted", values="share")
    confusion = [[str(a), *(f"{100 * v:.0f} %" for v in row)] for a, row in wide.iterrows()]
    review = result.domain_review
    c = config.domain
    lines = [
        "## 2. Dominio desde la geoquímica",
        markdown_table(["Se deja fuera", "Aciertos", "Aciertos por clase", "F1"], metrics),
        "Qué predice el modelo (columnas) para cada dominio logueado (filas), con bloques:",
        markdown_table(["Logueado", *map(str, wide.columns)], confusion),
        *filter(None, [scarce_domain_note(result.domain_confusion)]),
        "### Tramos para revisar",
        f"Tramos de {c.min_run_m:g} m o más donde la geoquímica da menos de "
        f"{100 * c.max_logged_probability:.0f} % al dominio logueado y más de "
        f"{100 * c.min_other_probability:.0f} % a otro. No prueban un error: indican dónde mirar "
        "primero. Los sondajes sin Ag, As, Cu ni Zn no se revisan.",
    ]
    if review.empty:
        return [*lines, "No hay tramos que cumplan esas condiciones."]
    rows = [
        [
            str(r["hole_id"]),
            f"{float(r['depth_from']):.1f}–{float(r['depth_to']):.1f}",
            str(r["logged"]),
            str(r["predicted"]),
            _n(float(str(r["probability"])), 2),
        ]
        for r in review.head(20).to_dict("records")
    ]
    return [
        *lines,
        f"Son {len(review)} tramos y {_n(float(review['length_m'].sum()))} m. Los más largos:",
        markdown_table(["Sondaje", "Tramo (m)", "Logueado", "Geoquímica", "Prob."], rows)
        if with_holes
        else _HOLES_APART,
    ]


def _anomaly_sections(result: MlResult, config: MlConfig, with_holes: bool) -> list[str]:
    c = config.anomaly
    recall = result.anomaly_detection.pivot(index="error", columns="method", values="recall")
    rows = [
        [label, *(f"{100 * float(recall[m][kind]):.0f} %" for m in METHODS)]
        for kind, label in ERROR_KINDS.items()
    ]
    top = [
        [
            str(r["hole_id"]),
            f"{float(r['depth_from']):.1f}",
            str(r["domain"]),
            str(r["element"]).split("_")[0].capitalize(),
            f"× {_n(float(r['times_neighbors']), 2)}",
        ]
        for r in result.anomalies.head(15).to_dict("records")
    ]
    return [
        "## 3. Ensayos anómalos",
        f"Cada muestra se compara con las {2 * c.neighbors} más cercanas de su sondaje. Para saber "
        f"si sirve, se altera el {100 * c.injected_share:g} % de las muestras y se mira cuántas "
        f"caen en el {100 * c.review_share:g} % que se alcanza a revisar (media de "
        f"{c.repeats} sorteos). Al azar caería el {100 * c.review_share:g} %.",
        markdown_table(["Error inyectado", *METHODS.values()], rows),
        f"Las {len(result.anomalies)} muestras más raras están en `ml_anomalies`. Las primeras, "
        "con el elemento que más se aparta y cuántas veces es el valor de sus vecinas:",
        markdown_table(["Sondaje", "Desde (m)", "Dominio", "Elemento", "Frente a vecinas"], top)
        if with_holes
        else _HOLES_APART,
        "Un valor 0 cuenta como "
        f"{config.log_floor:g}: de ahí vienen las razones de miles, sobre todo en Ag.",
        "La lista junta los primeros de ambos métodos: cada uno ve errores que el otro no.",
        "Una muestra rara no es un error: también puede ser una veta angosta de alta ley.",
    ]


def build_ml_report(
    result: MlResult, config: MlConfig, cutoff: float, with_holes: bool = True
) -> str:
    """Texto de `reports/ml.md` (puro y determinista, sin fecha de ejecución).

    Args:
        result: tablas de los tres casos.
        config: `configs/ml.yaml`.
        cutoff: ley de corte (ppb).
        with_holes: si incluye las tablas que nombran sondajes; sin ellas se puede compartir.

    Returns:
        Markdown del reporte.
    """
    head = ["# Casos de machine learning", f"> {DISCLAIMER}."]
    few = "No hay suficientes grupos espaciales para validar los modelos de ley y de dominio."
    supervised = (
        [few]
        if result.grade_metrics.empty
        else [
            *_grade_sections(result, config, cutoff),
            *_domain_sections(result, config, with_holes),
        ]
    )
    anomalies = (
        ["No hay suficientes ensayos para buscar anomalías."]
        if result.anomaly_detection.empty
        else _anomaly_sections(result, config, with_holes)
    )
    limits = [
        "## Límites",
        "- Los modelos no tienen búsqueda de hiperparámetros.\n"
        "- El tope de leyes y los variogramas se ajustaron con todos los datos, así que el error "
        "real es algo mayor, también para el kriging.\n"
        "- Un modelo entrenado en este depósito no sirve en otro sin validarlo de nuevo.",
    ]
    return "\n\n".join([*head, *supervised, *anomalies, *limits]) + "\n"


def report_path(root: Path) -> Path:
    """Ruta de `reports/ml.md`."""
    project = load_project_config(root / "configs" / "project.yaml")
    return project.paths.resolve("reports", root) / REPORT_NAME


def read_inputs(root: Path) -> MlInputs:
    """Lee la configuración y las tablas de entrada.

    Args:
        root: raíz del repositorio.

    Returns:
        Entradas de los tres casos.

    Raises:
        FileNotFoundError: si falta alguna tabla de entrada.
    """
    configs = root / "configs"
    project = load_project_config(configs / "project.yaml")
    composites = load_composites_config(configs / "composites.yaml")
    config = load_ml_config(configs / "ml.yaml")
    cutoff = 1000 * load_contrast_config(configs / "contrast.yaml").cutoff_gpt
    gold = project.paths.resolve("gold", root)
    name = composites.table_name(composites.default_length_m)
    sources = {
        "make composites": gold / f"{name}.parquet",
        "make viewer": gold / "intervals_merged.parquet",
        "make variography": gold / "variogram_models.parquet",
    }
    for command, path in sources.items():
        if not path.is_file():
            raise FileNotFoundError(f"falta {path}: corre antes `{command}`")
    return MlInputs(
        pd.read_parquet(sources["make composites"]),
        pd.read_parquet(sources["make viewer"]),
        domain_models(pd.read_parquet(sources["make variography"]), config.grade.target),
        config,
        cutoff,
        project.seed,
    )


def write_result(root: Path, inputs: MlInputs) -> MlResult:
    """Corre los tres casos y escribe tablas y reporte.

    Args:
        root: raíz del repositorio.
        inputs: salida de `read_inputs`.

    Returns:
        Tablas de los tres casos.
    """
    result = build_ml(
        inputs.composites,
        inputs.intervals,
        inputs.models,
        inputs.config,
        load_kriging_config(root / "configs" / "kriging.yaml").search,
        inputs.cutoff,
        inputs.seed,
    )
    gold = load_project_config(root / "configs" / "project.yaml").paths.resolve("gold", root)
    for table, frame in zip(TABLES, result_frames(result), strict=True):
        write_parquet_atomic(frame, gold / f"{table}.parquet")
    report = report_path(root)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(
        build_ml_report(result, inputs.config, inputs.cutoff), encoding="utf-8", newline="\n"
    )
    return result


def write_ml(root: Path) -> MlResult:
    """Lee las entradas, corre los tres casos y escribe tablas y reporte.

    Args:
        root: raíz del repositorio.

    Returns:
        Tablas de los tres casos.

    Raises:
        FileNotFoundError: si falta alguna tabla de entrada.
    """
    return write_result(root, read_inputs(root))


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make ml`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una entrada.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.ml.ml_io",
        description="Casos de machine learning → ml_* + reports/ml.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        result = write_ml(root)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(
        f"ml: {len(result.grade_predictions)} compósitos validados, "
        f"{len(result.domain_review)} tramos y {len(result.anomalies)} ensayos para revisar; "
        f"reporte en reports/{REPORT_NAME}"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
