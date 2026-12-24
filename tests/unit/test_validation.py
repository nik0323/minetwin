"""Pruebas de la validación del modelo de bloques (`minetwin.geostats.validation`)."""

import numpy as np
import pandas as pd
import pytest

from minetwin.config import SearchConfig
from minetwin.geostats.kriging import krige
from minetwin.geostats.validation import (
    CROSSVAL_METRICS,
    cross_validate,
    crossval_metrics,
    nearest_values,
    qkna_curve,
    resampled_interval,
    swath_table,
)
from minetwin.geostats.variography import Structure, VariogramModel

MODEL = VariogramModel(0.1, (Structure(0.9, 80.0, 80.0, 80.0),))
SEARCH = SearchConfig(
    max_radius_m=200.0,
    min_samples=2,
    max_samples=16,
    max_per_octant=8,
    max_per_hole=8,
    candidates=64,
)


def holes_grid() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Sondajes verticales cada 20 m con 5 compósitos; ley = tendencia al este + ruido."""
    rng = np.random.default_rng(0)
    points, holes = [], []
    for h, (x, y) in enumerate((x, y) for x in range(0, 100, 20) for y in range(0, 100, 20)):
        for k in range(5):
            points.append((x, y, -2.0 * k))
            holes.append(h)
    xyz = np.array(points, dtype=float)
    values = 1.0 + xyz[:, 0] / 50.0 + rng.normal(0, 0.05, len(xyz))
    return xyz, values, np.array(holes, dtype=np.int64)


def test_nearest_values_take_the_closest_datum() -> None:
    data = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0]])
    targets = np.array([[1.0, 0.0, 0.0], [9.0, 1.0, 0.0], [6.0, 0.0, 0.0]])
    np.testing.assert_allclose(nearest_values(data, np.array([1.0, 5.0]), targets), [1, 5, 5])


def test_swath_table_averages_blocks_and_composites_per_band() -> None:
    blocks = pd.DataFrame(
        {"x": [5.0, 15.0, 55.0, 65.0], "ok": [1.0, 3.0, 5.0, 7.0], "nn": [2.0, 2.0, 6.0, 6.0]}
    )
    composites = pd.DataFrame({"x": [1.0, 52.0, 58.0, 200.0], "grade": [1.0, 4.0, 8.0, 9.0]})
    table = swath_table(blocks, composites, "x", width_m=50.0, min_blocks=2)
    assert list(table.columns) == [
        "band_center",
        "blocks",
        "ok_mean",
        "nn_mean",
        "composites",
        "composite_mean",
    ]
    assert list(table["band_center"]) == [25.0, 75.0]
    np.testing.assert_allclose(table["ok_mean"], [2.0, 6.0])
    np.testing.assert_allclose(table["nn_mean"], [2.0, 6.0])
    np.testing.assert_allclose(table["composite_mean"], [1.0, 6.0])
    assert list(table["composites"]) == [1, 2]  # el de x = 200 no tiene franja con bloques
    sparse = swath_table(blocks, composites, "x", width_m=50.0, min_blocks=3)
    assert sparse.empty


def test_cross_validation_leaves_the_whole_group_out() -> None:
    xyz, values, holes = holes_grid()
    out = cross_validate(xyz, values, holes, holes, MODEL, SEARCH)
    assert list(out.columns) == ["estimate", "variance", "n_samples", "group_mean"]
    assert len(out) == len(values)
    assert out["estimate"].notna().all()
    # Sin el propio sondaje no hay estimación exacta: el error no es cero.
    assert (out["estimate"] - values).abs().max() > 1e-3
    assert (out["variance"] > 0).all()
    # Con un solo grupo no queda nada con qué estimar.
    alone = cross_validate(xyz, values, holes, np.zeros(len(holes), dtype=np.int64), MODEL, SEARCH)
    assert alone["estimate"].isna().all()


def test_crossval_metrics_on_a_known_case() -> None:
    true = np.array([1.0, 2.0, 3.0, 4.0])
    estimate = np.array([1.5, 2.0, 2.5, 4.0])
    variance = np.array([0.25, 0.25, 0.25, 0.25])
    metrics = crossval_metrics(true, estimate, variance, np.full(4, 2.5))
    assert set(metrics) == set(CROSSVAL_METRICS)
    assert metrics["n"] == 4
    assert metrics["mean_error"] == pytest.approx(0.0)
    assert metrics["rmse"] == pytest.approx(np.sqrt(0.125))
    assert metrics["correlation"] == pytest.approx(np.corrcoef(true, estimate)[0, 1])
    slope = np.cov(true, estimate)[0, 1] / np.var(estimate, ddof=1)
    assert metrics["slope"] == pytest.approx(slope)
    z = (estimate - true) / 0.5
    assert metrics["z_mean"] == pytest.approx(z.mean())
    assert metrics["z_variance"] == pytest.approx(z.var())
    assert metrics["skill"] == pytest.approx(1 - 0.125 / 1.25)
    empty = crossval_metrics(*(np.array([np.nan]),) * 4)
    assert empty["n"] == 0
    assert np.isnan(empty["rmse"])


def test_qkna_curve_reports_efficiency_and_slope_per_neighbourhood() -> None:
    xyz, values, holes = holes_grid()
    targets = np.array([[30.0, 30.0, -4.0], [50.0, 70.0, -2.0], [10.0, 90.0, -6.0]])
    offsets = np.zeros((1, 3))
    curve = qkna_curve(xyz, values, holes, targets, MODEL, offsets, SEARCH, [4, 8, 16], 0.8)
    assert list(curve.columns) == [
        "max_samples",
        "blocks",
        "mean_efficiency",
        "mean_slope",
        "slope_above",
        "mean_samples",
    ]
    assert list(curve["max_samples"]) == [4, 8, 16]
    assert (curve["blocks"] == 3).all()
    # Más muestras: la eficiencia no empeora y se usan más datos.
    assert curve["mean_efficiency"].is_monotonic_increasing
    assert curve["mean_samples"].is_monotonic_increasing
    assert curve["slope_above"].between(0, 1).all()


def test_qkna_respects_min_samples_below_the_maximum() -> None:
    xyz, values, holes = holes_grid()
    offsets = np.zeros((1, 3))
    search = SEARCH.model_copy(update={"min_samples": 6})
    curve = qkna_curve(xyz, values, holes, xyz[:2], MODEL, offsets, search, [4, 8], 0.8)
    # Con 4 muestras como máximo no se alcanza el mínimo de 6: se baja el mínimo al máximo.
    assert curve.loc[curve["max_samples"] == 4, "blocks"].iloc[0] == 2


def test_crossval_skill_compares_with_the_mean_of_the_other_groups() -> None:
    xyz, values, holes = holes_grid()
    out = cross_validate(xyz, values, holes, holes, MODEL, SEARCH)
    first = holes == 0
    np.testing.assert_allclose(out.loc[first, "group_mean"], values[~first].mean())
    columns = [out[c].to_numpy() for c in ("estimate", "variance", "group_mean")]
    assert crossval_metrics(values, *columns)["skill"] > 0.8  # la tendencia se predice bien
    # Estimar con la misma media no gana nada; con una estimación peor se pierde.
    mean = columns[2]
    assert crossval_metrics(values, mean, columns[1], mean)["skill"] == pytest.approx(0.0)
    assert crossval_metrics(values, mean + 5, columns[1], mean)["skill"] < 0


def test_resampled_interval_widens_with_noise() -> None:
    xyz, values, holes = holes_grid()
    targets = np.array([[x, y, -4.0] for x in range(5, 90, 10) for y in range(5, 90, 10)], float)
    point = np.zeros((1, 3))

    def interval(grades: np.ndarray) -> tuple[float, float]:
        rng = np.random.default_rng(4)
        return resampled_interval(xyz, grades, holes, holes, targets, MODEL, point, SEARCH, 40, rng)

    low, high = interval(values)
    assert low < 1 < high
    noisy = values * np.random.default_rng(5).lognormal(0.0, 1.5, len(set(holes)))[holes]
    wide_low, wide_high = interval(noisy)
    assert wide_high / wide_low > (high / low) ** 2


def test_resampled_interval_is_reflected() -> None:
    """Un grupo rico y aislado pesa distinto en OK y NN: las mitades se desvían hacia un lado."""
    xyz, values, holes = holes_grid()
    grades = np.where(holes == 12, 60.0, values)
    targets = np.array([[x, y, -4.0] for x in range(5, 90, 10) for y in range(5, 90, 10)], float)
    point = np.zeros((1, 3))
    low, high = resampled_interval(
        xyz, grades, holes, holes, targets, MODEL, point, SEARCH, 60, np.random.default_rng(1)
    )
    rng = np.random.default_rng(1)

    def log_ratio(keep: np.ndarray) -> float:
        ok = krige(xyz[keep], grades[keep], holes[keep], targets, MODEL, point, SEARCH, 0.0)["ok"]
        return float(np.log(ok.mean() / nearest_values(xyz[keep], grades[keep], targets).mean()))

    halves = [np.isin(holes, rng.choice(25, 12, replace=False)) for _ in range(60)]
    logs = np.array([log_ratio(keep) for keep in halves])
    q05, q95 = np.quantile(logs - np.median(logs), [0.05, 0.95])
    assert low == pytest.approx(np.exp(-q95))
    assert high == pytest.approx(np.exp(-q05))


def test_resampled_interval_without_estimates_is_nan() -> None:
    xyz, values, holes = holes_grid()
    far = np.array([[1e5, 1e5, 0.0]])
    out = resampled_interval(
        xyz,
        values,
        holes,
        holes,
        far,
        MODEL,
        np.zeros((1, 3)),
        SEARCH,
        3,
        np.random.default_rng(0),
    )
    assert np.isnan(out).all()
