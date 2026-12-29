"""Tablas gold del 3D de la web (tarea 2.6).

`write_viewer_data` escribe en `data/03_gold/` las tablas `viewer_segments` (un tramo por fila, con
sus dos extremos en 3D) y `viewer_collars` (collares y resumen por sondaje de `drillhole_summary`,
dbt). La carga las copia a la base (`minetwin.serving.web_tables`).

Unidades: profundidades y coordenadas X/Y en m; Z en msnm; Au en g/t (`au_gpt = au_ppb / 1000`).
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

from minetwin.config import find_project_root, load_project_config
from minetwin.drillholes.desurvey import locate
from minetwin.io.dbt_runner import GOLD_DUCKDB_NAME
from minetwin.io.parquet import write_parquet_atomic

SEGMENTS_TABLE: Final = "viewer_segments"
COLLARS_TABLE: Final = "viewer_collars"
TRACES_TABLE: Final = "drillhole_traces"
COLLAR_COLUMNS: Final = (
    "hole_id",
    "campaign",
    "x_m",
    "y_m",
    "z_msnm",
    "max_depth_m",
    "au_ppb_wavg",
    "main_domain",
)


SEGMENT_COLUMNS: Final = (
    "hole_id",
    "campaign",
    "depth_from",
    "depth_to",
    "x0",
    "y0",
    "z0",
    "x1",
    "y1",
    "z1",
    "au_gpt",
    "au_below_dl",
    "domain",
)


def build_segments(
    merged: pd.DataFrame, traces: pd.DataFrame, summary: pd.DataFrame
) -> pd.DataFrame:
    """Tramos de `intervals_merged` con sus extremos en 3D y la campaña del sondaje.

    Args:
        merged: gold `intervals_merged` (profundidades en m, Au en ppb).
        traces: gold `drillhole_traces` (estaciones desurveyadas).
        summary: `drillhole_summary` (dbt) con `hole_id` y `campaign` (año).

    Returns:
        `SEGMENT_COLUMNS`, ordenado por sondaje y profundidad; `au_gpt` NaN = tramo sin ensayo.
    """
    stations = {str(h): g.sort_values("depth") for h, g in traces.groupby("hole_id", sort=False)}
    frame = merged.sort_values(["hole_id", "depth_from"]).reset_index(drop=True)
    ends = np.full((len(frame), 6), np.nan)
    for hole, rows in frame.groupby("hole_id", sort=False).indices.items():
        hole_stations = stations[str(hole)]
        top = locate(hole_stations, frame["depth_from"].to_numpy(dtype=float)[rows])
        bottom = locate(hole_stations, frame["depth_to"].to_numpy(dtype=float)[rows])
        ends[rows, :3] = top[["x", "y", "z"]].to_numpy(dtype=float)
        ends[rows, 3:] = bottom[["x", "y", "z"]].to_numpy(dtype=float)
    campaign = frame["hole_id"].map(dict(zip(summary["hole_id"], summary["campaign"], strict=True)))
    out = pd.DataFrame(
        {
            "hole_id": frame["hole_id"].astype(str),
            "campaign": campaign.astype("Int64"),
            "depth_from": frame["depth_from"].astype(float),
            "depth_to": frame["depth_to"].astype(float),
            **{name: ends[:, i] for i, name in enumerate(("x0", "y0", "z0", "x1", "y1", "z1"))},
            "au_gpt": frame["au_ppb"].astype(float) / 1000.0,
            "au_below_dl": frame["au_below_dl"].astype("boolean"),
            "domain": frame["domain"],
        }
    )
    return out.loc[:, list(SEGMENT_COLUMNS)]


def write_viewer_data(gold_dir: Path) -> pd.DataFrame:
    """Escribe `viewer_segments` y `viewer_collars` en la capa gold.

    Args:
        gold_dir: `data/03_gold/` (lee `intervals_merged`, `drillhole_traces` y `gold.duckdb`).

    Returns:
        La tabla de tramos escrita.

    Raises:
        FileNotFoundError: si falta alguna tabla de entrada.
    """
    import duckdb

    inputs = [gold_dir / "intervals_merged.parquet", gold_dir / f"{TRACES_TABLE}.parquet"]
    for path in [*inputs, gold_dir / GOLD_DUCKDB_NAME]:
        if not path.is_file():
            raise FileNotFoundError(f"falta {path}: corre antes `make pipeline` (tareas 2.1–2.3)")
    with duckdb.connect(str(gold_dir / GOLD_DUCKDB_NAME), read_only=True) as con:
        cols = ", ".join(COLLAR_COLUMNS)
        summary = con.execute(f"SELECT {cols} FROM drillhole_summary ORDER BY hole_id").df()
    segments = build_segments(pd.read_parquet(inputs[0]), pd.read_parquet(inputs[1]), summary)
    write_parquet_atomic(segments, gold_dir / f"{SEGMENTS_TABLE}.parquet")
    write_parquet_atomic(summary, gold_dir / f"{COLLARS_TABLE}.parquet")
    return segments


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make viewer`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una tabla gold.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.viz.viewer_data", description="Tablas gold del 3D de la web."
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    gold = load_project_config(root / "configs" / "project.yaml").paths.resolve("gold", root)
    try:
        segments = write_viewer_data(gold)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"visor: {len(segments)} tramos de {segments['hole_id'].nunique()} sondajes")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
