"""Replay de la planta: las horas guardadas, listas para enviarse una a una (tarea 10.1)."""

import io
from collections.abc import Hashable, Mapping
from datetime import datetime
from typing import Any, Final

import pandas as pd
from sqlalchemy import Engine

from minetwin.plant.flotation import SENSORS
from minetwin.plant.plant_io import HOURS_TABLE, OK
from minetwin.plant.soft_sensor import MAIN
from minetwin.serving import queries
from minetwin.serving.database import reading

DATASET: Final = "plant"


def load_hours(engine: Engine, timeout_s: int) -> pd.DataFrame:
    """Tabla `plant_hours` desde la base.

    Args:
        engine: motor de la base.
        timeout_s: tiempo máximo de la consulta (s).

    Returns:
        Horas de prueba, en orden.

    Raises:
        NotFoundError: si la planta no está cargada.
    """
    with reading(engine, timeout_s) as connection:
        content = queries.web_content(connection, DATASET, HOURS_TABLE).content
    # Sin `minetwin.viz`: la imagen de la API no trae Plotly.
    return pd.read_parquet(io.BytesIO(content))


def replay_rows(
    hours: pd.DataFrame, count: int, start: datetime | None = None, after: datetime | None = None
) -> list[dict[str, Any]]:
    """Horas consecutivas para el replay.

    Args:
        hours: tabla `plant_hours`.
        count: máximo de horas.
        start: primera hora; `None` parte desde el principio.
        after: última hora ya recibida: sigue desde la siguiente y manda sobre `start`. Si era la
            última de la tabla, no queda nada por enviar.

    Returns:
        Por hora: `hour`, `status`, `silica` (%; `None` si el ensayo no es válido), `forecast`,
        `p10` y `p90` (%), y `sensors` en la unidad de la fuente (`None` si falta el dato).

    Raises:
        InvalidFilterError: si no hay horas en ese período.
    """
    kept = hours
    if after is not None:
        kept = hours[hours["hour"] > after]
    elif start is not None:
        kept = hours[hours["hour"] >= start]
    if kept.empty and after != hours["hour"].max():
        first, last = hours["hour"].min(), hours["hour"].max()
        raise queries.InvalidFilterError(
            f"no hay horas en ese período: van de {first:%Y-%m-%dT%H:%M} a {last:%Y-%m-%dT%H:%M}"
        )

    def value(row: Mapping[Hashable, Any], name: str) -> float | None:
        return None if pd.isna(row[name]) else float(row[name])

    return [
        {
            "hour": row["hour"].to_pydatetime(),
            "status": row["status"],
            "silica": value(row, "silica") if row["status"] == OK else None,
            "forecast": value(row, MAIN),
            "p10": value(row, "p10"),
            "p90": value(row, "p90"),
            "sensors": {name: value(row, name) for name in SENSORS},
        }
        for row in kept.head(count).to_dict("records")
    ]
