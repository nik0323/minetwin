"""Sensor virtual de sílice: variables sin futuro y validación temporal (tarea 10.1, ADR-041)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from itertools import pairwise
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import PlantConfig, PlantValidationConfig
from minetwin.ml.boosting import mean_predictor
from minetwin.ml.evaluate import ratio_interval
from minetwin.plant.flotation import SENSORS, assay_age
from minetwin.utils.seeds import derive_seed, make_rng

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
Split = tuple[BoolArray, BoolArray]
Fit = Callable[[pd.DataFrame, FloatArray, pd.DataFrame], FloatArray]
MAIN: Final = "lab"
"""Modelo principal: lineal, con los ensayos anteriores."""
MODELS: Final = {
    "mean": "Media histórica",
    "sensors": "Solo sensores (árboles)",
    "last": "Repetir el último ensayo",
    MAIN: "Ensayos anteriores (lineal)",
    "lab_sensors": "Ensayos y sensores (lineal)",
    "trees_lab": "Ensayos anteriores (árboles)",
    "trees_lab_sensors": "Ensayos y sensores (árboles)",
}
COMPARISONS: Final = (
    (MAIN, "last"),
    ("lab_sensors", MAIN),
    ("trees_lab_sensors", "trees_lab"),
)
"""`(modelo, base)`. Las dos últimas miden qué agregan los sensores a un mismo tipo de modelo."""
LEAKS: Final = {
    "sensors_random": "Solo sensores, horas al azar",
    "iron": "Árboles con el hierro del mismo ensayo",
    "iron_random": "Con ese hierro y horas al azar",
}
"""Trampas: solo se publican para medir cuánto inflan (ADR-032). Las del hierro llevan además los
ensayos anteriores y los sensores, como `trees_lab_sensors`."""
LAST: Final = "lab_last"
AGE: Final = "lab_age_h"
METRICS: Final = ("n", "bias", "mae", "rmse", "r2")
METRIC_COLUMNS: Final = ("delay_h", "model", *METRICS)
GAIN_COLUMNS: Final = (
    "delay_h",
    "model",
    "base",
    "n",
    "weeks",
    "mse_ratio",
    "ratio_low",
    "ratio_high",
)
COVERAGE: Final = 0.8
"""Parte de los ensayos que debería caer en el rango P10–P90."""
CALIBRATION: Final = 0.25
"""Parte final del entrenamiento con que se mide el error para armar el rango (fracción)."""
MIN_WEEKS: Final = 8
"""Semanas mínimas para sortear el intervalo de la ganancia."""


@dataclass(frozen=True)
class SoftSensor:
    """Resultados del sensor virtual.

    Attributes:
        metrics: `METRIC_COLUMNS` por atraso del laboratorio (h) y modelo; leyes en % de SiO₂.
        predictions: por hora de prueba, lo predicho por cada modelo de `MODELS` con el atraso
            principal, y `p10` y `p90` del modelo `MAIN` (%).
        gain: `GAIN_COLUMNS`: error cuadrático de cada modelo de `COMPARISONS` sobre el de su base;
            menos de 1 es una mejora.
        reference_end: primera hora de prueba.
    """

    metrics: pd.DataFrame
    predictions: pd.DataFrame
    gain: pd.DataFrame
    reference_end: pd.Timestamp


def lab_features(hourly: pd.DataFrame, delay_h: int, lags: int, window_h: int) -> pd.DataFrame:
    """Lo que el laboratorio ya informó al terminar cada hora.

    Los valores interpolados se tratan como faltantes, porque contienen el ensayo siguiente. Un
    tramo parado sí entra: en línea se ve el mismo número, y `AGE` dice hace cuánto.

    Args:
        hourly: salida de `hourly_table`.
        delay_h: horas entre el fin de una hora y su ensayo.
        lags: ensayos anteriores.
        window_h: ventana del promedio (h).

    Returns:
        `LAST`, los ensayos anteriores, su promedio (%) y `AGE` (h).
    """
    assay = hourly["silica"].where(~hourly["interpolated"])
    known = assay.ffill().shift(delay_h)
    out = {LAST: known} | {f"lab_lag_{k}": known.shift(k) for k in range(1, lags)}
    out["lab_mean"] = known.rolling(window_h, min_periods=1).mean()
    out[AGE] = assay_age(assay).shift(delay_h)
    return pd.DataFrame(out)


def sensor_features(hourly: pd.DataFrame, windows_h: tuple[int, ...]) -> pd.DataFrame:
    """Media, desviación y promedios móviles de los sensores hasta la hora que termina.

    Args:
        hourly: salida de `hourly_table`.
        windows_h: ventanas (h).

    Returns:
        Variables en la unidad de cada sensor.
    """
    now = hourly[list(SENSORS)]
    parts = [now, hourly[[f"{s}_sd" for s in SENSORS]]]
    parts += [now.rolling(w, min_periods=1).mean().add_suffix(f"_m{w}") for w in windows_h]
    return pd.concat(parts, axis=1)


def temporal_splits(n: int, config: PlantValidationConfig) -> list[Split]:
    """Tramos sucesivos: se entrena con el pasado y se predice lo que sigue.

    Args:
        n: número de horas.
        config: parte inicial de entrenamiento, tramos y horas libres.

    Returns:
        `(entrenamiento, prueba)` por tramo, sobre las horas en orden.
    """
    position = np.arange(n)
    cuts = np.linspace(config.first_train * n, n, config.splits + 1).astype(np.int64)
    return [
        (position < start - config.gap_h, (position >= start) & (position < end))
        for start, end in pairwise(cuts)
    ]


def out_of_sample(
    fit: Fit, x: pd.DataFrame, y: FloatArray, usable: BoolArray, splits: list[Split]
) -> FloatArray:
    """Predice cada tramo de prueba con un modelo ajustado solo con su entrenamiento.

    Args:
        fit: ajusta con las dos primeras entradas y predice la tercera.
        x: variables por hora.
        y: respuesta.
        usable: horas cuyo ensayo sirve para entrenar.
        splits: salida de `temporal_splits`.

    Returns:
        Predicción por hora; NaN fuera de las pruebas.
    """
    out = np.full(len(x), np.nan)
    for train, test in splits:
        rows = train & usable
        out[test] = fit(x[rows], y[rows], x[test])
    return out


def _linear(x: pd.DataFrame, y: FloatArray, new: pd.DataFrame) -> FloatArray:
    """Regresión lineal regularizada; lo que falta se llena con la mediana del entrenamiento."""
    from sklearn.linear_model import RidgeCV
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    typical = x.median()
    model = make_pipeline(StandardScaler(), RidgeCV(np.logspace(0, 5, 12)))
    model.fit(x.fillna(typical), y)
    return np.asarray(model.predict(new.fillna(typical)), dtype=np.float64)


def _training_mean(x: pd.DataFrame, y: FloatArray, new: pd.DataFrame) -> FloatArray:
    return np.full(len(new), y.mean())


def _last(x: pd.DataFrame, y: FloatArray, new: pd.DataFrame) -> FloatArray:
    return new[LAST].fillna(y.mean()).to_numpy(dtype=np.float64)


def error_metrics(true: FloatArray, estimate: FloatArray) -> dict[str, float]:
    """Métricas de una ley predicha.

    Args:
        true: ensayos (%).
        estimate: predicciones (%).

    Returns:
        `METRICS`: `bias`, `mae` y `rmse` en puntos de %; `r2`, varianza explicada.
    """
    error = estimate - true
    spread = float(((true - true.mean()) ** 2).sum())
    return {
        "n": float(len(true)),
        "bias": float(error.mean()),
        "mae": float(np.abs(error).mean()),
        "rmse": float(np.sqrt((error**2).mean())),
        "r2": 1 - float((error**2).sum()) / spread if spread > 0 else float("nan"),
    }


def _gain(
    delay_h: int,
    true: FloatArray,
    estimates: Mapping[str, FloatArray],
    weeks: NDArray[np.int64],
    draws: int,
    seed: int,
) -> list[tuple[object, ...]]:
    """Filas de `GAIN_COLUMNS`; el intervalo sortea semanas, porque las horas vecinas se parecen."""
    rows: list[tuple[object, ...]] = []
    for model, base in COMPARISONS:
        own, other = ((estimates[name] - true) ** 2 for name in (model, base))
        low, high = ratio_interval(own, other, weeks, draws, MIN_WEEKS, seed)
        ratio = float(own.sum() / other.sum())
        rows.append((delay_h, model, base, len(true), len(np.unique(weeks)), ratio, low, high))
    return rows


def error_range(
    fit: Fit, x: pd.DataFrame, y: FloatArray, usable: BoolArray, splits: list[Split]
) -> tuple[FloatArray, FloatArray]:
    """Factores que llevan la predicción a los límites del rango `COVERAGE`.

    En cada tramo se ajusta con la primera parte del entrenamiento y se mide real / predicho en la
    parte final (`CALIBRATION`): el rango nunca ve la prueba.

    Args:
        fit: ajusta con las dos primeras entradas y predice la tercera.
        x: variables por hora.
        y: respuesta.
        usable: horas cuyo ensayo sirve.
        splits: salida de `temporal_splits`.

    Returns:
        Factor bajo y alto por hora; NaN fuera de las pruebas.
    """
    low, high = np.full(len(x), np.nan), np.full(len(x), np.nan)
    tail = (1 - COVERAGE) / 2
    for train, test in splits:
        rows = np.flatnonzero(train & usable)
        cut = int(len(rows) * (1 - CALIBRATION))
        early, late = rows[:cut], rows[cut:]
        ratio = y[late] / fit(x.iloc[early], y[early], x.iloc[late])
        low[test], high[test] = np.quantile(ratio, [tail, 1 - tail])
    return low, high


def run_soft_sensor(hourly: pd.DataFrame, config: PlantConfig, seed: int) -> SoftSensor:
    """Valida los modelos con cada atraso del laboratorio y mide las trampas (determinista).

    Args:
        hourly: salida de `hourly_table`.
        config: `configs/plant.yaml`.
        seed: semilla.

    Returns:
        Métricas, predicciones y ganancias.
    """
    y = hourly["silica"].to_numpy(dtype=np.float64)
    usable = hourly["usable"].to_numpy(dtype=np.bool_)
    sensors = sensor_features(hourly, config.sensor_windows_h)
    splits = temporal_splits(len(hourly), config.validation)
    in_test = np.any([test for _, test in splits], axis=0)
    tested = in_test & usable
    weeks = (np.arange(len(hourly)) // (24 * 7)).astype(np.int64)
    trees = mean_predictor(config.model, derive_seed(seed, "plant"))
    alone = out_of_sample(trees, sensors, y, usable, splits)

    rows: list[tuple[object, ...]] = []
    gains: list[tuple[object, ...]] = []

    def score(delay_h: int, model: str, estimate: FloatArray) -> None:
        values = error_metrics(y[tested], estimate[tested])
        rows.append((delay_h, model, *(values[m] for m in METRICS)))

    def features(delay_h: int) -> pd.DataFrame:
        return lab_features(hourly, delay_h, config.lab_lags, config.lab_window_h)

    def evaluate(delay_h: int) -> dict[str, FloatArray]:
        lab = features(delay_h)
        both = lab.join(sensors)
        cases = {
            "mean": (_training_mean, lab),
            "last": (_last, lab),
            MAIN: (_linear, lab),
            "lab_sensors": (_linear, both),
            "trees_lab": (trees, lab),
            "trees_lab_sensors": (trees, both),
        }
        found = {"sensors": alone} | {
            name: out_of_sample(fit, x, y, usable, splits) for name, (fit, x) in cases.items()
        }
        for name in MODELS:
            score(delay_h, name, found[name])
        shown = {name: estimate[tested] for name, estimate in found.items()}
        draws = config.validation.draws
        gains.extend(
            _gain(delay_h, y[tested], shown, weeks[tested], draws, derive_seed(seed, "plant"))
        )
        return found

    by_delay = {delay_h: evaluate(delay_h) for delay_h in config.lab_delays_h}
    main, lab = by_delay[config.lab_delay_h], features(config.lab_delay_h)

    parts = config.validation.splits
    fold = make_rng(seed, "plant", "random").permutation(len(hourly)) % parts
    shuffled = [(fold != k, fold == k) for k in range(parts)]
    with_iron = lab.join(sensors).join(hourly[["iron_concentrate"]])
    cheats = {
        "sensors_random": (sensors, shuffled),
        "iron": (with_iron, splits),
        "iron_random": (with_iron, shuffled),
    }
    for name in LEAKS:
        x, how = cheats[name]
        score(config.lab_delay_h, name, out_of_sample(trees, x, y, usable, how))

    low, high = error_range(_linear, lab, y, usable, splits)
    limits = {"p10": main[MAIN] * low, "p90": main[MAIN] * high}
    predictions = pd.DataFrame({name: main[name] for name in MODELS} | limits, index=hourly.index)
    return SoftSensor(
        metrics=pd.DataFrame(rows, columns=list(METRIC_COLUMNS)),
        predictions=predictions[in_test],
        gain=pd.DataFrame(gains, columns=list(GAIN_COLUMNS)),
        reference_end=hourly.index[int(np.flatnonzero(in_test)[0])],
    )
