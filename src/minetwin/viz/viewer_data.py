"""Tablas gold del visor 3D y su lectura (tareas 2.6 y 8.2).

`write_viewer_data` arma `viewer_segments` (un tramo por fila con sus extremos en 3D,
`minetwin.viz.drillholes3d.build_segments`) y `viewer_collars` (collares y resumen por sondaje de
`drillhole_summary`, dbt) en `data/03_gold/`. `load_viewer_data` los lee para cargarlos en la base,
de donde la API se los entrega a la web (`minetwin.viz.datasets`, ADR-037).
"""

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pandas as pd

from minetwin.config import find_project_root, load_project_config
from minetwin.geology.domains import load_domain_mapping
from minetwin.io.dbt_runner import GOLD_DUCKDB_NAME
from minetwin.io.parquet import write_parquet_atomic
from minetwin.viz.drillholes3d import build_segments
from minetwin.viz.theme import domain_colors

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


@dataclass(frozen=True)
class ViewerData:
    """Datos que usa la web.

    Attributes:
        segments: `viewer_segments`.
        traces: `drillhole_traces` (estaciones desurveyadas, contexto gris).
        collars: `viewer_collars`.
        colors: dominio → color, por código de dominio.
        campaigns: campañas (años) presentes, en orden.
    """

    segments: pd.DataFrame
    traces: pd.DataFrame
    collars: pd.DataFrame
    colors: dict[str, str]
    campaigns: tuple[int, ...]


def load_viewer_data(gold_dir: Path, mapping_csv: Path) -> ViewerData:
    """Lee las tablas del visor.

    Args:
        gold_dir: `data/03_gold/`.
        mapping_csv: `configs/domain_mapping.csv` (códigos de dominio para los colores).

    Returns:
        Datos del visor.

    Raises:
        FileNotFoundError: si faltan las tablas del visor.
    """
    paths = [gold_dir / f"{t}.parquet" for t in (SEGMENTS_TABLE, TRACES_TABLE, COLLARS_TABLE)]
    missing = [p.name for p in paths if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing} en {gold_dir}: corre `make viewer`")
    segments, traces, collars = (pd.read_parquet(p) for p in paths)
    mapping = load_domain_mapping(mapping_csv)
    codes = dict(zip(mapping["domain"], mapping["domain_code"].astype(int), strict=True))
    campaigns = tuple(sorted(int(c) for c in collars["campaign"].dropna().unique()))
    return ViewerData(segments, traces, collars, domain_colors(codes), campaigns)


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make viewer`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una tabla gold.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.viz.viewer_data", description="Tablas gold del visor 3D."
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
