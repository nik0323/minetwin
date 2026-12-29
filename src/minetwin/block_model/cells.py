"""Celdas madre del modelo de bloques: lo que dibuja la web en 3D (tareas 4.5 y 9.7).

Cada celda agrupa los bloques estimados de una celda de los sólidos (20 m). Unidades: coordenadas
en m, leyes de entrada en ppb y de salida en g/t.
"""

from collections.abc import Sequence

import numpy as np
import pandas as pd
from numpy.typing import NDArray


def _grade_column(blocks: pd.DataFrame) -> str:
    return next(str(c) for c in blocks.columns if str(c).endswith("_ok"))


def parent_cells(blocks: pd.DataFrame, factor: Sequence[int]) -> pd.DataFrame:
    """Agrupa los bloques estimados en celdas madre.

    Args:
        blocks: bloques con `i`, `j`, `k`, `x`, `y`, `z` (m), `domain`, `category` y la ley del
            kriging en la columna `*_ok` (ppb).
        factor: bloques por celda en i, j, k (p. ej. `(2, 2, 4)` para celdas de 20 m).

    Returns:
        Por celda con algún bloque estimado: centro (`x`, `y`, `z`; media de todos sus bloques),
        `domain`, `blocks` (estimados), `ok` (ley media, g/t) y la `category` más frecuente.
    """
    grade = _grade_column(blocks)
    fi, fj, fk = (int(f) for f in factor)
    keyed = blocks.assign(_ci=blocks["i"] // fi, _cj=blocks["j"] // fj, _ck=blocks["k"] // fk)
    keys = ["_ci", "_cj", "_ck"]
    # Centro con todos los bloques de la celda (la grilla es regular); valores con los estimados.
    cells = keyed.groupby(keys).agg(
        x=("x", "mean"), y=("y", "mean"), z=("z", "mean"), domain=("domain", "first")
    )
    done = keyed[keyed[grade].notna()]
    grouped = done.groupby(keys)
    cells = cells.join(grouped.size().rename("blocks"), how="inner")
    cells["ok"] = grouped[grade].mean() / 1000.0
    counts = done.groupby([*keys, "category"]).size().rename("n").reset_index()
    top = counts.sort_values("n", kind="stable").drop_duplicates(keys, keep="last")
    return cells.join(top.set_index(keys)["category"]).reset_index(drop=True)


def simulate_cells(
    cells: pd.DataFrame,
    blocks: pd.DataFrame,
    realizations: NDArray[np.float32],
    factor: Sequence[int],
    cutoff_gpt: float,
) -> pd.DataFrame:
    """Rango y probabilidad de cada celda, con la ley de la celda en cada realización.

    Promediar los P10 de los bloques exagera el rango: los bloques altos y bajos de una misma
    realización se compensan. Aquí se promedia primero la celda y después se toman los percentiles.

    Args:
        cells: salida de `parent_cells` con los mismos `blocks` y `factor`.
        blocks: los de `parent_cells`.
        realizations: ley simulada `(bloques, realizaciones)` en ppb, alineada con `blocks`.
        factor: bloques por celda en i, j, k.
        cutoff_gpt: ley de corte (g/t).

    Returns:
        `cells` con `sgs_p10`, `sgs_p50`, `sgs_p90` (g/t) y `sgs_prob` (0-1) de la celda; NaN donde
        algún bloque estimado no se simuló.

    Raises:
        ValueError: si las celdas no son las de esos bloques.
    """
    grade = _grade_column(blocks)
    done = blocks[grade].notna().to_numpy()
    index = blocks.loc[done, ["i", "j", "k"]].to_numpy(np.int64) // np.array(factor)
    # Orden por i, j, k: el mismo de `parent_cells`.
    _, inverse, count = np.unique(index, axis=0, return_inverse=True, return_counts=True)
    if len(count) != len(cells) or not np.array_equal(count, cells["blocks"].to_numpy()):
        raise ValueError("las celdas no corresponden a esos bloques")
    if cells.empty:
        return cells.assign(sgs_p10=np.nan, sgs_p50=np.nan, sgs_p90=np.nan, sgs_prob=np.nan)
    order = np.argsort(inverse, kind="stable")
    starts = np.concatenate([[0], np.cumsum(count)[:-1]])
    values = realizations[done][order].astype(np.float64)
    means = np.add.reduceat(values, starts, axis=0) / count[:, None] / 1000.0
    p10, p50, p90 = np.percentile(means, [10, 50, 90], axis=1)
    above = np.where(np.isnan(p50), np.nan, (means >= cutoff_gpt).mean(axis=1))
    return cells.assign(sgs_p10=p10, sgs_p50=p50, sgs_p90=p90, sgs_prob=above)
