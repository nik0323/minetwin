"""¿Están bien orientados los ejes de las coordenadas? (ADR-047).

Los sondajes se ubican con dos fuentes: la boca, de la tabla de collares, y el rumbo, de la de
desviaciones. Si los ejes de los collares vienen cruzados, cada sondaje sale de donde debe pero
apunta hacia otro lado. Eso se nota en los sondajes vecinos: con la orientación correcta, dos que
pasan cerca encuentran la misma roca y leyes parecidas más seguido.

Se prueban las orientaciones posibles del desplazamiento respecto de la boca (giros, con y sin
espejo) y se mide ese parecido entre sondajes distintos. Cada par de sondajes pesa igual, para que
no mande uno muy largo.

Uso: `python -m minetwin.drillholes.axis_check` (requiere `make composites`).
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import find_project_root, load_composites_config, load_project_config

FloatArray = NDArray[np.float64]

RADIUS_M: Final = 12.0
"""Distancia (m) a la que dos compósitos de sondajes distintos se comparan. [SUPUESTO: con 8 y 20 m
gana la misma orientación.]"""
ELEMENTS: Final = ("au_ppb_cap", "as_ppm", "zn_ppm")


def rotated(offsets: FloatArray, angle_deg: float, mirror: bool) -> FloatArray:
    """Desplazamientos horizontales con otra orientación.

    Args:
        offsets: este y norte respecto de la boca `(n, 2)` (m).
        angle_deg: giro antihorario (°).
        mirror: intercambiar antes el este y el norte.

    Returns:
        Desplazamientos `(n, 2)` (m).
    """
    east, north = offsets[:, ::-1].T if mirror else offsets.T
    a = np.radians(angle_deg)
    return np.column_stack(
        [east * np.cos(a) - north * np.sin(a), east * np.sin(a) + north * np.cos(a)]
    )


def neighbour_agreement(
    points: FloatArray,
    holes: NDArray[np.int64],
    rock: NDArray[np.int64],
    ranks: FloatArray,
    radius_m: float = RADIUS_M,
) -> tuple[int, float, FloatArray]:
    """Parecido entre compósitos cercanos de sondajes distintos.

    Args:
        points: este, norte y cota de cada compósito (m).
        holes: número de sondaje.
        rock: código de roca.
        ranks: rango de cada elemento, de 0 a 1 `(n, elementos)`; NaN sin dato.
        radius_m: distancia máxima entre los dos (m).

    Returns:
        Pares de sondajes que se acercan, fracción con la misma roca y diferencia media de rango por
        elemento (menor = más parecidos). Cada par de sondajes pesa igual.
    """
    from scipy.spatial import KDTree

    i, j = KDTree(points).query_pairs(radius_m, output_type="ndarray").T
    other = holes[i] != holes[j]
    i, j = i[other], j[other]
    low, high = np.minimum(holes[i], holes[j]), np.maximum(holes[i], holes[j])
    frame = pd.DataFrame(np.abs(ranks[i] - ranks[j]))
    frame["rock"] = rock[i] == rock[j]
    by_pair = frame.groupby([low, high]).mean()
    if by_pair.empty:
        return 0, float("nan"), np.full(ranks.shape[1], np.nan)
    means = by_pair.mean()
    return len(by_pair), float(means.pop("rock")), means.to_numpy(dtype=np.float64)


def compare_orientations(
    composites: pd.DataFrame, collars: pd.DataFrame, step_deg: float = 45.0
) -> pd.DataFrame:
    """Parecido con cada orientación de los desplazamientos.

    Args:
        composites: `hole_id`, `domain`, `x_mid`, `y_mid`, `z_mid` y `ELEMENTS`.
        collars: `hole_id`, `x`, `y` y `coord_quality`; solo se usan los `ok`.
        step_deg: paso de los giros (°).

    Returns:
        Una fila por orientación: `mirror`, `angle_deg`, `pairs`, `same_rock` y la diferencia de
        rango de cada elemento. La vigente es `mirror = False` y `angle_deg = 0`.
    """
    good = collars[collars["coord_quality"] == "ok"].set_index("hole_id")
    data = composites[composites["hole_id"].isin(good.index)]
    mouth = good.loc[data["hole_id"], ["x", "y"]].to_numpy(dtype=np.float64)
    offsets = data[["x_mid", "y_mid"]].to_numpy(dtype=np.float64) - mouth
    height = data["z_mid"].to_numpy(dtype=np.float64)
    holes, rock = (pd.factorize(data[c])[0].astype(np.int64) for c in ("hole_id", "domain"))
    ranks = data[list(ELEMENTS)].rank(pct=True).to_numpy(dtype=np.float64)
    rows = []
    for mirror in (False, True):
        for angle in np.arange(0.0, 360.0, step_deg):
            points = np.column_stack([mouth + rotated(offsets, float(angle), mirror), height])
            pairs, same, gaps = neighbour_agreement(points, holes, rock, ranks)
            rows.append((mirror, float(angle), pairs, same, *gaps))
    return pd.DataFrame(rows, columns=["mirror", "angle_deg", "pairs", "same_rock", *ELEMENTS])


def main(argv: Sequence[str] | None = None) -> int:
    """Compara las orientaciones con los datos del proyecto.

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        0 si la orientación vigente es la que mejor calza en oro; 1 si no, o si faltan datos.
    """
    parser = argparse.ArgumentParser(description="Comprueba la orientación de los ejes")
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root = args.root if args.root is not None else find_project_root(Path.cwd())
    paths = load_project_config(root / "configs" / "project.yaml").paths
    config = load_composites_config(root / "configs" / "composites.yaml")
    table = f"{config.table_name(config.default_length_m)}.parquet"
    files = paths.resolve("gold", root) / table, paths.resolve("silver", root) / "collar.parquet"
    missing = [str(f) for f in files if not f.is_file()]
    if missing:
        print(f"faltan {missing}: corre antes `make composites`", file=sys.stderr)
        return 1
    found = compare_orientations(pd.read_parquet(files[0]), pd.read_parquet(files[1]))
    print(found.sort_values(ELEMENTS[0]).round(4).to_string(index=False))
    best = found.iloc[int(found[ELEMENTS[0]].argmin())]
    return int(bool(best["mirror"]) or best["angle_deg"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
