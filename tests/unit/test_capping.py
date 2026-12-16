"""Topes de ley: análisis de deciles de Parrish y efecto del tope (tarea 2.4, PLAN M3)."""

import numpy as np
import pytest

from minetwin.geostats.capping import (
    cap_effect,
    log_probability_points,
    parrish_analysis,
    select_cap,
)

UNIFORM = np.arange(1.0, 101.0)
SKEWED = np.r_[np.ones(99), 1000.0]


def test_parrish_tables_have_deciles_and_top_percentiles() -> None:
    result = parrish_analysis(UNIFORM, np.ones(100))
    assert list(result.deciles["decile"]) == list(range(1, 11))
    assert list(result.top_percentiles["percentile"]) == list(range(91, 101))
    assert result.deciles["metal_pct"].sum() == pytest.approx(100.0)
    assert result.deciles.loc[9, "metal_pct"] == pytest.approx(100 * 955 / 5050)
    assert result.top_percentiles["metal_pct"].sum() == pytest.approx(100 * 955 / 5050)


def test_parrish_uniform_needs_no_cap() -> None:
    result = parrish_analysis(UNIFORM, np.ones(100))
    assert result.criteria == {
        "top_decile_gt_40pct": False,
        "top_decile_gt_2_3x_ninth": False,
        "top_percentile_gt_10pct": False,
        "top_percentile_gt_1_75x_next": False,
    }
    assert not result.cap_needed


def test_parrish_skewed_needs_cap() -> None:
    result = parrish_analysis(SKEWED, np.ones(100))
    assert result.criteria["top_decile_gt_40pct"]
    assert result.criteria["top_percentile_gt_10pct"]
    assert result.cap_needed


def test_parrish_decile_flag_alone_is_not_enough() -> None:
    # Decil superior con mucho metal, pero repartido en todo el decil: los percentiles no
    # lo confirman.
    values = np.r_[np.ones(90), np.full(10, 50.0)]
    result = parrish_analysis(values, np.ones(100))
    assert result.criteria["top_decile_gt_40pct"]
    assert not result.criteria["top_percentile_gt_10pct"]
    assert not result.criteria["top_percentile_gt_1_75x_next"]
    assert not result.cap_needed


def test_parrish_respects_weights() -> None:
    # La muestra de 1000 pesa 0.1 m frente a 99 de 1 m: peso total 99.1, metal 199. El
    # percentil 100 es el último 0.991 m: la muestra de 1000 entera y 0.891 m de una de ley 1.
    weights = np.r_[np.ones(99), 0.1]
    result = parrish_analysis(SKEWED, weights)
    assert result.deciles["metal_pct"].sum() == pytest.approx(100.0)
    assert result.top_percentiles["metal_pct"].iloc[-1] == pytest.approx(100 * 100.891 / 199)


def test_parrish_small_sample_with_outlier_needs_cap() -> None:
    # n = 30: cada percentil es una fracción de muestra; la atípica sigue en el percentil 100.
    result = parrish_analysis(np.r_[np.ones(29), 1e6], np.ones(30))
    assert result.criteria["top_percentile_gt_10pct"]
    assert result.cap_needed


def test_parrish_constant_grades_flag_nothing() -> None:
    result = parrish_analysis(np.ones(60), np.ones(60))
    assert not any(result.criteria.values())
    np.testing.assert_allclose(result.top_percentiles["metal_pct"], 1.0)


def test_parrish_long_sample_spans_several_deciles() -> None:
    # La muestra de 8 m (ley 3) ocupa los deciles 3–10: el decil 9 no queda vacío.
    result = parrish_analysis(
        np.r_[np.ones(10), 2.0 * np.ones(10), 3.0], np.r_[np.full(20, 0.1), 8.0]
    )
    d = result.deciles.set_index("decile")["metal_pct"]
    assert d[9] == pytest.approx(d[10])
    assert not result.criteria["top_decile_gt_2_3x_ninth"]


def test_cap_effect_values() -> None:
    effect = cap_effect(SKEWED, np.ones(100), cap=500.0)
    assert effect.n_capped == 1
    assert effect.metal_removed_pct == pytest.approx(100 * 500 / 1099)
    assert effect.mean_before == pytest.approx(10.99)
    assert effect.mean_after == pytest.approx(5.99)
    assert effect.cv_after < effect.cv_before


def test_select_cap_uses_weighted_percentile_when_needed() -> None:
    decision = select_cap(SKEWED, np.ones(100), percentile=99.0)
    assert decision.cap_needed
    assert decision.cap_value == pytest.approx(500.5)
    assert decision.effect.n_capped == 1
    assert decision.effect.metal_removed_pct == pytest.approx(100 * 499.5 / 1099)


def test_select_cap_without_need_keeps_values() -> None:
    decision = select_cap(UNIFORM, np.ones(100), percentile=99.0)
    assert not decision.cap_needed
    assert decision.cap_value is None
    assert decision.effect.n_capped == 0
    assert decision.effect.metal_removed_pct == 0.0


def test_select_cap_rejects_bad_percentile() -> None:
    with pytest.raises(ValueError, match="percentile"):
        select_cap(UNIFORM, np.ones(100), percentile=100.0)


def test_parrish_needs_enough_samples() -> None:
    with pytest.raises(ValueError, match="muestras"):
        parrish_analysis(np.arange(5.0), np.ones(5))


def test_log_probability_points_are_sorted_midpoints() -> None:
    points = log_probability_points(np.array([3.0, 1.0, np.nan, 2.0]), np.ones(4))
    assert list(points.columns) == ["value", "cum_prob"]
    assert list(points["value"]) == [1.0, 2.0, 3.0]
    np.testing.assert_allclose(points["cum_prob"], [1 / 6, 3 / 6, 5 / 6])
