"""Pruebas del kriging de indicadores (`minetwin.geostats.indicator`)."""

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from minetwin.geostats.indicator import (
    class_means,
    correct_order,
    declustered_cdf,
    etype,
    ik_cutoffs,
    indicators,
    median_cutoff_index,
    prob_above,
    weighted_quantile,
)

PROBS = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)


def test_weighted_quantile_with_equal_weights_matches_the_midpoint_rule() -> None:
    values = np.arange(1.0, 11.0)
    q = weighted_quantile(values, np.ones(10), np.array([0.05, 0.5, 0.95]))
    np.testing.assert_allclose(q, [1.0, 5.5, 10.0])
    # Un peso grande arrastra el cuantil hacia su valor.
    heavy = weighted_quantile(values, np.r_[np.ones(9), 100.0], np.array([0.5]))
    assert heavy[0] > 9.5


def test_cutoffs_are_declustered_deciles_without_ties() -> None:
    values = np.linspace(0.0, 100.0, 1001)
    cutoffs = ik_cutoffs(values, np.ones_like(values), PROBS, tie_fraction=0.1)
    np.testing.assert_allclose(cutoffs, np.arange(10.0, 100.0, 10.0), atol=0.2)


def test_cutoffs_start_at_the_tied_minimum_and_spread_over_the_rest() -> None:
    # 60 % en el límite de detección (5) y el resto entre 10 y 100.
    values = np.r_[np.full(600, 5.0), np.linspace(10.0, 100.0, 400)]
    cutoffs = ik_cutoffs(values, np.ones_like(values), PROBS, tie_fraction=0.1)
    assert cutoffs[0] == 5.0
    assert len(cutoffs) == 9
    assert np.all(np.diff(cutoffs) > 0)
    assert cutoffs[1] > 10.0
    # Sin tratar los empates, los cortes se amontonan justo sobre el mínimo.
    plain = ik_cutoffs(values, np.ones_like(values), PROBS, tie_fraction=0.99)
    assert plain[2] < cutoffs[2]


def test_cutoffs_are_separated_by_the_minimum_gap() -> None:
    # Promedios de muestras en el límite de detección: 2.50, 2.501, 2.51… cuentan como empate.
    rng = np.random.default_rng(0)
    near_dl = 2.5 + rng.uniform(0, 0.05, 600)
    values = np.r_[near_dl, np.linspace(10.0, 100.0, 400)]
    cutoffs = ik_cutoffs(values, np.ones_like(values), PROBS, tie_fraction=0.1, min_gap=0.05)
    assert cutoffs[0] < 2.51
    assert np.all(cutoffs[1:] / cutoffs[:-1] > 1.05)
    assert cutoffs[1] >= 10.0  # el segundo corte ya sale de la parte no empatada
    loose = ik_cutoffs(values, np.ones_like(values), PROBS, tie_fraction=0.1)
    assert loose[1] < 2.6  # sin separación, el mínimo exacto no se lleva todo el empate


def test_cutoffs_skip_repeated_values_and_never_use_the_maximum() -> None:
    # Leyes redondeadas: solo 6 valores distintos, muy repetidos.
    values = np.repeat([1.0, 2.0, 3.0, 5.0, 8.0, 13.0], [50, 30, 10, 5, 3, 2])
    cutoffs = ik_cutoffs(values, np.ones_like(values), PROBS, tie_fraction=0.9)
    assert np.all(np.diff(cutoffs) > 0)
    assert 13.0 not in cutoffs
    np.testing.assert_allclose(cutoffs, [1.0, 2.0, 3.0, 5.0, 8.0])


def test_indicators_and_declustered_cdf() -> None:
    values = np.array([1.0, 2.0, 3.0, 4.0])
    ind = indicators(values, np.array([1.5, 3.0]))
    np.testing.assert_array_equal(ind, [[1, 1], [0, 1], [0, 1], [0, 0]])
    cdf = declustered_cdf(values, np.array([1.0, 1.0, 1.0, 5.0]), np.array([1.5, 3.0]))
    np.testing.assert_allclose(cdf, [1 / 8, 3 / 8])
    assert median_cutoff_index(np.array([0.2, 0.45, 0.7])) == 1


def test_correct_order_clips_and_averages_up_and_down_passes() -> None:
    raw = np.array([[0.2, 0.5, 0.8], [0.4, 0.3, 1.2], [-0.1, 0.6, 0.5]])
    fixed, changed = correct_order(raw)
    np.testing.assert_allclose(fixed[0], raw[0])
    np.testing.assert_allclose(fixed[1], [0.35, 0.35, 1.0])
    np.testing.assert_allclose(fixed[2], [0.0, 0.55, 0.55])
    np.testing.assert_array_equal(changed, [False, True, True])
    nan = correct_order(np.full((1, 3), np.nan))[0]
    assert np.isnan(nan).all()


@settings(max_examples=60, deadline=None)
@given(arrays(np.float64, (5, 6), elements=st.floats(-0.5, 1.5)))
def test_corrected_cdfs_are_valid_distributions(raw: np.ndarray) -> None:
    fixed, _ = correct_order(raw)
    assert np.all(fixed >= 0)
    assert np.all(fixed <= 1)
    assert np.all(np.diff(fixed, axis=1) >= -1e-12)


def test_class_means_and_etype() -> None:
    values = np.array([1.0, 2.0, 5.0, 6.0, 20.0])
    weights = np.array([1.0, 1.0, 1.0, 1.0, 2.0])
    cutoffs = np.array([3.0, 10.0])
    means = class_means(values, weights, cutoffs)
    np.testing.assert_allclose(means, [1.5, 5.5, 20.0])
    cdf = np.array([[0.0, 0.0], [1.0, 1.0], [0.5, 0.5]])
    np.testing.assert_allclose(etype(cdf, means), [20.0, 1.5, 0.5 * 1.5 + 0.5 * 20.0])
    # Una clase vacía toma el punto medio de sus límites.
    sparse = class_means(np.array([1.0, 20.0]), np.ones(2), cutoffs)
    np.testing.assert_allclose(sparse, [1.0, 6.5, 20.0])


def test_prob_above_splits_the_class_like_the_data() -> None:
    cdf = np.array([[0.2, 0.6], [0.0, 1.0]])
    cutoffs = np.array([10.0, 20.0])
    values = np.array([5.0, 10.0, 12.0, 14.0, 18.0, 20.0, 21.0, 22.0, 23.0, 1000.0])
    weights = np.ones(10)
    # Entre 10 y 20 hay 4 datos (12, 14, 18, 20) y la mitad es ≤ 15: F = 0.2 + 0.5 · 0.4.
    p = prob_above(cdf, cutoffs, 15.0, values, weights)
    np.testing.assert_allclose(p, [0.6, 0.5])
    np.testing.assert_allclose(prob_above(cdf, cutoffs, 10.0, values, weights), [0.8, 1.0])
    np.testing.assert_allclose(prob_above(cdf, cutoffs, -1.0, values, weights), [1.0, 1.0])
    np.testing.assert_allclose(prob_above(cdf, cutoffs, 1000.0, values, weights), [0.0, 0.0])
    with pytest.raises(ValueError, match="creciente"):
        prob_above(cdf, np.array([20.0, 10.0]), 15.0, values, weights)


def test_prob_above_does_not_inflate_a_long_upper_tail() -> None:
    """La última clase llega al máximo, pero casi todos sus datos están cerca del corte."""
    cdf, cutoffs = np.array([[0.6]]), np.array([20.0])
    values = np.r_[np.full(6, 5.0), 21.0, 22.0, 23.0, 1000.0]
    # Sobre 100 queda 1 de los 4 datos de la clase: 0.4 · 1/4. En línea recta daría ~0.37.
    np.testing.assert_allclose(prob_above(cdf, cutoffs, 100.0, values, np.ones(10)), [0.1])
    # El desagrupamiento manda: si el dato extremo pesa el triple, 0.4 · 3/6.
    heavy = np.r_[np.ones(9), 3.0]
    np.testing.assert_allclose(prob_above(cdf, cutoffs, 100.0, values, heavy), [0.2])


def test_prob_above_with_an_empty_class_stays_at_its_lower_bound() -> None:
    cdf = np.array([[0.2, 0.6]])
    p = prob_above(cdf, np.array([10.0, 20.0]), 15.0, np.array([5.0, 30.0]), np.ones(2))
    np.testing.assert_allclose(p, [0.8])
