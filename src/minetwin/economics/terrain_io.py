"""Terreno del proyecto desde las tablas gold: lo usan los recursos y el rajo (ADR-048)."""

from pathlib import Path

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import (
    load_economics_config,
    load_kriging_config,
    load_project_config,
    load_solids_config,
)
from minetwin.drillholes.merged import MERGED_TABLE, estimation_intervals
from minetwin.economics.terrain import (
    FloatArray,
    Terrain,
    raise_over_samples,
    terrain_from_collars,
)

COLLARS_FILE = "viewer_collars.parquet"


def terrain_points(collars: pd.DataFrame, merged: pd.DataFrame) -> tuple[FloatArray, FloatArray]:
    """Collares y muestras que fijan el terreno, sin los sondajes de posición dudosa (Q12).

    Args:
        collars: `viewer_collars` (`hole_id`; m, m, msnm).
        merged: gold `intervals_merged`. Un collar sin tramos se conserva.

    Returns:
        `(x, y, z)` de los collares y de los puntos medios de las muestras (m, m, msnm).

    Raises:
        ValueError: si `merged` es anterior a la columna `for_estimation`.
    """
    samples = estimation_intervals(merged)[["x_mid", "y_mid", "z_mid"]].dropna()
    excluded = merged.loc[~merged["for_estimation"], "hole_id"]
    good = collars[~collars["hole_id"].isin(excluded)]
    return (
        good[["x_m", "y_m", "z_msnm"]].to_numpy(dtype=np.float64),
        samples.to_numpy(dtype=np.float64),
    )


def load_terrain(root: Path) -> Terrain:
    """Terreno interpolado desde los collares y subido sobre las muestras.

    Args:
        root: raíz del repositorio.

    Returns:
        Superficie con que se cuentan los recursos y se diseña el rajo.

    Raises:
        FileNotFoundError: si falta alguna tabla.
    """
    configs = root / "configs"
    gold = load_project_config(configs / "project.yaml").paths.resolve("gold", root)
    for name, command in (
        (COLLARS_FILE, "make viewer"),
        (f"{MERGED_TABLE}.parquet", "make pipeline"),
    ):
        if not (gold / name).exists():
            raise FileNotFoundError(f"falta {gold / name}: corre antes `{command}`")
    collars, samples = terrain_points(
        pd.read_parquet(gold / COLLARS_FILE), pd.read_parquet(gold / f"{MERGED_TABLE}.parquet")
    )
    terrain = terrain_from_collars(collars, load_solids_config(configs / "solids.yaml").pad_m)
    # Contactos separados por una celda del rajo, para que ambas etapas usen la misma superficie.
    block_m = load_kriging_config(configs / "kriging.yaml").block_size_m[0]
    factor = load_economics_config(configs / "economics.yaml").pit.block_factor[0]
    return raise_over_samples(terrain, samples, float(block_m * factor))


def above_terrain(terrain: Terrain, blocks: pd.DataFrame) -> NDArray[np.bool_]:
    """Bloques con el centro a la altura del terreno o más arriba: son aire.

    Args:
        terrain: superficie.
        blocks: centros `x`, `y`, `z` (m, m, msnm).

    Returns:
        Una marca por bloque.
    """
    xy, column = np.unique(blocks[["x", "y"]].to_numpy(np.float64), axis=0, return_inverse=True)
    height = terrain.elevation(xy)[column]
    out: NDArray[np.bool_] = blocks["z"].to_numpy(np.float64) >= height
    return out
