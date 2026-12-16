"""Estadística univariada ponderada por largo y censurados (tarea 2.4, PLAN M3)."""

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from minetwin.geostats.stats import (
    QUANTILES,
    impute_censored,
    weighted_quantile,
    weighted_stats,
)


def test_weighted_quantile_equal_weights_median() -> None:
    assert weighted_quantile(np.array([1.0, 2.0, 3.0, 4.0]), np.ones(4), 0.5) == pytest.approx(2.5)


def test_weighted_quantile_uses_weight_midpoints() -> None:
    # Puntos medios de la distribución acumulada: 0.125 y 0.625 → P50 = 7.5.
    values, weights = np.array([10.0, 0.0]), np.array([3.0, 1.0])
    assert weighted_quantile(values, weights, 0.5) == pytest.approx(7.5)


def test_weighted_quantile_clamps_to_extremes() -> None:
    values, weights = np.array([0.0, 10.0]), np.array([1.0, 1.0])
    assert weighted_quantile(values, weights, 0.0) == 0.0
    assert weighted_quantile(values, weights, 1.0) == 10.0


def test_weighted_quantile_rejects_bad_q() -> None:
    with pytest.raises(ValueError, match="q"):
        weighted_quantile(np.array([1.0]), np.array([1.0]), 1.5)


@given(
    st.lists(st.floats(0, 1e4), min_size=1, max_size=30),
    st.floats(0, 1),
    st.floats(0, 1),
)
def test_weighted_quantile_is_monotonic(values: list[float], q1: float, q2: float) -> None:
    v = np.array(values)
    w = np.linspace(0.5, 2.0, len(v))
    lo, hi = sorted((q1, q2))
    assert weighted_quantile(v, w, lo) <= weighted_quantile(v, w, hi) + 1e-9


def test_weighted_stats_values() -> None:
    stats = weighted_stats(np.array([1.0, 3.0]), np.array([1.0, 3.0]))
    assert stats.n == 2
    assert stats.total_weight == pytest.approx(4.0)
    assert stats.mean == pytest.approx(2.5)  # (1·1 + 3·3) / 4
    assert stats.std == pytest.approx(np.sqrt((1 * 1.5**2 + 3 * 0.5**2) / 4))
    assert stats.cv == pytest.approx(stats.std / stats.mean)
    assert (stats.minimum, stats.maximum) == (1.0, 3.0)
    assert set(stats.quantiles) == set(QUANTILES)


def test_weighted_stats_ignores_nan_values_and_their_weights() -> None:
    stats = weighted_stats(np.array([1.0, np.nan, 3.0]), np.array([1.0, 100.0, 1.0]))
    assert stats.n == 2
    assert stats.total_weight == pytest.approx(2.0)
    assert stats.mean == pytest.approx(2.0)


def test_weighted_stats_zero_mean_has_nan_cv() -> None:
    assert np.isnan(weighted_stats(np.zeros(3), np.ones(3)).cv)


def test_weighted_stats_rejects_empty() -> None:
    with pytest.raises(ValueError, match="sin datos"):
        weighted_stats(np.array([np.nan]), np.array([1.0]))


def test_weighted_stats_rejects_negative_weights() -> None:
    with pytest.raises(ValueError, match="pesos"):
        weighted_stats(np.array([1.0, 2.0]), np.array([1.0, -1.0]))


def test_impute_censored_uses_factor_times_detection_limit() -> None:
    # En silver, una censurada puede venir como DL (5) o ya imputada (2.5, 2.0):
    # siempre factor · DL.
    values = np.array([5.0, 120.0, 2.5, 2.0, np.nan])
    below = np.array([True, False, True, True, False])
    out = impute_censored(values, below, factor=0.5, detection_limit=5.0)
    np.testing.assert_allclose(out, [2.5, 120.0, 2.5, 2.5, np.nan])
    assert values[0] == 5.0  # no modifica la entrada


def test_impute_censored_rejects_bad_factor() -> None:
    with pytest.raises(ValueError, match="factor"):
        impute_censored(np.array([1.0]), np.array([True]), factor=1.5, detection_limit=5.0)
    with pytest.raises(ValueError, match="detection_limit"):
        impute_censored(np.array([1.0]), np.array([True]), factor=0.5, detection_limit=0.0)


def test_weighted_stats_rejects_mismatched_lengths() -> None:
    with pytest.raises(ValueError, match="largo"):
        weighted_stats(np.array([1.0, 2.0]), np.array([1.0]))
