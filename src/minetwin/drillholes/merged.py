"""Tabla gold `intervals_merged`: assay ∪ litología con punto medio 3D (tarea 2.2; PLAN §5.2).

Cada segmento sale de `minetwin.drillholes.intervals.merge_intervals` (división en contactos) y
su punto medio se ubica sobre la traza desurveyada (`minetwin.drillholes.desurvey.locate`).
"""

from pathlib import Path

import numpy as np
import pandas as pd

from minetwin.drillholes.desurvey import locate
from minetwin.drillholes.intervals import merge_intervals
from minetwin.drillholes.traces import TRACES_TABLE, read_gold
from minetwin.io.parquet import write_parquet_atomic
from minetwin.schemas.gold import INTERVALS_MERGED

MERGED_TABLE = "intervals_merged"
ASSAY_VALUES: tuple[str, ...] = (
    "sample_id",
    "au_ppb",
    "au_below_dl",
    "ag_ppm",
    "as_ppm",
    "cu_ppm",
    "zn_ppm",
)
LITHOLOGY_VALUES: tuple[str, ...] = ("rock_type", "rock_code", "domain", "domain_group")


def add_midpoints(intervals: pd.DataFrame, traces: pd.DataFrame) -> pd.DataFrame:
    """Agrega `x_mid`, `y_mid`, `z_mid` (m, msnm) en la profundidad media de cada intervalo.

    Args:
        intervals: `hole_id`, `depth_from`, `depth_to` (m).
        traces: tabla `drillhole_traces` (estaciones desurveyadas).

    Returns:
        Copia de `intervals` con las tres columnas nuevas.

    Raises:
        ValueError: si un sondaje no tiene traza o un punto medio cae fuera de ella.
    """
    stations = {str(h): g for h, g in traces.groupby("hole_id", sort=False)}
    missing = sorted(set(intervals["hole_id"]) - set(stations))
    if missing:
        msg = f"sondajes sin traza desurveyada: {missing}"
        raise ValueError(msg)
    out = intervals.copy()
    xyz = np.full((len(out), 3), np.nan)
    mids = ((out["depth_from"] + out["depth_to"]) / 2.0).to_numpy(dtype=float)
    positions = np.arange(len(out))
    for hole, rows in out.groupby("hole_id", sort=False).indices.items():
        hole_stations = stations[str(hole)].sort_values("depth")
        located = locate(hole_stations, mids[rows])
        xyz[positions[rows]] = located[["x", "y", "z"]].to_numpy(dtype=float)
    out["x_mid"], out["y_mid"], out["z_mid"] = xyz[:, 0], xyz[:, 1], xyz[:, 2]
    return out


def build_intervals_merged(
    assay: pd.DataFrame, lithology: pd.DataFrame, traces: pd.DataFrame, *, tol: float
) -> pd.DataFrame:
    """Construye `intervals_merged` desde silver y las trazas (función pura).

    Args:
        assay: tabla silver `assay`.
        lithology: tabla silver `lithology` (con `domain` y `domain_group`).
        traces: tabla gold `drillhole_traces`.
        tol: tolerancia para fusionar contactos (m).

    Returns:
        Tabla validada con `minetwin.schemas.gold.INTERVALS_MERGED`.
    """
    merged = merge_intervals(assay, ASSAY_VALUES, lithology, LITHOLOGY_VALUES, tol=tol)
    merged = add_midpoints(merged, traces).astype({"au_below_dl": "boolean", "rock_code": "Int64"})
    result: pd.DataFrame = INTERVALS_MERGED.validate(
        merged[list(INTERVALS_MERGED.columns)], lazy=True
    )
    return result


def write_intervals_merged(silver_dir: Path, gold_dir: Path, *, tol: float) -> pd.DataFrame:
    """Lee silver y las trazas gold, construye `intervals_merged` y lo escribe.

    Args:
        silver_dir: directorio `data/02_silver/`.
        gold_dir: directorio `data/03_gold/` (debe contener `drillhole_traces`).
        tol: tolerancia para fusionar contactos (m).

    Returns:
        La tabla escrita.
    """
    merged = build_intervals_merged(
        pd.read_parquet(silver_dir / "assay.parquet"),
        pd.read_parquet(silver_dir / "lithology.parquet"),
        read_gold(gold_dir, TRACES_TABLE),
        tol=tol,
    )
    write_parquet_atomic(merged, gold_dir / f"{MERGED_TABLE}.parquet")
    return merged
