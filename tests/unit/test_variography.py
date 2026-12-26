"""Pruebas de la variografía propia (`minetwin.geostats.variography`)."""

import numpy as np
import pandas as pd
import pytest
import skgstat
from scipy.stats import norm

from minetwin.geostats.variography import (
    Direction,
    Structure,
    VariogramModel,
    direction_mask,
    downhole_variogram,
    experimental_variogram,
    find_pairs,
    fit_model,
    fit_nugget,
    grade_model,
    hermite_variances,
    normal_scores,
    plane_map,
    rotation_axes,
    select_major_azimuth,
    tied_fraction,
    unit_vector,
    untied_correlation,
    variogram_map,
    variogram_value,
)


def random_data(n: int = 250, seed: int = 3) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    points = rng.uniform(0, 100, size=(n, 3))
    values = np.sin(points[:, 0] / 15) + 0.3 * rng.normal(size=n)
    return points, values


def test_normal_scores_are_standard_and_keep_order_ties_and_gaps() -> None:
    values = np.array([3.0, 1.0, np.nan, 2.0, 2.0, 10.0])
    scores = normal_scores(values)
    assert np.isnan(scores[2])
    assert scores[3] == scores[4]  # empates con el mismo puntaje
    assert scores[1] < scores[3] < scores[0] < scores[5]
    assert np.isnan(normal_scores(np.array([np.nan, np.nan]))).all()
    big = normal_scores(np.random.default_rng(0).lognormal(size=5000))
    assert big.mean() == pytest.approx(0.0, abs=1e-9)
    assert big.std() == pytest.approx(1.0, abs=0.02)


def test_unit_vector_and_axes_follow_the_project_conventions() -> None:
    np.testing.assert_allclose(unit_vector(0, 0), [0, 1, 0], atol=1e-12)  # norte
    np.testing.assert_allclose(unit_vector(90, 0), [1, 0, 0], atol=1e-12)  # este
    np.testing.assert_allclose(unit_vector(0, -90), [0, 0, -1], atol=1e-12)  # hacia abajo
    axes = rotation_axes(30, -20, 15)
    np.testing.assert_allclose(axes @ axes.T, np.eye(3), atol=1e-12)
    np.testing.assert_allclose(axes[0], unit_vector(30, -20), atol=1e-12)


def test_omnidirectional_variogram_matches_scikit_gstat() -> None:
    points, values = random_data()
    lag, max_lag = 10.0, 80.0
    ours = experimental_variogram(values, find_pairs(points, max_lag), lag, max_lag)
    edges = np.arange(lag, max_lag + lag / 2, lag)
    reference = skgstat.Variogram(
        points, values, estimator="matheron", bin_func=edges, maxlag=max_lag, use_nugget=True
    )
    np.testing.assert_allclose(ours["gamma"], reference.experimental, rtol=1e-9)
    np.testing.assert_array_equal(ours["n_pairs"], reference.bin_count)


def brute_force(
    values: np.ndarray, points: np.ndarray, direction: Direction, lag: float, max_lag: float
) -> np.ndarray:
    """Referencia O(n²) del variograma direccional."""
    axes = rotation_axes(direction.azimuth_deg, direction.dip_deg)
    n_lags = int(max_lag / lag)
    total, count = np.zeros(n_lags), np.zeros(n_lags)
    for a in range(len(points)):
        for b in range(a + 1, len(points)):
            h = points[b] - points[a]
            d = float(np.linalg.norm(h))
            if d == 0 or d >= max_lag:
                continue
            if abs(h @ axes[0]) / d < np.cos(np.radians(direction.tolerance_deg)) - 1e-12:
                continue
            if abs(h @ axes[1]) > direction.bandwidth_horizontal_m:
                continue
            if abs(h @ axes[2]) > direction.bandwidth_vertical_m:
                continue
            k = int(d / lag)
            total[k] += (values[b] - values[a]) ** 2
            count[k] += 1
    with np.errstate(invalid="ignore"):
        return np.where(count > 0, total / (2 * count), np.nan)


@pytest.mark.parametrize(
    "direction",
    [
        Direction("mayor", 30.0, 0.0, 22.5, 15.0, 10.0),
        Direction("menor", 120.0, 0.0, 22.5, 15.0, 10.0),
        Direction("vertical", 0.0, -90.0, 22.5, 15.0, 15.0),
        Direction("inclinada", 200.0, -40.0, 30.0, 1e9, 1e9),
    ],
)
def test_directional_variogram_matches_a_brute_force_reference(direction: Direction) -> None:
    points, values = random_data(n=150)
    pairs = find_pairs(points, 60.0)
    ours = experimental_variogram(values, pairs, 10.0, 60.0, direction_mask(pairs, direction))
    np.testing.assert_allclose(ours["gamma"], brute_force(values, points, direction, 10.0, 60.0))


def test_downhole_variogram_only_pairs_samples_of_the_same_hole() -> None:
    holes = np.array(["A", "A", "A", "B", "B"])
    depths = np.array([1.0, 3.0, 5.0, 1.0, 3.0])
    values = np.array([0.0, 2.0, 4.0, 100.0, 100.0])
    out = downhole_variogram(holes, depths, values, 2.0, 6.0)
    # Clase [2, 4): pares A(1,3), A(3,5) y B(1,3) → (4 + 4 + 0) / (2·3).
    assert out.loc[1, "n_pairs"] == 3
    assert out.loc[1, "gamma"] == pytest.approx(8 / 6)
    # Clase [4, 6): solo A(1,5); nunca A con B.
    assert out.loc[2, "n_pairs"] == 1
    assert out.loc[2, "gamma"] == pytest.approx(8.0)


def test_variogram_map_is_symmetric_and_keeps_only_horizontal_pairs() -> None:
    points = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [0.0, 0.0, 50.0]])
    values = np.array([0.0, 2.0, 9.0])
    out = variogram_map(values, find_pairs(points, 100.0), 5.0, 30.0, 22.5)
    assert out["n_pairs"].sum() == 2  # el par horizontal en h y −h; los verticales no
    assert set(zip(out["hx_m"], out["hy_m"], strict=True)) == {(12.5, 2.5), (-7.5, 2.5)}
    assert (out["gamma"] == 2.0).all()


def test_a_vertical_map_keeps_the_pairs_of_its_plane() -> None:
    points = np.array([[0.0, 0.0, 0.0], [12.0, 0.0, 12.0], [0.0, 12.0, 0.0], [0.0, 0.0, 28.0]])
    values = np.array([0.0, 2.0, 5.0, 4.0])
    plane = unit_vector(90.0, 0.0), np.array([0.0, 0.0, 1.0])
    out = plane_map(values, find_pairs(points, 100.0), plane, 5.0, 30.0, 22.5)
    cells = {(u, v): g for u, v, g, _ in out.itertuples(index=False)}
    # Hacia el este y arriba, y vertical. El punto al norte queda fuera del plano.
    assert cells[(12.5, 12.5)] == cells[(-12.5, -12.5)] == pytest.approx(2.0)
    assert cells[(2.5, 27.5)] == pytest.approx(8.0)
    assert out["n_pairs"].sum() == 6


def test_spherical_model_values_and_anisotropy() -> None:
    model = VariogramModel(0.2, (Structure(1.0, 100.0, 50.0, 10.0),), azimuth_deg=90.0)
    assert variogram_value(model, np.zeros((1, 3)))[0] == 0.0
    assert variogram_value(model, np.array([[1e-6, 0, 0]]))[0] == pytest.approx(0.2, abs=1e-6)
    # Eje mayor al este (azimut 90): a 100 m al este se llega a la meseta; al norte, a 50 m.
    at = variogram_value(model, np.array([[100.0, 0, 0], [0, 50.0, 0], [0, 0, 10.0], [50.0, 0, 0]]))
    np.testing.assert_allclose(at[:3], 1.2)
    assert at[3] == pytest.approx(0.2 + 1.5 * 0.5 - 0.5 * 0.125)
    assert model.total_sill == pytest.approx(1.2)
    assert VariogramModel.from_dict(model.to_dict()) == model


def test_fit_nugget_recovers_the_short_scale() -> None:
    h = np.arange(1.0, 40.0, 2.0)
    gamma = 0.3 + 0.7 * (1.5 * np.minimum(h / 25, 1) - 0.5 * np.minimum(h / 25, 1) ** 3)
    frame = pd.DataFrame({"mean_distance_m": h, "gamma": gamma, "n_pairs": 500})
    assert fit_nugget(frame, 1.0, 30) == pytest.approx(0.3, abs=0.02)
    assert fit_nugget(frame.head(2), 1.0, 30) == 0.0  # muy pocas clases


def test_fit_model_recovers_a_known_anisotropic_model() -> None:
    truth = VariogramModel(
        0.1, (Structure(0.4, 30.0, 20.0, 12.0), Structure(0.5, 150.0, 80.0, 40.0)), 45.0
    )
    directions = {
        "mayor": unit_vector(45, 0),
        "menor": unit_vector(135, 0),
        "vertical": unit_vector(0, -90),
    }
    lags = np.arange(5.0, 200.0, 10.0)
    experimental = {
        name: pd.DataFrame(
            {
                "mean_distance_m": lags,
                "gamma": variogram_value(truth, lags[:, None] * u[None, :]),
                "n_pairs": 1000,
            }
        )
        for name, u in directions.items()
    }
    fitted = fit_model(experimental, directions, 0.1, 1.0, 45.0, 30, 10.0, 200.0)
    for name, u in directions.items():
        np.testing.assert_allclose(
            variogram_value(fitted, lags[:, None] * u[None, :]),
            experimental[name]["gamma"],
            atol=0.02,
        )
    assert fitted.structures[0].range_major_m <= fitted.structures[1].range_major_m


def test_fit_model_with_too_few_classes_returns_the_starting_model() -> None:
    frame = pd.DataFrame({"mean_distance_m": [5.0], "gamma": [0.5], "n_pairs": [100]})
    directions = {n: unit_vector(0, 0) for n in ("mayor", "menor", "vertical")}
    fitted = fit_model({n: frame for n in directions}, directions, 0.1, 1.0, 0.0, 30, 10.0, 200.0)
    assert len(fitted.structures) == 2
    assert fitted.total_sill == pytest.approx(1.0)


def test_select_major_azimuth_finds_the_continuous_direction() -> None:
    # La ley cambia solo hacia el este: hacia el norte (azimut 0) es continua.
    x, y = np.meshgrid(np.arange(0, 200, 10.0), np.arange(0, 200, 10.0))
    points = np.column_stack([x.ravel(), y.ravel(), np.zeros(x.size)])
    values = np.sin(points[:, 0] / 25)
    template = Direction("h", 0.0, 0.0, 22.5, 40.0, 20.0)
    best, scores = select_major_azimuth(
        values, find_pairs(points, 100.0), [0, 45, 90, 135], template, 10.0, 100.0, 5
    )
    assert best == 0.0
    east = scores[scores["azimuth_deg"] == 90.0]["mean_gamma"].iloc[0]
    assert east > 0.1


def test_normal_scores_break_ties_at_random_when_asked() -> None:
    values = np.array([2.5] * 60 + list(np.linspace(10, 500, 40)))
    averaged = normal_scores(values)
    assert averaged[:60].std() == 0.0
    assert averaged.std() < 0.85  # el empate encoge la varianza
    rng = np.random.default_rng(1)
    despiked = normal_scores(values, rng)
    assert despiked.std() > 0.95
    assert len(np.unique(despiked)) == len(values)
    assert despiked[60:].min() > despiked[:60].max()  # el orden de los no empatados se respeta
    np.testing.assert_array_equal(despiked, normal_scores(values, np.random.default_rng(1)))
    assert tied_fraction(values) == pytest.approx(0.6)
    assert tied_fraction(np.array([np.nan])) == 0.0


def test_pairs_at_zero_distance_are_ignored() -> None:
    points = np.array([[0.0, 0, 0], [0.0, 0, 0], [5.0, 0, 0]])
    values = np.array([0.0, 10.0, 1.0])
    out = experimental_variogram(values, find_pairs(points, 20.0), 10.0, 20.0)
    assert out.loc[0, "n_pairs"] == 2  # los dos pares a 5 m; no el par coincidente


def test_centered_classes_group_regular_spacing() -> None:
    holes = np.array(["A"] * 5)
    depths = np.array([1.0, 2.99, 5.01, 7.0, 9.0])  # espaciamiento ~2 m con ruido
    out = downhole_variogram(holes, depths, np.arange(5.0), 2.0, 6.0)
    assert out.loc[1, "lag_center_m"] == 2.0
    assert out.loc[1, "n_pairs"] == 4  # los cuatro vecinos, aunque caigan a 1.99 o 2.02 m


def _directions(azimuth: float) -> dict[str, np.ndarray]:
    return {
        "mayor": unit_vector(azimuth, 0),
        "menor": unit_vector(azimuth + 90, 0),
        "vertical": unit_vector(0, -90),
    }


def test_fit_model_keeps_the_sill_in_its_band_and_drops_empty_structures() -> None:
    truth = VariogramModel(0.1, (Structure(0.6, 80.0, 60.0, 30.0),), 0.0)
    lags = np.arange(5.0, 200.0, 10.0)
    directions = _directions(0.0)
    experimental = {
        name: pd.DataFrame(
            {
                "mean_distance_m": lags,
                "gamma": variogram_value(truth, lags[:, None] * u[None, :]),
                "n_pairs": 1000,
            }
        )
        for name, u in directions.items()
    }
    fitted = fit_model(experimental, directions, 0.1, 1.0, 0.0, 30, 10.0, 200.0)
    # El experimental se estabiliza en 0.7 de la varianza: la meseta queda en el borde de la
    # banda (0.8) en vez de forzarse a 1, y la estructura sobrante desaparece o es chica.
    assert fitted.total_sill == pytest.approx(0.8, abs=0.01)
    assert all(s.sill > 0 for s in fitted.structures)


def test_fit_model_ties_directions_without_data_to_the_major_range() -> None:
    truth = VariogramModel(0.0, (Structure(1.0, 90.0, 90.0, 90.0),), 0.0)
    lags = np.arange(5.0, 200.0, 10.0)
    directions = _directions(0.0)
    full = pd.DataFrame(
        {
            "mean_distance_m": lags,
            "gamma": variogram_value(truth, lags[:, None] * directions["mayor"][None, :]),
            "n_pairs": 1000,
        }
    )
    empty = full.assign(n_pairs=0)
    fitted = fit_model(
        {"mayor": full, "menor": empty, "vertical": empty.head(2)},
        directions,
        0.0,
        1.0,
        0.0,
        30,
        10.0,
        200.0,
    )
    for s in fitted.structures:
        assert s.range_minor_m == s.range_major_m
        assert s.range_vertical_m == s.range_major_m


@pytest.mark.parametrize("azimuth", [0.0, 37.0, 90.0, 158.0])
def test_variogram_value_matches_gstools_for_horizontal_anisotropy(azimuth: float) -> None:
    gstools = pytest.importorskip("gstools")
    model = VariogramModel(
        0.15, (Structure(0.35, 40.0, 25.0, 10.0), Structure(0.5, 160.0, 90.0, 45.0)), azimuth
    )
    h = np.random.default_rng(2).uniform(-200, 200, size=(500, 3))
    reference = np.zeros(len(h))
    for s in model.structures:
        cov = gstools.Spherical(
            dim=3,
            var=s.sill,
            len_scale=[s.range_major_m, s.range_minor_m, s.range_vertical_m],
            # gstools: ángulo antihorario desde el este; aquí, azimut horario desde el norte.
            angles=[np.radians(90.0 - azimuth), 0.0, 0.0],
        )
        reference += cov.vario_spatial(h.T)
    reference += model.nugget
    np.testing.assert_allclose(variogram_value(model, h), reference, atol=1e-10)


def test_hermite_variances_recover_the_variance_and_the_lognormal_solution() -> None:
    values = np.random.default_rng(1).lognormal(0.0, 0.5, 4000)
    parts = hermite_variances(values, 60)
    assert parts.sum() == pytest.approx(values.var(), rel=0.01)
    # Lognormal: la parte de grado k es media² σ^(2k) / k!
    n = 200_001
    exact = np.exp(0.5 * norm.ppf((np.arange(1, n + 1) - 0.5) / n))
    mean2 = float(exact.mean()) ** 2
    expected = [mean2 * 0.25, mean2 * 0.25**2 / 2, mean2 * 0.25**3 / 6]
    np.testing.assert_allclose(hermite_variances(exact, 3), expected, rtol=0.01)


def test_grade_model_keeps_the_ranges_and_raises_the_nugget() -> None:
    values = np.random.default_rng(2).lognormal(0.0, 1.5, 3000)
    scores = VariogramModel(
        0.2, (Structure(0.3, 40.0, 30.0, 20.0), Structure(0.5, 200.0, 80.0, 60.0)), 30.0
    )
    model = grade_model(values, scores, 10.0, 200.0)
    assert model.azimuth_deg == 30.0
    assert model.total_sill == pytest.approx(values.var())
    ranges = {(s.range_major_m, s.range_minor_m, s.range_vertical_m) for s in model.structures}
    assert ranges <= {(40.0, 30.0, 20.0), (200.0, 80.0, 60.0)}
    # Una ley asimétrica pierde continuidad más rápido que sus normal scores.
    assert model.nugget / model.total_sill > 0.2
    parts = hermite_variances(values, 80)
    h = np.array([[0.0, 0.0, 15.0], [50.0, 0.0, 0.0], [0.0, 120.0, 0.0]])
    rho = 1 - variogram_value(scores, h)
    theory = values.var() - np.array([(parts * r ** np.arange(1, 81)).sum() for r in rho])
    np.testing.assert_allclose(variogram_value(model, h), theory, rtol=0.05)


def test_grade_model_of_a_gaussian_variable_is_its_own_variogram() -> None:
    values = 5 + 2 * normal_scores(np.arange(4000.0))
    scores = VariogramModel(0.6, (Structure(1.4, 100.0, 100.0, 50.0),), 0.0)  # meseta 2
    model = grade_model(values, scores, 10.0, 200.0)
    assert model.nugget == pytest.approx(0.3 * values.var(), rel=0.02)
    assert model.structures[0].sill == pytest.approx(0.7 * values.var(), rel=0.02)


def test_grade_model_without_structure_or_variance() -> None:
    values = np.random.default_rng(3).lognormal(size=100)
    nugget = grade_model(values, VariogramModel(1.0, (), 15.0), 10.0, 200.0)
    assert nugget.structures == ()
    assert nugget.azimuth_deg == 15.0
    assert nugget.nugget == pytest.approx(values.var())
    scores = VariogramModel(0.5, (Structure(0.5, 50.0, 50.0, 50.0),), 0.0)
    assert grade_model(np.full(20, 3.0), scores, 10.0, 200.0).total_sill == 0.0


@pytest.mark.parametrize(("tied", "rho"), [(0.6, 0.9), (0.6, 0.6), (0.3, 0.8), (0.0, 0.7)])
def test_untied_correlation_removes_the_noise_of_random_tie_breaking(
    tied: float, rho: float
) -> None:
    rng = np.random.default_rng(6)
    n = 100_000
    first = rng.normal(size=n)
    second = rho * first + np.sqrt(1 - rho**2) * rng.normal(size=n)
    grades = np.exp(np.concatenate([first, second]))
    grades = np.maximum(grades, np.quantile(grades, tied))  # límite de detección
    scores = normal_scores(grades, rng)
    seen = np.corrcoef(scores[:n], scores[n:])[0, 1]
    assert untied_correlation(grades, np.array([seen]))[0] == pytest.approx(rho, abs=0.015)
    # Y con ella el modelo bigaussiano da el variograma verdadero de la ley.
    gamma = ((grades[:n] - grades[n:]) ** 2).mean() / 2
    parts = hermite_variances(grades, 80)
    deduced = grades.var() - parts @ rho ** np.arange(1, 81)
    assert deduced == pytest.approx(gamma, rel=0.05)


def test_grade_model_does_not_inherit_the_nugget_of_the_ties() -> None:
    grades = np.exp(np.random.default_rng(7).normal(size=5000))
    grades = np.maximum(grades, np.quantile(grades, 0.6))
    scores = VariogramModel(0.4, (Structure(0.6, 100.0, 100.0, 50.0),))
    tied = grade_model(grades, scores, 10.0, 200.0)
    assert tied.nugget / tied.total_sill < 0.3  # con el ρ de los scores daría sobre 0.5
