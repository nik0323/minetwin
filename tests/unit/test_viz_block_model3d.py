"""Pruebas de la capa 3D del modelo de bloques (`minetwin.viz.block_model3d`)."""

import numpy as np
import pandas as pd
import pytest

from minetwin.viz.block_model3d import (
    BLOCK_LAYERS,
    available_block_layers,
    block_traces,
    parent_cells,
    simulate_cells,
)
from minetwin.viz.theme import CATEGORY_COLORS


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


def full_blocks() -> pd.DataFrame:
    """Los mismos bloques con las propiedades de la SGS y la categoría."""
    frame = blocks()
    grade = frame["au_ppb_ok"]
    category = np.where(frame["domain"] == "A", "Indicado", "Inferido").astype(object)
    category[:3] = "Medido"  # minoría dentro de la celda A
    return frame.assign(
        sgs_p10=grade * 0.5,
        sgs_p50=grade * 0.9,
        sgs_p90=grade * 2,
        sgs_prob_above_cutoff=np.where(frame["domain"] == "A", 0.8, 0.1),
        category=category,
        recovery=np.where(frame["domain"] == "A", 0.8, 0.92),
    )


def test_parent_cells_average_the_estimated_blocks() -> None:
    cells = parent_cells(blocks(), (2, 2, 4))
    assert list(cells.columns) == ["x", "y", "z", "domain", "blocks", "ok"]
    assert len(cells) == 2
    a = cells[cells["domain"] == "A"].iloc[0]
    assert a["blocks"] == 15  # uno sin estimar
    assert a["ok"] == pytest.approx((14 * 2000.0 + 1000.0) / 15 / 1000)
    assert a["x"] == pytest.approx(5.0)
    assert a["z"] == pytest.approx(7.5)


def test_layers_follow_the_available_columns() -> None:
    assert available_block_layers(blocks()) == ["ok"]
    assert available_block_layers(full_blocks()) == list(BLOCK_LAYERS)


def test_parent_cells_carry_uncertainty_and_the_most_frequent_category() -> None:
    cells = parent_cells(full_blocks(), (2, 2, 4)).set_index("domain")
    assert cells.loc["A", "category"] == "Indicado"
    assert cells.loc["B", "category"] == "Inferido"
    assert cells.loc["A", "sgs_prob"] == pytest.approx(0.8)
    np.testing.assert_allclose(cells["sgs_p10"], cells["ok"] * 0.5)
    np.testing.assert_allclose(cells["sgs_p90"], cells["ok"] * 2)


def test_grade_traces_keep_cells_at_or_above_the_threshold() -> None:
    cells = parent_cells(full_blocks(), (2, 2, 4))
    (trace,) = block_traces(cells, "ok", 0.5)
    assert trace.type == "scatter3d"
    assert len(trace.x) == 1
    assert trace.marker.symbol == "square"
    assert trace.name == "Bloques OK ≥ 0.5 g/t"
    assert "P90 %{customdata[4]:.2f}" in trace.hovertemplate
    assert len(trace.customdata[0]) == 8
    (p10,) = block_traces(cells, "sgs_p10", 1.5)
    assert p10.name == "Bloques P10 ≥ 1.5 g/t"
    assert len(p10.x) == 0  # el P10 de la celda rica es ~1 g/t
    assert len(block_traces(cells, "sgs_p90", 1.5)[0].x) == 1


def test_probability_and_category_traces() -> None:
    cells = parent_cells(full_blocks(), (2, 2, 4))
    (prob,) = block_traces(cells, "sgs_prob", 0.5)
    assert len(prob.x) == 1
    assert "50 %" in prob.name
    assert prob.marker.cmax == 1.0
    everything = block_traces(cells, "category", 0.0)
    assert [t.marker.color for t in everything] == [
        CATEGORY_COLORS["Indicado"],
        CATEGORY_COLORS["Inferido"],
    ]
    assert len(block_traces(cells, "category", 0.5)) == 1


def test_hover_only_mentions_available_properties() -> None:
    (trace,) = block_traces(parent_cells(blocks(), (2, 2, 4)), "ok", 0.0)
    assert "P10" not in trace.hovertemplate
    assert len(trace.customdata[0]) == 2


def test_recovery_layer_is_filtered_by_grade_and_not_rescaled() -> None:
    cells = parent_cells(full_blocks(), (2, 2, 4))
    (trace,) = block_traces(cells, "recovery", 0.5)
    assert trace.name == "Recuperación de Au: 80 % (oscuro) a 92 % (claro), OK ≥ 0.5 g/t"
    assert list(trace.marker.color) == pytest.approx([0.8])  # B queda bajo la ley mínima
    assert trace.marker.cmin < trace.marker.cmax
    assert "Recuperación" in trace.hovertemplate
    unknown = block_traces(cells.assign(recovery=np.nan), "recovery", 0.5)  # tabla de otro modelo
    assert unknown[0].marker.cmin < unknown[0].marker.cmax


def test_a_cell_takes_its_range_from_its_own_grade_in_each_realization() -> None:
    frame = full_blocks()
    # Bloques opuestos: cada uno varía entre 0 y 2 g/t, pero la celda siempre promedia 1 g/t.
    high = np.arange(len(frame)) % 2 == 0
    simulated = np.where(high[:, None] == (np.arange(10) % 2 == 0), 2000.0, 0.0).astype(np.float32)
    frame.loc[0, "au_ppb_ok"] = 1000.0
    shuffled = frame.sample(frac=1, random_state=3)
    cells = simulate_cells(
        parent_cells(shuffled, (2, 2, 4)), shuffled, simulated[shuffled.index], (2, 2, 4), 0.5
    )
    assert cells["sgs_p10"].to_numpy() == pytest.approx([1.0, 1.0])
    assert cells["sgs_p90"].to_numpy() == pytest.approx([1.0, 1.0])
    assert cells["sgs_prob"].to_numpy() == pytest.approx([1.0, 1.0])
    with pytest.raises(ValueError, match="no corresponden"):
        simulate_cells(cells.iloc[:1], shuffled, simulated, (2, 2, 4), 0.5)


def test_a_cell_with_a_block_that_was_not_simulated_has_no_range() -> None:
    frame = full_blocks()
    simulated = np.ones((len(frame), 4), dtype=np.float32)
    simulated[5] = np.nan
    cells = simulate_cells(parent_cells(frame, (2, 2, 4)), frame, simulated, (2, 2, 4), 0.5)
    assert cells["sgs_p50"].isna().tolist() == [True, False]
    assert cells["sgs_prob"].isna().tolist() == [True, False]


def test_without_estimated_blocks_there_are_no_simulated_cells() -> None:
    frame = full_blocks().assign(au_ppb_ok=np.nan)
    empty = parent_cells(frame, (2, 2, 4))
    simulated = np.full((len(frame), 4), np.nan, dtype=np.float32)
    assert simulate_cells(empty, frame, simulated, (2, 2, 4), 0.5).empty
