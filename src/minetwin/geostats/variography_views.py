"""Vistas de la variografía para explorarla en la web (tarea 9.3).

El ajuste usa tres direcciones y un mapa horizontal (`variography_io`). Para girar el elipsoide y
ver el parecido también en altura hacen falta, con los mismos datos y parámetros:

- el variograma experimental en cada azimut que se probó, y
- el mapa en los dos planos verticales del modelo: el que sigue su eje mayor y el del menor.

Se calculan sobre los normal scores, que es donde se ajusta el modelo. Salidas: gold
`variogram_fan` y `variogram_sections`.
"""

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import (
    VariographyConfig,
    find_project_root,
    load_composites_config,
    load_project_config,
    load_variography_config,
)
from minetwin.geostats.variography import (
    Direction,
    direction_mask,
    experimental_variogram,
    find_pairs,
    normal_scores,
    plane_map,
    unit_vector,
)
from minetwin.geostats.variography_io import MODELS_TABLE
from minetwin.io.parquet import write_parquet_atomic
from minetwin.utils.seeds import derive_seed

FAN_TABLE: Final = "variogram_fan"
SECTIONS_TABLE: Final = "variogram_sections"
TABLES: Final = (FAN_TABLE, SECTIONS_TABLE)
FAN_COLUMNS: Final = ("domain", "azimuth_deg", "mean_distance_m", "gamma", "n_pairs")
SECTION_COLUMNS: Final = ("domain", "plane", "along_m", "up_m", "gamma", "n_pairs")
PLANES: Final = {"mayor": 0.0, "menor": 90.0}
"""Plano vertical → giro respecto del eje mayor (°)."""


def domain_views(
    values: NDArray[np.float64],
    points: NDArray[np.float64],
    azimuth_deg: float,
    config: VariographyConfig,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Vistas de un dominio.

    Args:
        values: normal score de cada compósito.
        points: coordenadas `(n, 3)` (m).
        azimuth_deg: azimut del eje mayor del modelo (°).
        config: `configs/variography.yaml`.

    Returns:
        Variogramas por azimut (`FAN_COLUMNS` sin `domain`) y mapas verticales (`SECTION_COLUMNS`
        sin `domain`).
    """
    pairs, d = find_pairs(points, config.max_lag_m), config.directions
    fan = []
    for azimuth in np.arange(0.0, 180.0, d.azimuth_step_deg):
        direction = Direction(
            "h",
            float(azimuth),
            0.0,
            d.angle_tolerance_deg,
            d.bandwidth_horizontal_m,
            d.bandwidth_vertical_m,
        )
        found = experimental_variogram(
            values, pairs, config.lag_m, config.max_lag_m, direction_mask(pairs, direction)
        )
        fan.append(found[found["n_pairs"] > 0].assign(azimuth_deg=float(azimuth)))
    up = np.array([0.0, 0.0, 1.0])
    sections = []
    for name, turn in PLANES.items():
        plane = unit_vector(azimuth_deg + turn, 0.0), up
        found = plane_map(
            values, pairs, plane, config.map_cell_m, config.max_lag_m, d.angle_tolerance_deg
        )
        sections.append(
            found.rename(columns={"hu_m": "along_m", "hv_m": "up_m"}).assign(plane=name)
        )
    return (
        pd.concat(fan, ignore_index=True)[list(FAN_COLUMNS[1:])],
        pd.concat(sections, ignore_index=True)[list(SECTION_COLUMNS[1:])],
    )


def build_views(
    composites: pd.DataFrame,
    azimuths_deg: Mapping[str, float],
    config: VariographyConfig,
    seed: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Vistas de todos los dominios con modelo.

    Args:
        composites: compósitos del largo principal (se usan los estimables).
        azimuths_deg: dominio → azimut del eje mayor de su modelo (°).
        config: `configs/variography.yaml`.
        seed: semilla del proyecto; con ella se repiten los normal scores del ajuste.

    Returns:
        Tablas `variogram_fan` y `variogram_sections`.
    """
    usable = composites[composites["estimable"] & composites[config.variable].notna()]
    fans, sections = [], []
    for domain, azimuth in azimuths_deg.items():
        group = usable[usable["domain"] == domain]
        rng = np.random.default_rng(derive_seed(seed, "variography", domain))
        scores = normal_scores(group[config.variable].to_numpy(dtype=np.float64), rng)
        points = group[["x_mid", "y_mid", "z_mid"]].to_numpy(dtype=np.float64)
        fan, section = domain_views(scores, points, azimuth, config)
        fans.append(fan.assign(domain=domain))
        sections.append(section.assign(domain=domain))
    if not fans:
        return pd.DataFrame(columns=list(FAN_COLUMNS)), pd.DataFrame(columns=list(SECTION_COLUMNS))
    return (
        pd.concat(fans, ignore_index=True)[list(FAN_COLUMNS)],
        pd.concat(sections, ignore_index=True)[list(SECTION_COLUMNS)],
    )


def write_views(root: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Lee compósitos y modelos, y escribe las tablas gold de las vistas.

    Args:
        root: raíz del repositorio.

    Returns:
        Lo mismo que `build_views`.

    Raises:
        FileNotFoundError: si falta una entrada.
    """
    configs = root / "configs"
    project = load_project_config(configs / "project.yaml")
    composites = load_composites_config(configs / "composites.yaml")
    config = load_variography_config(configs / "variography.yaml")
    gold = project.paths.resolve("gold", root)
    source = gold / f"{composites.table_name(composites.default_length_m)}.parquet"
    models_file = gold / f"{MODELS_TABLE}.parquet"
    for path in (source, models_file):
        if not path.is_file():
            raise FileNotFoundError(f"falta {path}: corre antes `make variography`")
    models = pd.read_parquet(models_file)
    models = models[models["variable"] == config.normal_score_variable]
    azimuths = {
        str(d): float(a) for d, a in zip(models["domain"], models["azimuth_deg"], strict=True)
    }
    found = build_views(pd.read_parquet(source), azimuths, config, project.seed)
    for name, frame in zip(TABLES, found, strict=True):
        write_parquet_atomic(frame, gold / f"{name}.parquet")
    return found


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make variography-views`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        0 si terminó; 1 si falta una entrada.
    """
    parser = argparse.ArgumentParser(description="Vistas de la variografía para la web")
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        fan, sections = write_views(root)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"vistas de la variografía: {len(fan)} clases, {len(sections)} celdas verticales")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
