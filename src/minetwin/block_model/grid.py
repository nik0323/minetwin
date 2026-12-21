"""Grilla regular de bloques a partir de la partición en celdas de los sólidos (tarea 4.2).

Cada celda de la grilla de los sólidos (`domain_cells`, 3.2) se divide en bloques iguales que
heredan su dominio: el volumen por dominio del modelo de bloques es el de los sólidos.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]

BLOCK_COLUMNS: Final = ("i", "j", "k", "x", "y", "z", "domain")
"""Columnas de los bloques: índices en x, y, z, centro (m, m, msnm) y dominio."""


@dataclass(frozen=True)
class BlockGrid:
    """Grilla regular de bloques.

    Attributes:
        origin: centro del bloque `(0, 0, 0)` (m, m, msnm).
        block_size_m: tamaño del bloque en x, y, z (m).
        shape: bloques en x, y, z (cubre las celdas modeladas, desde el índice 0).
    """

    origin: FloatArray
    block_size_m: FloatArray
    shape: tuple[int, int, int]


def blocks_from_cells(
    cells: pd.DataFrame, cell_m: float, block_size_m: Sequence[float]
) -> tuple[BlockGrid, pd.DataFrame]:
    """Divide las celdas de la partición en bloques.

    Args:
        cells: `domain_cells` (`ix`, `iy`, `iz`, `x`, `y`, `z` del centro en m y `domain`).
        cell_m: lado de la celda (m, `configs/solids.yaml`).
        block_size_m: tamaño del bloque en x, y, z (m); debe dividir `cell_m`.

    Returns:
        `(grilla, bloques)`; los bloques con `BLOCK_COLUMNS`, ordenados por celda.

    Raises:
        ValueError: si un tamaño de bloque no divide la celda.
    """
    size = np.asarray(block_size_m, dtype=np.float64)
    ratio = cell_m / size
    split = np.rint(ratio).astype(np.int64)
    if np.any(np.abs(ratio - split) > 1e-9) or np.any(split < 1):
        raise ValueError(f"el bloque {tuple(size)} m debe dividir la celda de {cell_m:g} m")
    if cells.empty:
        empty = pd.DataFrame(columns=list(BLOCK_COLUMNS))
        return BlockGrid(np.zeros(3), size, (0, 0, 0)), empty
    index = cells[["ix", "iy", "iz"]].to_numpy(dtype=np.int64)
    centres = cells[["x", "y", "z"]].to_numpy(dtype=np.float64)
    first_cell = centres[0] - cell_m * index[0]
    origin = first_cell - cell_m / 2 + size / 2
    sub = np.stack(np.meshgrid(*(np.arange(n) for n in split), indexing="ij"), axis=-1).reshape(
        -1, 3
    )
    ijk = (index[:, None, :] * split + sub[None, :, :]).reshape(-1, 3)
    shape_arr = (index.max(axis=0) + 1) * split
    blocks = pd.DataFrame(ijk, columns=["i", "j", "k"])
    blocks[["x", "y", "z"]] = origin + ijk * size
    blocks["domain"] = np.repeat(cells["domain"].to_numpy(dtype=object), len(sub))
    shape = (int(shape_arr[0]), int(shape_arr[1]), int(shape_arr[2]))
    return BlockGrid(origin, size, shape), blocks
