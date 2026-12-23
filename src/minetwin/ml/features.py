"""Variables de los modelos de ML (tarea 7.1): geoquímica en logaritmo, roca y dominio."""

from collections.abc import Sequence
from typing import Final

import numpy as np
import pandas as pd

POSITION: Final = ("x_mid", "y_mid", "z_mid")


def log_elements(frame: pd.DataFrame, elements: Sequence[str], floor: float) -> pd.DataFrame:
    """Logaritmo decimal de cada elemento.

    Args:
        frame: tabla con las columnas `elements` (ppb o ppm).
        elements: columnas.
        floor: piso antes del logaritmo (unidad del elemento).

    Returns:
        Una columna por elemento; los valores sin dato quedan en NaN.
    """
    values = frame[list(elements)].astype(np.float64).clip(lower=floor)
    return pd.DataFrame(np.log10(values.to_numpy()), columns=values.columns, index=values.index)


def rock_at_midpoint(composites: pd.DataFrame, intervals: pd.DataFrame) -> pd.Series:
    """Roca logueada en el punto medio de cada compósito.

    Args:
        composites: `hole_id`, `depth_from` y `depth_to` (m).
        intervals: gold `intervals_merged` (`hole_id`, `depth_from`, `depth_to`, `rock_type`).

    Returns:
        Código de roca, en el orden de `composites`; NaN si ningún intervalo contiene el punto.
    """
    middle = pd.DataFrame(
        {
            "hole_id": composites["hole_id"].astype(str),
            "middle": (composites["depth_from"] + composites["depth_to"]).astype(np.float64) / 2,
            "row": np.arange(len(composites)),
        }
    )
    logged = pd.DataFrame(
        {
            "hole_id": intervals["hole_id"].astype(str),
            "start": intervals["depth_from"].astype(np.float64),
            "end": intervals["depth_to"].astype(np.float64),
            "rock": intervals["rock_type"],
        }
    )
    joined = pd.merge_asof(
        middle.sort_values("middle"),
        logged.sort_values("start"),
        left_on="middle",
        right_on="start",
        by="hole_id",
    ).sort_values("row")
    inside = joined["middle"] <= joined["end"]
    return pd.Series(joined["rock"].where(inside).to_numpy(), index=composites.index, name="rock")


def grade_features(
    composites: pd.DataFrame, intervals: pd.DataFrame, elements: Sequence[str], floor: float
) -> pd.DataFrame:
    """Variables para predecir la ley de Au sin usar Au ni la posición.

    Args:
        composites: compósitos (`hole_id`, `depth_from`, `depth_to`, `domain` y `elements`).
        intervals: gold `intervals_merged`.
        elements: columnas de los elementos (ppm).
        floor: piso antes del logaritmo (ppm).

    Returns:
        Elementos en log10, `rock_type` y `domain` como categorías, con el índice de `composites`.
    """
    table = log_elements(composites, elements, floor)
    table["rock_type"] = rock_at_midpoint(composites, intervals).astype("category")
    table["domain"] = composites["domain"].astype("category")
    return table
