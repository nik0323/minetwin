"""Modelos LightGBM de la tarea 7.1, deterministas y con parámetros de `configs/ml.yaml`."""

from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import BoostingConfig
from minetwin.ml.spatial_cv import Predict

if TYPE_CHECKING:
    import lightgbm as lgb

FloatArray = NDArray[np.float64]


def _parameters(config: BoostingConfig, seed: int) -> dict[str, Any]:
    return {
        "n_estimators": config.trees,
        "learning_rate": config.learning_rate,
        "num_leaves": config.leaves,
        "min_child_samples": config.min_leaf_samples,
        "subsample": config.row_fraction,
        "subsample_freq": 1,
        "colsample_bytree": config.column_fraction,
        "n_jobs": config.threads,
        "random_state": seed,
        "deterministic": True,
        "force_row_wise": True,
        "verbose": -1,
    }


def fit_mean(
    x: pd.DataFrame, y: NDArray[np.generic], config: BoostingConfig, seed: int
) -> "lgb.LGBMRegressor":
    """Modelo de la media de una variable positiva y asimétrica (objetivo gamma).

    Args:
        x: variables.
        y: respuesta (> 0).
        config: parámetros de LightGBM.
        seed: semilla.

    Returns:
        Modelo ajustado; internamente trabaja con el logaritmo natural de la media.
    """
    import lightgbm as lgb

    return lgb.LGBMRegressor(objective="gamma", **_parameters(config, seed)).fit(x, y)


def balance_factor(model: "lgb.LGBMRegressor", x: pd.DataFrame, y: NDArray[np.generic]) -> float:
    """Factor que iguala la suma predicha a la real en el entrenamiento (ADR-040).

    El objetivo gamma con enlace logarítmico no conserva la media: subestima incluso los datos con
    que se ajustó.

    Args:
        model: modelo de `fit_mean`.
        x: variables con que se ajustó.
        y: respuesta con que se ajustó (> 0).

    Returns:
        Factor adimensional por el que multiplicar las predicciones.
    """
    fitted = np.asarray(model.predict(x), dtype=np.float64)
    return float(np.asarray(y, dtype=np.float64).sum() / fitted.sum())


def mean_predictor(config: BoostingConfig, seed: int) -> Predict:
    """Ajusta y predice la media (`fit_mean` por `balance_factor`), para `out_of_fold`."""

    def predict(x: pd.DataFrame, y: NDArray[np.generic], new: pd.DataFrame) -> FloatArray:
        model = fit_mean(x, y, config, seed)
        fitted = np.asarray(model.predict(new), dtype=np.float64)
        return balance_factor(model, x, y) * fitted

    return predict


def fit_quantile(
    x: pd.DataFrame, y: NDArray[np.generic], level: float, config: BoostingConfig, seed: int
) -> "lgb.LGBMRegressor":
    """Modelo del cuantil `level` (fracción) de `y`."""
    import lightgbm as lgb

    model = lgb.LGBMRegressor(objective="quantile", alpha=level, **_parameters(config, seed))
    return model.fit(x, y)


def quantile_predictor(level: float, config: BoostingConfig, seed: int) -> Predict:
    """Ajusta y predice el cuantil `level` (fracción), para `out_of_fold`."""

    def predict(x: pd.DataFrame, y: NDArray[np.generic], new: pd.DataFrame) -> FloatArray:
        return np.asarray(fit_quantile(x, y, level, config, seed).predict(new), dtype=np.float64)

    return predict


def class_predictor(classes: NDArray[np.str_], config: BoostingConfig, seed: int) -> Predict:
    """Ajusta y predice la probabilidad de cada clase, para `out_of_fold`.

    Args:
        classes: clases, en el orden de las columnas de salida. Una clase que falta en el
            entrenamiento queda en NaN: el modelo no puede opinar sobre ella.
        config: parámetros de LightGBM.
        seed: semilla.

    Returns:
        Función de ajuste y predicción; cada clase pesa lo mismo en el ajuste.
    """
    import lightgbm as lgb

    def predict(x: pd.DataFrame, y: NDArray[np.generic], new: pd.DataFrame) -> FloatArray:
        out = np.full((len(new), len(classes)), np.nan)
        known = np.unique(y)
        if len(known) == 1:
            out[:, np.searchsorted(classes, known)] = 1.0
            return out
        model = lgb.LGBMClassifier(class_weight="balanced", **_parameters(config, seed))
        probability = np.asarray(model.fit(x, y).predict_proba(new), dtype=np.float64)
        out[:, np.searchsorted(classes, model.classes_)] = probability
        return out

    return predict


def contributions(model: "lgb.LGBMRegressor", x: pd.DataFrame) -> pd.DataFrame:
    """Aporte de cada variable a cada predicción (valores SHAP de LightGBM).

    Args:
        model: modelo de `fit_mean`.
        x: variables.

    Returns:
        Una columna por variable, en unidades de logaritmo natural: `exp(aporte)` es el factor por
        el que esa variable multiplica la ley.
    """
    values = np.asarray(model.predict(x, pred_contrib=True), dtype=np.float64)
    return pd.DataFrame(values[:, :-1], columns=x.columns, index=x.index)
