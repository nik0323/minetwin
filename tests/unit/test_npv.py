"""VAN, TIR y riesgo de ley y precio (`minetwin.economics.npv`)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.config import find_project_root, load_mine_plan_config
from minetwin.economics.npv import (
    annual_volatility,
    discount_factors,
    initial_capex,
    irr,
    npv_risk,
    payback_years,
    price_paths,
)

FINANCE = load_mine_plan_config(
    find_project_root(Path(__file__).parent) / "configs" / "mine_plan.yaml"
).finance


def test_capex_reproduces_the_reference_and_scales() -> None:
    assert initial_capex(9.5, 28.5, FINANCE) == pytest.approx((842e6, 2.9 * 28.5e6))
    assert initial_capex(9.5 / 2, 0.0, FINANCE) == pytest.approx((842e6 * 0.5**0.6, 0))


def test_discount_factors() -> None:
    np.testing.assert_allclose(discount_factors(0.1, 2), [1 / 1.1, 1 / 1.21])


def test_irr_of_closed_cases() -> None:
    assert irr(np.array([-100.0, 110.0])) == pytest.approx(0.1)
    # Con cierre hay dos tasas, 25 % y 400 %: (x − 1.25)(x − 5) = 0. Interesa la mayor.
    assert irr(np.array([-1.0, 6.25, -6.25])) == pytest.approx(4.0)
    assert irr(np.array([-100.0, 40.0, 40.0])) == pytest.approx((0.4 + 1.76**0.5) / 2 - 1)
    assert np.isnan(irr(np.array([-100.0, -1.0])))
    assert np.isnan(irr(np.array([100.0, 1.0])))


def test_payback_counts_from_the_start_of_production() -> None:
    assert payback_years(np.array([-50.0, -50.0, 60.0, 80.0]), 2) == pytest.approx(1.5)
    assert np.isnan(payback_years(np.array([-50.0, 10.0]), 1))


def _monthly(logs: np.ndarray) -> pd.Series:
    return pd.Series(np.exp(logs), index=pd.date_range("2000-01-01", periods=len(logs), freq="MS"))


def test_volatility_ignores_the_trend_and_measures_a_random_walk() -> None:
    assert annual_volatility(_monthly(0.01 * np.arange(145)), 12, 2) == pytest.approx(0, abs=1e-9)
    steps = np.random.default_rng(1).normal(0, 0.2 / np.sqrt(12), 12_000)
    index = pd.date_range("1800-01-01", periods=len(steps), freq="D")
    walk = pd.Series(np.exp(np.cumsum(steps)), index=index)
    # Índice diario solo para que quepa la serie: lo que cuenta son 12 datos por año.
    assert annual_volatility(walk, 32, 1) == pytest.approx(0.2, rel=0.1)
    with pytest.raises(ValueError, match="no cubre 20 años"):
        annual_volatility(_monthly(np.zeros(100)), 20, 5)


def test_price_paths_keep_the_mean_and_spread_with_time() -> None:
    paths = price_paths(2750.0, 0.165, 20, 20_000, 7)
    assert paths.shape == (20, 20_000)
    np.testing.assert_allclose(paths.mean(axis=1), 2750, rtol=0.03)
    np.testing.assert_allclose(
        np.log(paths).std(axis=1), 0.165 * np.sqrt(np.arange(1, 21)), rtol=0.03
    )
    np.testing.assert_array_equal(paths, price_paths(2750.0, 0.165, 20, 20_000, 7))
    assert price_paths(2750.0, 0.165, 3, 5, 7).shape == (3, 5)


def test_risk_splits_the_variance() -> None:
    total = np.array([[1.0, 2.0], [5.0, 6.0]])  # la ley mueve 4 y el precio 1
    risk = npv_risk(total, np.array([1.5, 5.5]), np.array([3.0, 4.0]))
    assert risk.grade_share == pytest.approx(4 / 4.25)
    assert risk.price_share == pytest.approx(0.25 / 4.25)
    np.testing.assert_array_equal(risk.total, total)


def test_risk_without_spread_has_no_shares() -> None:
    risk = npv_risk(np.ones((2, 1)), np.ones(2), np.ones(1))
    assert np.isnan(risk.grade_share)
    assert np.isnan(risk.price_share)
