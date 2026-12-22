"""Pruebas de la validación de realizaciones SGS (`minetwin.geostats.sgs_validation`)."""

import numpy as np
import pytest

from minetwin.config import DirectionsConfig
from minetwin.geostats.sgs_validation import (
    HISTOGRAM_COLUMNS,
    VARIOGRAM_COLUMNS,
    histogram_stats,
    principal_directions,
    reproduction_error,
    variogram_reproduction,
)
from minetwin.geostats.variography import Structure, VariogramModel

DIRECTIONS = DirectionsConfig(
    azimuth_step_deg=15.0,
    angle_tolerance_deg=22.5,
    bandwidth_horizontal_m=40.0,
    bandwidth_vertical_m=20.0,
    selection_max_lag_m=100.0,
)


def test_histogram_stats_per_realization() -> None:
    rng = np.random.default_rng(0)
    values = rng.standard_normal((3, 20000))
    table = histogram_stats(values)
    assert list(table.columns) == list(HISTOGRAM_COLUMNS)
    assert list(table["realization"]) == [0, 1, 2]
    assert table["mean"].abs().max() < 0.03
    assert table["variance"].between(0.95, 1.05).all()
    assert table["p10"].between(-1.33, -1.23).all()
    assert table["p90"].between(1.23, 1.33).all()


def test_principal_directions_follow_the_model_azimuth() -> None:
    directions = principal_directions(30.0, DIRECTIONS)
    assert list(directions) == ["mayor", "menor", "vertical"]
    assert directions["mayor"].azimuth_deg == 30.0
    assert directions["menor"].azimuth_deg == 120.0
    assert directions["vertical"].dip_deg == -90.0
    assert directions["vertical"].bandwidth_vertical_m == 40.0  # banda horizontal en ambos ejes


def test_variogram_reproduction_of_white_noise_is_flat_at_the_variance() -> None:
    rng = np.random.default_rng(1)
    xyz = rng.uniform(0, 300, size=(3000, 3)) * np.array([1, 1, 0.5])
    values = rng.standard_normal((4, 3000))
    model = VariogramModel(1.0)  # pepita pura
    table = variogram_reproduction(
        xyz, values, principal_directions(0.0, DIRECTIONS), 20.0, 100.0, model
    )
    assert list(table.columns) == list(VARIOGRAM_COLUMNS)
    assert set(table["direction"]) == {"mayor", "menor", "vertical"}
    used = table[table["n_pairs"] >= 100]
    assert used["gamma_mean"].between(0.85, 1.15).all()
    assert (used["gamma_p10"] <= used["gamma_mean"]).all()
    assert (used["gamma_mean"] <= used["gamma_p90"]).all()
    np.testing.assert_allclose(used["gamma_model"], 1.0)
    assert reproduction_error(table, model.total_sill, min_pairs=100) < 0.1


def test_reproduction_error_detects_a_wrong_model() -> None:
    rng = np.random.default_rng(2)
    xyz = rng.uniform(0, 300, size=(2000, 3))
    values = rng.standard_normal((2, 2000))
    wrong = VariogramModel(0.0, (Structure(1.0, 500.0, 500.0, 500.0),))  # γ ≪ 1 a 100 m
    table = variogram_reproduction(
        xyz, values, principal_directions(0.0, DIRECTIONS), 20.0, 100.0, wrong
    )
    assert reproduction_error(table, wrong.total_sill, min_pairs=50) > 0.4
    empty = table.assign(n_pairs=0)
    assert np.isnan(reproduction_error(empty, 1.0, min_pairs=50))


def test_histogram_stats_rejects_one_dimensional_input() -> None:
    with pytest.raises(ValueError, match="realizaciones"):
        histogram_stats(np.zeros(5))
