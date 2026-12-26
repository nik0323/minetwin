"""Resultados de machine learning y de la planta, resumidos para sus páginas (tarea 9.6).

Reúne lo que ya calculó el pipeline: no entrena ni predice. Las leyes salen en g/t.
"""

from collections.abc import Mapping
from typing import Any, Final

import pandas as pd

from minetwin.config import MlConfig, PlantConfig
from minetwin.ml.anomalies import ERROR_KINDS
from minetwin.ml.grade import ALL_DOMAINS, EVERYWHERE, MODELS
from minetwin.ml.grade_checks import THINNED
from minetwin.ml.ml_io import (
    ANOMALIES_TABLE,
    BUFFER_TABLE,
    CONFUSION_TABLE,
    DETECTION_TABLE,
    DOMAIN_METRICS_TABLE,
    FEATURE_LABELS,
    GRADE_METRICS_TABLE,
    INTERVALS_TABLE,
    PREDICTIONS_TABLE,
    REVIEW_TABLE,
    SHAP_TABLE,
    shap_importance,
    total_metric,
)
from minetwin.plant.plant_io import (
    DRIFT_TABLE,
    HOURS_TABLE,
    METRICS_TABLE,
    MONTHLY_TABLE,
    OK,
    SENSOR_LABELS,
)
from minetwin.plant.soft_sensor import LEAKS, MAIN
from minetwin.plant.soft_sensor import MODELS as PLANT_MODELS
from minetwin.serving.web_store import TableKey

ML_TABLES: Final[tuple[TableKey, ...]] = tuple(
    ("ml", name)
    for name in (
        GRADE_METRICS_TABLE,
        PREDICTIONS_TABLE,
        INTERVALS_TABLE,
        BUFFER_TABLE,
        SHAP_TABLE,
        DOMAIN_METRICS_TABLE,
        CONFUSION_TABLE,
        REVIEW_TABLE,
        DETECTION_TABLE,
        ANOMALIES_TABLE,
    )
)
PLANT_TABLES: Final[tuple[TableKey, ...]] = tuple(
    ("plant", name) for name in (HOURS_TABLE, METRICS_TABLE, MONTHLY_TABLE, DRIFT_TABLE)
)
PPB_PER_GPT: Final = 1000.0
HOLES: Final = 12
"""Sondajes con más oro que se pueden recorrer en la página."""
RAREST: Final = 12
"""Ensayos raros que se listan."""


def _records(frame: pd.DataFrame, digits: int = 4) -> list[dict[str, Any]]:
    """Filas como diccionarios; los faltantes, nulos."""
    rounded = frame.round(digits).astype(object)
    return [
        {str(k): v for k, v in row.items()}
        for row in rounded.where(rounded.notna(), None).to_dict("records")
    ]


def build_ml_view(tables: Mapping[TableKey, pd.DataFrame], config: MlConfig) -> dict[str, Any]:
    """Resultados de los tres casos de machine learning.

    Args:
        tables: las de `ML_TABLES`.
        config: `configs/ml.yaml`.

    Returns:
        `r2` (por modelo y por lo que se deja fuera), `far` (R² con una franja sin datos, y con la
        misma cantidad de datos quitada al azar), `coverage` y `spread` del rango P10–P90,
        `importance` (factor por el que cada variable mueve la ley), `holes` (los más ricos, en
        g/t), `domain_accuracy`, `confusion`, `review`, `detection` y `rare`.
    """
    get = {name: tables[("ml", name)] for _, name in ML_TABLES}
    mean, low, high = (
        total_metric(get[GRADE_METRICS_TABLE], "r2", how) for how in ("mean", "min", "max")
    )
    r2 = [
        {
            "model": str(model),
            "scheme": str(scheme),
            "mean": float(mean.loc[model, scheme]),
            "low": float(low.loc[model, scheme]),
            "high": float(high.loc[model, scheme]),
        }
        for model in mean.index
        for scheme in mean.columns
        if pd.notna(mean.loc[model, scheme])
    ]
    buffer = get[BUFFER_TABLE]
    whole = buffer[buffer["domain"] == EVERYWHERE]
    by_model = whole.groupby(["buffer_m", "model"])["r2"].mean().unstack("model")
    # Sin franja no se quita nada: el control parte del mismo punto que el modelo.
    control = by_model[THINNED].fillna(by_model["geochem"])
    far = [
        {"buffer_m": float(str(m)), "r2": float(a), "control": float(b)}
        for m, a, b in zip(by_model.index, by_model["geochem"], control, strict=True)
    ]
    intervals = get[INTERVALS_TABLE]
    total = intervals[intervals["domain"] == ALL_DOMAINS].iloc[0]

    predictions = get[PREDICTIONS_TABLE]
    metal = predictions["true"] * (predictions["depth_to"] - predictions["depth_from"])
    richest = metal.groupby(predictions["hole_id"]).sum().nlargest(HOLES).index
    grades = ["true", "p10", "p50", "p90"]
    holes = []
    for hole in richest:
        rows = predictions[predictions["hole_id"] == hole].sort_values("depth_from")
        depth = rows[["depth_from", "depth_to"]].round(2)
        values = pd.concat([depth, (rows[grades] / PPB_PER_GPT).round(4)], axis=1)
        holes.append({"hole_id": str(hole), "rows": values.to_numpy(dtype=float).tolist()})

    confusion = get[CONFUSION_TABLE][["logged", "predicted", "n", "share"]]
    review = get[REVIEW_TABLE].sort_values("length_m", ascending=False)
    detection = get[DETECTION_TABLE]
    combined = detection[detection["method"] == "combined"][["error", "recall", "auc"]]
    combined = combined.assign(error=[ERROR_KINDS.get(str(e), str(e)) for e in combined["error"]])
    rare = get[ANOMALIES_TABLE].head(RAREST)
    accuracy = get[DOMAIN_METRICS_TABLE]
    return {
        "models": {str(name): MODELS[str(name)] for name in mean.index},
        "block_m": config.cv.block_m,
        "r2": r2,
        "far": far,
        "coverage": float(total["coverage"]),
        "spread": float(total["median_ratio"]),
        "importance": [
            {"feature": FEATURE_LABELS.get(str(name), str(name)), "factor": float(factor)}
            for name, factor in shap_importance(get[SHAP_TABLE]).items()
        ],
        "holes": holes,
        "domain_accuracy": _records(accuracy[["scheme", "accuracy", "balanced_accuracy"]]),
        "confusion": _records(confusion),
        "review": _records(review, 2),
        "review_share": config.anomaly.review_share,
        "detection": _records(combined),
        "rare": _records(
            rare[["hole_id", "depth_from", "domain", "element", "times_neighbors"]].assign(
                au_gpt=rare["au_ppb"] / PPB_PER_GPT, as_ppm=rare["as_ppm"]
            ),
            3,
        ),
    }


def _changed_sensors(drift: pd.DataFrame, strong: float) -> dict[str, Any]:
    """Sensores que difieren con fuerza del entrenamiento, mes a mes, y lo que ya variaban en él.

    Args:
        drift: tabla `plant_drift`.
        strong: PSI desde el que el cambio es fuerte.

    Returns:
        `sensors` (cuántos hay), `test` y `control` (mínimo y máximo por mes; el control compara
        cada mes de entrenamiento con los otros) y `new` (los estables en el control que cambiaron).
    """
    is_control = drift["control"].astype(bool)

    def span(part: pd.DataFrame) -> list[int] | None:
        found = (part["psi"] >= strong).groupby(part["month"]).sum()
        return [int(found.min()), int(found.max())] if len(found) else None

    before = drift[is_control].groupby("sensor")["psi"].max()
    after = drift[~is_control].groupby("sensor")["psi"].max().sort_values(ascending=False)
    new = [
        SENSOR_LABELS.get(str(name), str(name))
        for name, value in after.items()
        if value >= strong and before.get(name, strong) < strong
    ]
    return {
        "sensors": int(drift["sensor"].nunique()),
        "test": span(drift[~is_control]),
        "control": span(drift[is_control]),
        "new": new,
    }


def build_plant_view(
    tables: Mapping[TableKey, pd.DataFrame], config: PlantConfig
) -> dict[str, Any]:
    """Resultados del sensor virtual de sílice.

    Args:
        tables: las de `PLANT_TABLES`.
        config: `configs/plant.yaml`.

    Returns:
        `delay_h` (demora supuesta del laboratorio), `hours` (hora UTC en ms, sílice, predicción,
        P10 y P90 en %, y si el ensayo es válido), `models` y `leaks` (R² y error medio con esa
        demora),
        `delays` (R² según la demora), `coverage`, `monthly` y `drift` (ver `_changed_sensors`).
    """
    hours, metrics, monthly, drift = (tables[key] for key in PLANT_TABLES)
    delay = config.lab_delay_h
    at = metrics[metrics["delay_h"] == delay].set_index("model")[["r2", "mae"]].T.to_dict()

    def scores(names: Mapping[str, str]) -> list[dict[str, Any]]:
        return [
            {
                "model": key,
                "name": label,
                "r2": float(at[key]["r2"]),
                "mae": float(at[key]["mae"]),
            }
            for key, label in names.items()
            if key in at
        ]

    valid = hours[hours["status"] == OK]
    ms = hours["hour"].astype("datetime64[ms]").astype("int64")
    rows = [
        [int(t), *(None if pd.isna(v) else round(float(v), 3) for v in values), status == OK]
        for t, status, *values in zip(
            ms, hours["status"], *(hours[c] for c in ("silica", MAIN, "p10", "p90")), strict=True
        )
    ]
    wide = metrics.pivot(index="delay_h", columns="model", values="r2")
    return {
        "source": config.source.citation,
        "delay_h": delay,
        "hours": rows,
        "models": scores(PLANT_MODELS),
        "leaks": scores(LEAKS),
        "delays": [
            {"delay_h": int(str(h)), "model": float(a), "last": float(b)}
            for h, a, b in zip(wide.index, wide[MAIN], wide["last"], strict=True)
        ],
        "coverage": float(valid["silica"].between(valid["p10"], valid["p90"]).mean()),
        "tested": len(valid),
        "monthly": _records(monthly.assign(month=monthly["month"].dt.strftime("%Y-%m"))),
        "drift": _changed_sensors(drift, config.drift.strong),
    }
