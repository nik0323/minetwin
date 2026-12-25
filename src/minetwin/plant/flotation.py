"""Registro de la planta de flotación: lectura y resumen por hora (tarea 10.1)."""

import zipfile
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

RAW_COLUMNS: Final = {
    "% Iron Feed": "iron_feed",
    "% Silica Feed": "silica_feed",
    "Starch Flow": "starch",
    "Amina Flow": "amine",
    "Ore Pulp Flow": "pulp_flow",
    "Ore Pulp pH": "pulp_ph",
    "Ore Pulp Density": "pulp_density",
    **{f"Flotation Column {k:02d} Air Flow": f"air_{k}" for k in range(1, 8)},
    **{f"Flotation Column {k:02d} Level": f"level_{k}" for k in range(1, 8)},
    "% Iron Concentrate": "iron_concentrate",
    "% Silica Concentrate": "silica",
}
"""Columna original → nombre. Leyes en %; caudales, aire y nivel en la unidad de la fuente."""
LAB_COLUMNS: Final = ("iron_feed", "silica_feed", "iron_concentrate", "silica")
SENSORS: Final = tuple(name for name in RAW_COLUMNS.values() if name not in LAB_COLUMNS)
SAME: Final = 1e-9
"""Diferencia bajo la que dos leyes son el mismo número (%)."""


def read_flotation(path: Path) -> pd.DataFrame:
    """Lee el CSV original (coma decimal) desde el zip de Kaggle.

    Args:
        path: archivo zip con un solo CSV.

    Returns:
        `date` y las columnas de `RAW_COLUMNS` con su nombre nuevo.

    Raises:
        ValueError: si el zip no trae un CSV único o faltan columnas.
    """
    with zipfile.ZipFile(path) as archive:
        names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
        if len(names) != 1:
            raise ValueError(f"se esperaba un CSV en {path.name} y hay {len(names)}")
        with archive.open(names[0]) as file:
            raw = pd.read_csv(file, decimal=",", parse_dates=["date"])
    missing = sorted(set(RAW_COLUMNS) - set(raw.columns))
    if missing:
        raise ValueError(f"faltan columnas en {path.name}: {', '.join(missing)}")
    return raw[["date", *RAW_COLUMNS]].rename(columns=RAW_COLUMNS)


def hourly_table(raw: pd.DataFrame, start: pd.Timestamp, frozen_hours: int) -> pd.DataFrame:
    """Una fila por hora, sin saltos, con la calidad del ensayo de sílice.

    Args:
        raw: salida de `read_flotation`.
        start: primera hora que se usa.
        frozen_hours: horas seguidas con el mismo ensayo desde las que el laboratorio está parado.

    Returns:
        Índice `hour`; media de cada columna y desviación de cada sensor (`_sd`), y
        `interpolated` (la sílice varía dentro de la hora: es una recta hasta el ensayo siguiente),
        `frozen` (parte de un tramo parado) y `usable` (ensayo que se puede predecir).
    """
    kept = raw[raw["date"] >= start]
    groups = kept.groupby(kept["date"].dt.floor("h").rename("hour"))
    values = groups[list(RAW_COLUMNS.values())]
    spread = values.std().fillna(0.0)
    out = values.mean().join(spread[list(SENSORS)].add_suffix("_sd")).asfreq("h")
    out["interpolated"] = (spread["silica"] > SAME).reindex(out.index, fill_value=False)
    repeated = out["silica"].diff().abs() <= SAME
    run = (~repeated).cumsum()
    length = run.map(run.value_counts())
    known = out["silica"].notna()
    out["frozen"] = known & (length >= frozen_hours)
    out["usable"] = known & ~out["frozen"] & ~out["interpolated"]
    return out


def assay_age(assay: pd.Series) -> pd.Series:
    """Horas desde que el ensayo tomó su valor, mirando solo hacia atrás.

    Args:
        assay: ensayo de cada hora (%), sin saltos; NaN si no hay uno válido.

    Returns:
        0 en la hora en que cambia; crece mientras se repite o falta.
    """
    filled = assay.ffill()
    changed = (filled.diff().abs() > SAME) | (filled.notna() & filled.shift().isna())
    position = pd.Series(np.arange(len(assay), dtype=np.float64), index=assay.index)
    return position - position.where(changed).ffill()
