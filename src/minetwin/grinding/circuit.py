"""Registro horario de una planta de oro: lectura y horas utilizables (tarea 10.2)."""

from pathlib import Path
from typing import Final

import pandas as pd

from minetwin.config import GrindingLimitsConfig

RAW_COLUMNS: Final = {
    "rougher.input.feed_size": "size",
    "rougher.input.feed_rate": "throughput",
    "rougher.input.feed_sol": "solids",
    "rougher.input.feed_au": "feed_au",
    "rougher.output.tail_au": "tail_au",
    "rougher.output.concentrate_au": "concentrate_au",
    "rougher.output.recovery": "recovery",
}
"""Columna original → nombre. Tamaño en µm y tonelaje en t/h `[SUPUESTO: la fuente no da unidades]`;
sólidos y recuperación en %; leyes en la unidad de la fuente."""


def read_circuit(path: Path) -> pd.DataFrame:
    """Lee el CSV original.

    Args:
        path: archivo CSV de la fuente.

    Returns:
        Las columnas de `RAW_COLUMNS` con su nombre nuevo, ordenadas por hora (índice `hour`).

    Raises:
        ValueError: si faltan columnas o hay horas repetidas.
    """
    columns = pd.read_csv(path, nrows=0).columns
    missing = sorted({"date", *RAW_COLUMNS} - set(columns))
    if missing:
        raise ValueError(f"faltan columnas en {path.name}: {', '.join(missing)}")
    raw = pd.read_csv(path, usecols=["date", *RAW_COLUMNS], parse_dates=["date"])
    table = raw.rename(columns={"date": "hour", **RAW_COLUMNS}).set_index("hour").sort_index()
    if table.index.has_duplicates:
        raise ValueError(f"horas repetidas en {path.name}")
    return table[list(RAW_COLUMNS.values())]


def balance_recovery(table: pd.DataFrame) -> pd.Series:
    """Recuperación por balance de metal de dos productos: `C(F − T) / (F(C − T))`.

    Args:
        table: leyes de alimentación, concentrado y cola, en la misma unidad.

    Returns:
        Recuperación (%).
    """
    feed, tail, product = (table[c] for c in ("feed_au", "tail_au", "concentrate_au"))
    out: pd.Series = 100 * product * (feed - tail) / (feed * (product - tail))
    return out


def valid_hours(table: pd.DataFrame, limits: GrindingLimitsConfig) -> pd.DataFrame:
    """Horas con la planta en marcha y mediciones posibles.

    Args:
        table: salida de `read_circuit`.
        limits: límites de cada variable.

    Returns:
        Las filas completas y dentro de los límites.
    """
    complete = table.dropna()
    keep = (
        (complete["throughput"] >= limits.min_throughput)
        & complete["size"].between(*limits.size_um)
        & complete["recovery"].between(*limits.recovery_pct)
        & (complete["feed_au"] >= limits.min_feed_au)
        & (complete["tail_au"] >= limits.min_tail_au)
    )
    return complete[keep]
