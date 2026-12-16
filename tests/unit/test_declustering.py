"""Desagrupamiento por celdas (tarea 2.4, PLAN M3)."""

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from minetwin.geostats.declustering import (
    cell_declustering_weights,
    declustering_curve,
    optimal_cell_size,
)

CLUSTER = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [2.0, 0.0, 0.0], [50.0, 0.0, 0.0]])


def test_clustered_samples_share_their_cell_weight() -> None:
    w = cell_declustering_weights(CLUSTER, np.ones(4), cell_size=10.0, n_offsets=1)
    np.testing.assert_allclose(w, [2 / 3, 2 / 3, 2 / 3, 2.0])


def test_weights_sum_to_total_length() -> None:
    lengths = np.array([1.0, 2.0, 0.5, 1.5])
    w = cell_declustering_weights(CLUSTER, lengths, cell_size=10.0, n_offsets=4)
    assert w.sum() == pytest.approx(lengths.sum())


def test_tiny_cells_reduce_to_length_weighting() -> None:
    lengths = np.array([1.0, 2.0, 0.5, 1.5])
    w = cell_declustering_weights(CLUSTER, lengths, cell_size=0.01, n_offsets=3)
    np.testing.assert_allclose(w, lengths)


def test_single_cell_reduces_to_length_weighting() -> None:
    lengths = np.array([1.0, 2.0, 0.5, 1.5])
    w = cell_declustering_weights(CLUSTER, lengths, cell_size=1e6, n_offsets=1)
    np.testing.assert_allclose(w, lengths)


def test_anisotropy_shrinks_vertical_cells() -> None:
    pts = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 3.0], [100.0, 0.0, 0.0]])
    iso = cell_declustering_weights(pts, np.ones(3), cell_size=10.0, n_offsets=1)
    flat = cell_declustering_weights(pts, np.ones(3), cell_size=10.0, n_offsets=1, anisotropy_z=0.2)
    np.testing.assert_allclose(iso, [0.75, 0.75, 1.5])  # dos en la misma celda
    np.testing.assert_allclose(flat, [1.0, 1.0, 1.0])  # celdas de 2 m en Z: separados


def test_rejects_bad_parameters() -> None:
    with pytest.raises(ValueError, match="cell_size"):
        cell_declustering_weights(CLUSTER, np.ones(4), cell_size=0.0)
    with pytest.raises(ValueError, match="n_offsets"):
        cell_declustering_weights(CLUSTER, np.ones(4), cell_size=1.0, n_offsets=0)
    with pytest.raises(ValueError, match="coords"):
        cell_declustering_weights(CLUSTER[:, :2], np.ones(4), cell_size=1.0)


@settings(max_examples=50)
@given(
    st.lists(
        st.tuples(st.floats(0, 500), st.floats(0, 500), st.floats(0, 100)), min_size=1, max_size=25
    ),
    st.floats(1.0, 300.0),
    st.integers(1, 5),
)
def test_weights_are_positive_and_conserve_length(
    points: list[tuple[float, float, float]], cell: float, offsets: int
) -> None:
    coords = np.array(points)
    lengths = np.linspace(0.5, 2.0, len(points))
    w = cell_declustering_weights(coords, lengths, cell_size=cell, n_offsets=offsets)
    assert np.all(w > 0)
    assert w.sum() == pytest.approx(lengths.sum())


def test_curve_and_optimal_size_for_preferential_sampling() -> None:
    # Muchas muestras de alta ley agrupadas y pocas de baja ley dispersas.
    rng = np.random.default_rng(7)
    cluster = rng.uniform(0, 5, size=(30, 3))
    sparse = np.column_stack([np.linspace(100, 900, 10), np.zeros(10), np.zeros(10)])
    coords = np.vstack([cluster, sparse])
    values = np.r_[np.full(30, 10.0), np.full(10, 1.0)]
    curve = declustering_curve(
        coords, np.ones(40), values, cell_sizes=[0.01, 20.0, 50.0, 1e6], n_offsets=2
    )
    assert list(curve.columns) == ["cell_size_m", "declustered_mean"]
    naive = values.mean()
    assert curve["declustered_mean"].iloc[0] == pytest.approx(naive)
    assert curve["declustered_mean"].iloc[-1] == pytest.approx(naive)
    assert curve["declustered_mean"].min() < naive
    assert optimal_cell_size(curve) in {20.0, 50.0}


def test_optimal_cell_size_prefers_smallest_on_ties() -> None:
    import pandas as pd

    curve = pd.DataFrame({"cell_size_m": [10.0, 20.0, 30.0], "declustered_mean": [2.0, 1.0, 1.0]})
    assert optimal_cell_size(curve) == 20.0
