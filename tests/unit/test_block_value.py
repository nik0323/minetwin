"""Valor de bloque (`minetwin.economics.block_value`), con cuentas hechas a mano."""

import numpy as np
import pytest

from minetwin.block_model.resources import GRAMS_PER_OZ
from minetwin.config import CostsConfig, RevenueConfig
from minetwin.economics.block_value import (
    fixed_cost,
    grade_value,
    marginal_cutoff,
    mining_cost,
    plant_margin,
)

REVENUE = RevenueConfig(
    price_usd_oz=2510, payable=0.8, refining_usd_oz=10, concentrate_usd_t=100, royalty=0.1
)
COSTS = CostsConfig(mining_usd_t=2, mining_depth_usd_t_m=0.01, processing_usd_t=8, ga_usd_t=2)


def test_margin_matches_a_hand_calculation() -> None:
    # 1 oz/t con 80 %: 0.8 × 2 000 = 1 600. Concentrado 0.05 × 100 = 5, penalidad 3.
    # (1 600 − 5 − 3) × 0.9 − 10 = 1 422.8 USD/t.
    margin = plant_margin(
        np.array([GRAMS_PER_OZ]), np.array([0.8]), np.array([3.0]), 0.05, REVENUE, COSTS
    )
    np.testing.assert_allclose(margin, 1422.8)


def test_margin_is_linear_in_the_grade() -> None:
    r, p = np.full(3, 0.8), np.zeros(3)
    margin = plant_margin(np.array([1.0, 3.0, 2.0]), r, p, 0.05, REVENUE, COSTS)
    assert margin[2] == pytest.approx(margin[:2].mean())


def test_margin_is_zero_at_the_marginal_cutoff() -> None:
    recovery, penalty = np.array([0.92, 0.75]), np.array([0.0, 4.0])
    cutoff = marginal_cutoff(recovery, penalty, 0.05, REVENUE, COSTS)
    assert cutoff[1] > cutoff[0]
    np.testing.assert_allclose(
        plant_margin(cutoff, recovery, penalty, 0.05, REVENUE, COSTS), 0, atol=1e-12
    )


def test_unknown_grade_has_no_value() -> None:
    margin = plant_margin(np.array([np.nan]), np.ones(1), np.zeros(1), 0.05, REVENUE, COSTS)
    assert np.isnan(margin).all()


def test_value_pieces_carry_their_units() -> None:
    np.testing.assert_allclose(grade_value(np.array([1.0]), REVENUE), 2000 * 0.9 / GRAMS_PER_OZ)
    np.testing.assert_allclose(fixed_cost(np.array([1.0]), 0.05, REVENUE, COSTS), 6 * 0.9 + 10)
    np.testing.assert_allclose(mining_cost(np.array([-5.0, 0.0, 100.0]), COSTS), [2, 2, 3])
