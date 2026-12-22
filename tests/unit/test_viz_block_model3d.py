"""Pruebas de la capa 3D del modelo de bloques (`minetwin.viz.block_model3d`)."""

import numpy as np
import pandas as pd
import pytest

from minetwin.viz.block_model3d import block_trace, parent_cells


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
    return frame


def test_parent_cells_average_the_estimated_blocks() -> None:
    cells = parent_cells(blocks(), (2, 2, 4))
    assert list(cells.columns) == ["x", "y", "z", "domain", "au_gpt", "blocks"]
    assert len(cells) == 2
    a = cells[cells["domain"] == "A"].iloc[0]
    assert a["blocks"] == 15  # uno sin estimar
    assert a["au_gpt"] == pytest.approx((14 * 2000.0 + 1000.0) / 15 / 1000)
    assert a["x"] == pytest.approx(5.0)
    assert a["z"] == pytest.approx(7.5)


def test_block_trace_keeps_cells_at_or_above_the_cutoff() -> None:
    cells = parent_cells(blocks(), (2, 2, 4))
    trace = block_trace(cells, cutoff_gpt=0.5)
    assert trace.type == "scatter3d"
    assert len(trace.x) == 1
    assert trace.marker.symbol == "square"
    assert "≥ 0.5 g/t" in trace.name
    none = block_trace(cells, cutoff_gpt=50.0)
    assert len(none.x) == 0
