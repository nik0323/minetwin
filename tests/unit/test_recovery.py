"""Pruebas de la recuperación y la penalidad por As (`minetwin.geomet.recovery`)."""

from pathlib import Path

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from minetwin.config import (
    ArsenicPenaltyConfig,
    RecoveryConfig,
    find_project_root,
    load_geomet_config,
)
from minetwin.geomet.recovery import (
    arsenic_in_concentrate,
    arsenic_penalty,
    calibrate_recovery,
    gold_recovery,
)

RECOVERY = RecoveryConfig(maximum=0.9, slope_per_decade=0.1, as_ref_ppm=100.0, minimum=0.65)
PENALTY = ArsenicPenaltyConfig(
    mass_pull=0.05,
    arsenic_recovery=0.8,
    threshold_pct=0.2,
    usd_per_step=2.5,
    step_pct=0.1,
    case_by_case_pct=1.0,
)


def test_recovery_falls_one_slope_per_decade_between_its_bounds() -> None:
    out = gold_recovery(np.array([0.0, 100.0, 1000.0, 10_000.0, 1e6, np.nan]), RECOVERY)
    np.testing.assert_allclose(out, [0.9, 0.9, 0.8, 0.7, 0.65, np.nan])


@given(st.lists(st.floats(0, 1e6), min_size=2, max_size=20))
def test_recovery_is_bounded_and_never_rises_with_arsenic(values: list[float]) -> None:
    out = gold_recovery(np.sort(np.array(values)), RECOVERY)
    assert ((out >= 0.65) & (out <= 0.9)).all()
    assert (np.diff(out) <= 1e-12).all()


def test_penalty_is_charged_on_the_concentrate_and_expressed_per_tonne_of_ore() -> None:
    # 500 ppm = 0.05 % As; × 0.8 / 0.05 = 0.8 % en el concentrado.
    ore = np.array([0.0, 125.0, 500.0, np.nan])
    np.testing.assert_allclose(arsenic_in_concentrate(ore, PENALTY), [0.0, 0.2, 0.8, np.nan])
    # 0.6 % de exceso = 6 escalones × 2.5 USD/t de concentrado × 0.05 t/t.
    np.testing.assert_allclose(arsenic_penalty(ore, PENALTY), [0.0, 0.0, 0.75, np.nan], atol=1e-12)


def test_penalty_of_a_blend_never_exceeds_the_sum_of_its_blocks() -> None:
    ore = np.array([20.0, 60.0, 900.0])
    assert (
        arsenic_penalty(ore.mean(keepdims=True), PENALTY)[0] < arsenic_penalty(ore, PENALTY).mean()
    )


def test_calibration_recovers_the_curve_from_noisy_tests() -> None:
    rng = np.random.default_rng(1)
    arsenic = 10 ** rng.uniform(1, 4.5, 400)
    measured = gold_recovery(arsenic, RECOVERY) + rng.normal(0, 0.01, 400)
    fitted = calibrate_recovery(arsenic, measured, as_ref_ppm=100.0, minimum=0.65)
    assert fitted.maximum == pytest.approx(0.9, abs=0.005)
    assert fitted.slope_per_decade == pytest.approx(0.1, abs=0.005)
    assert (fitted.as_ref_ppm, fitted.minimum) == (100.0, 0.65)


def test_calibration_needs_tests_above_the_reference() -> None:
    with pytest.raises(ValueError, match="ensayos"):
        calibrate_recovery(np.array([10.0, 20.0, 30.0]), np.full(3, 0.9), 100.0, 0.6)
    with pytest.raises(ValueError, match="ensayos"):
        calibrate_recovery(np.array([500.0, 500.0]), np.full(2, 0.8), 100.0, 0.6)


def test_repository_curve_penalises_the_rich_breccia() -> None:
    config = load_geomet_config(
        find_project_root(Path(__file__).parent) / "configs" / "geomet.yaml"
    )
    clean, breccia = gold_recovery(np.array([50.0, 750.0]), config.recovery)
    assert clean == config.recovery.maximum
    assert 0.8 < breccia < 0.85
