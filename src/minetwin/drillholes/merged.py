"""Tabla gold `intervals_merged`: assay ∪ litología con punto medio 3D (tarea 2.2; PLAN §5.2).

Cada segmento sale de `minetwin.drillholes.intervals.merge_intervals` (división en contactos) y
su punto medio se ubica sobre la traza desurveyada (`minetwin.drillholes.desurvey.locate`).
"""

import argparse
import sys
from collections.abc import Collection, Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from minetwin.config import find_project_root, load_project_config, load_silver_config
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
    assay: pd.DataFrame,
    lithology: pd.DataFrame,
    traces: pd.DataFrame,
    *,
    tol: float,
    excluded_holes: Collection[str],
) -> pd.DataFrame:
    """Construye `intervals_merged` desde silver y las trazas (función pura).

    Args:
        assay: tabla silver `assay`.
        lithology: tabla silver `lithology` (con `domain` y `domain_group`).
        traces: tabla gold `drillhole_traces`.
        tol: tolerancia para fusionar contactos (m).
        excluded_holes: sondajes que quedan en la tabla con `for_estimation = False`.

    Returns:
        Tabla validada con `minetwin.schemas.gold.INTERVALS_MERGED`.
    """
    merged = merge_intervals(assay, ASSAY_VALUES, lithology, LITHOLOGY_VALUES, tol=tol)
    merged = add_midpoints(merged, traces).astype({"au_below_dl": "boolean", "rock_code": "Int64"})
    merged["for_estimation"] = ~merged["hole_id"].isin(list(excluded_holes))
    result: pd.DataFrame = INTERVALS_MERGED.validate(
        merged[list(INTERVALS_MERGED.columns)], lazy=True
    )
    return result


def estimation_intervals(merged: pd.DataFrame) -> pd.DataFrame:
    """Tramos que entran a la estimación: sin los sondajes de posición dudosa (Q12).

    La usa todo lo que depende de la posición o alimenta la estimación: EDA y topes, contactos,
    sólidos, compósitos, contraste y terreno.

    Args:
        merged: gold `intervals_merged`.

    Returns:
        Copia con las filas de `for_estimation`.

    Raises:
        ValueError: si la tabla es anterior a esa columna.
    """
    if "for_estimation" not in merged:
        raise ValueError("intervals_merged no tiene for_estimation: corre antes `make pipeline`")
    return merged[merged["for_estimation"]].reset_index(drop=True)


def write_intervals_merged(
    silver_dir: Path, gold_dir: Path, *, tol: float, exclude_suspect: bool
) -> pd.DataFrame:
    """Lee silver y las trazas gold, construye `intervals_merged` y lo escribe.

    Args:
        silver_dir: directorio `data/02_silver/`.
        gold_dir: directorio `data/03_gold/` (debe contener `drillhole_traces`).
        tol: tolerancia para fusionar contactos (m).
        exclude_suspect: si los sondajes con `coord_quality = 'suspect'` quedan fuera de la
            estimación.

    Returns:
        La tabla escrita.
    """
    collar = pd.read_parquet(silver_dir / "collar.parquet", columns=["hole_id", "coord_quality"])
    suspect = collar.loc[collar["coord_quality"] == "suspect", "hole_id"].astype(str)
    merged = build_intervals_merged(
        pd.read_parquet(silver_dir / "assay.parquet"),
        pd.read_parquet(silver_dir / "lithology.parquet"),
        read_gold(gold_dir, TRACES_TABLE),
        tol=tol,
        excluded_holes=set(suspect) if exclude_suspect else (),
    )
    write_parquet_atomic(merged, gold_dir / f"{MERGED_TABLE}.parquet")
    return merged


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos.

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una entrada.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.drillholes.merged",
        description="Intervalos con punto medio en data/03_gold.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    paths = load_project_config(root / "configs" / "project.yaml").paths
    silver = load_silver_config(root / "configs" / "silver.yaml")
    try:
        merged = write_intervals_merged(
            paths.resolve("silver", root),
            paths.resolve("gold", root),
            tol=silver.interval_tolerance_m,
            exclude_suspect=silver.suspect_collars.exclude_from_estimation,
        )
    except FileNotFoundError as exc:
        print(f"error: {exc}; corre antes `make silver` y `make intervals`", file=sys.stderr)
        return 1
    print(f"intervalos: {len(merged)} segmentos de {merged['hole_id'].nunique()} sondajes")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
