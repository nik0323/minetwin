"""Pruebas de las celdas madre del modelo de bloques (`minetwin.block_model.cells`)."""

import numpy as np
import pandas as pd
import pytest

from minetwin.block_model.cells import parent_cells, simulate_cells

FACTOR = (2, 2, 4)


def blocks() -> pd.DataFrame:
    """Dos celdas de 2 × 2 × 4 bloques: una rica (A) y una pobre (B), con un bloque sin estimar."""
    rows = []
    for cell, (domain, grade) in enumerate((("A", 2000.0), ("B", 100.0))):
        for di in range(2):
            for dj in range(2):
                for dk in range(4):
                    i, j, k = 2 * cell + di, dj, dk
                    rows.append((i, j, k, 10.0 * i, 10.0 * j, 5.0 * k, domain, grade))
    frame = pd.DataFrame(rows, columns=["i", "j", "k", "x", "y", "z", "domain", "au_ppb_ok"])
    frame.loc[0, "au_ppb_ok"] = np.nan
    frame.loc[1, "au_ppb_ok"] = 1000.0
    category = np.where(frame["domain"] == "A", "Indicado", "Inferido").astype(object)
    category[:3] = "Medido"  # minoría dentro de la celda A
    return frame.assign(category=category)


def test_parent_cells_average_the_estimated_blocks() -> None:
    cells = parent_cells(blocks(), FACTOR)
    assert list(cells.columns) == ["x", "y", "z", "domain", "blocks", "ok", "category"]
    assert len(cells) == 2
    a = cells[cells["domain"] == "A"].iloc[0]
    assert a["blocks"] == 15  # uno sin estimar
    assert a["ok"] == pytest.approx((14 * 2000.0 + 1000.0) / 15 / 1000)
    assert a["x"] == pytest.approx(5.0)
    assert a["z"] == pytest.approx(7.5)


def test_parent_cells_take_the_most_frequent_category() -> None:
    cells = parent_cells(blocks(), FACTOR).set_index("domain")
    assert cells["category"].to_dict() == {"A": "Indicado", "B": "Inferido"}


def test_a_cell_takes_its_range_from_its_own_grade_in_each_realization() -> None:
    frame = blocks()
    # Bloques opuestos: cada uno varía entre 0 y 2 g/t, pero la celda siempre promedia 1 g/t.
    high = np.arange(len(frame)) % 2 == 0
    simulated = np.where(high[:, None] == (np.arange(10) % 2 == 0), 2000.0, 0.0).astype(np.float32)
    frame.loc[0, "au_ppb_ok"] = 1000.0
    shuffled = frame.sample(frac=1, random_state=3)
    cells = simulate_cells(
        parent_cells(shuffled, FACTOR), shuffled, simulated[shuffled.index], FACTOR, 0.5
    )
    assert cells["sgs_p10"].to_numpy() == pytest.approx([1.0, 1.0])
    assert cells["sgs_p90"].to_numpy() == pytest.approx([1.0, 1.0])
    assert cells["sgs_prob"].to_numpy() == pytest.approx([1.0, 1.0])
    with pytest.raises(ValueError, match="no corresponden"):
        simulate_cells(cells.iloc[:1], shuffled, simulated, FACTOR, 0.5)


def test_a_cell_with_a_block_that_was_not_simulated_has_no_range() -> None:
    frame = blocks()
    simulated = np.ones((len(frame), 4), dtype=np.float32)
    simulated[5] = np.nan
    cells = simulate_cells(parent_cells(frame, FACTOR), frame, simulated, FACTOR, 0.5)
    assert cells["sgs_p50"].isna().tolist() == [True, False]
    assert cells["sgs_prob"].isna().tolist() == [True, False]


def test_without_estimated_blocks_there_are_no_simulated_cells() -> None:
    frame = blocks().assign(au_ppb_ok=np.nan)
    empty = parent_cells(frame, FACTOR)
    simulated = np.full((len(frame), 4), np.nan, dtype=np.float32)
    assert list(simulate_cells(empty, frame, simulated, FACTOR, 0.5).columns)[-1] == "sgs_prob"
    assert simulate_cells(empty, frame, simulated, FACTOR, 0.5).empty
