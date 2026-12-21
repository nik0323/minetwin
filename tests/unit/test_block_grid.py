import numpy as np
import pandas as pd
import pytest

from minetwin.block_model.grid import BLOCK_COLUMNS, blocks_from_cells


def cells() -> pd.DataFrame:
    origin = np.array([100.0, 200.0, 1000.0])
    index = np.array([[0, 0, 0], [1, 0, 0], [3, 2, 1]])
    frame = pd.DataFrame(index, columns=["ix", "iy", "iz"])
    frame[["x", "y", "z"]] = origin + 20.0 * index
    frame["domain"] = ["A", "A", "B"]
    return frame


def test_each_cell_is_split_into_blocks_of_its_domain() -> None:
    grid, blocks = blocks_from_cells(cells(), 20.0, (10.0, 10.0, 5.0))
    assert list(blocks.columns) == list(BLOCK_COLUMNS)
    assert len(blocks) == 3 * 2 * 2 * 4
    assert (blocks["domain"].value_counts() == pd.Series({"A": 32, "B": 16})).all()
    np.testing.assert_allclose(grid.block_size_m, [10.0, 10.0, 5.0])
    np.testing.assert_allclose(grid.origin, [95.0, 195.0, 992.5])
    assert grid.shape == (8, 6, 8)
    # Centros = origen + índice × tamaño, dentro de la celda madre.
    expected = grid.origin + blocks[["i", "j", "k"]].to_numpy() * grid.block_size_m
    np.testing.assert_allclose(blocks[["x", "y", "z"]].to_numpy(), expected)
    last = blocks[blocks["domain"] == "B"]
    assert last["x"].between(150.0, 170.0).all()
    assert last["z"].between(1010.0, 1030.0).all()
    assert not blocks.duplicated(["i", "j", "k"]).any()
    # El volumen de los bloques es el de las celdas.
    assert len(blocks) * 10 * 10 * 5 == 3 * 20.0**3


def test_block_size_must_divide_the_cell() -> None:
    with pytest.raises(ValueError, match="divid"):
        blocks_from_cells(cells(), 20.0, (15.0, 10.0, 5.0))


def test_no_cells_gives_no_blocks() -> None:
    grid, blocks = blocks_from_cells(cells().iloc[:0], 20.0, (10.0, 10.0, 5.0))
    assert blocks.empty
    assert list(blocks.columns) == list(BLOCK_COLUMNS)
    assert grid.shape == (0, 0, 0)
