import json
import os
import subprocess
import sys

import numpy as np
import pytest

from minetwin.config import SearchConfig
from minetwin.geostats.kriging import (
    KRIGING_COLUMNS,
    block_variance,
    discretization_offsets,
    find_candidates,
    krige,
    krige_columns,
    search_radii,
)
from minetwin.geostats.variography import Structure, VariogramModel, variogram_value

ISO = VariogramModel(0.2, (Structure(0.8, 60.0, 60.0, 60.0),))
WIDE = SearchConfig(
    max_radius_m=500.0,
    min_samples=1,
    max_samples=200,
    max_per_octant=200,
    max_per_hole=200,
    candidates=200,
)


def scattered(n: int = 40, seed: int = 0, half: float = 20.0) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    points = rng.uniform(-half, half, size=(n, 3)) * np.array([1.0, 1.0, 0.5])
    values = np.sin(points[:, 0] / 10.0) + 0.3 * points[:, 1] / half + rng.normal(0, 0.1, n)
    return points, values


def holes_of(n: int) -> np.ndarray:
    return np.arange(n, dtype=np.int64)


POINT = np.zeros((1, 3))


def test_discretization_offsets_are_centred_inside_the_block() -> None:
    offsets = discretization_offsets((10.0, 10.0, 5.0), (3, 3, 2))
    assert offsets.shape == (18, 3)
    np.testing.assert_allclose(offsets.mean(axis=0), 0.0, atol=1e-12)
    assert np.all(np.abs(offsets) < np.array([5.0, 5.0, 2.5]))
    np.testing.assert_allclose(np.unique(offsets[:, 2]), [-1.25, 1.25])
    np.testing.assert_allclose(discretization_offsets((10.0, 10.0, 5.0), (1, 1, 1)), POINT)


def test_search_radii_take_the_longest_structure_and_the_cap() -> None:
    model = VariogramModel(0.1, (Structure(0.3, 30, 20, 5), Structure(0.6, 300, 90, 40)), 45.0)
    np.testing.assert_allclose(search_radii(model, 200.0), [200.0, 90.0, 40.0])


def test_find_candidates_uses_the_anisotropic_distance() -> None:
    # Eje mayor al este (azimut 90): un dato a 50 m al este entra, uno a 50 m al norte no.
    model = VariogramModel(0.0, (Structure(1.0, 100.0, 20.0, 10.0),), 90.0)
    data = np.array([[50.0, 0.0, 0.0], [0.0, 50.0, 0.0], [0.0, 6.0, 0.0]])
    idx, dist = find_candidates(data, POINT, model, search_radii(model, 500.0), 3)
    assert idx.shape == (1, 3)
    assert list(idx[0]) == [2, 0, -1]  # ordenados por distancia anisótropa: 0.3 y 0.5
    np.testing.assert_allclose(dist[0, :2], [0.3, 0.5])
    assert np.isinf(dist[0, 2])


def test_block_variance_is_the_sill_for_a_point_and_lower_for_a_block() -> None:
    assert block_variance(ISO, POINT) == pytest.approx(ISO.total_sill)
    offsets = discretization_offsets((10.0, 10.0, 5.0), (3, 3, 2))
    h = offsets[:, None, :] - offsets[None, :, :]
    expected = ISO.total_sill - variogram_value(ISO, h.reshape(-1, 3)).mean()
    assert block_variance(ISO, offsets) == pytest.approx(expected)
    assert block_variance(ISO, offsets) < ISO.total_sill


def test_krige_returns_one_row_per_target_with_its_columns() -> None:
    points, values = scattered()
    targets = np.array([[0.0, 0.0, 0.0], [5.0, -3.0, 1.0]])
    out = krige(points, values, holes_of(len(values)), targets, ISO, POINT, WIDE, mean=0.0)
    assert list(out.columns) == list(KRIGING_COLUMNS)
    assert len(out) == 2
    assert (out["n_samples"] == len(values)).all()


def test_ordinary_kriging_is_unbiased_and_simple_kriging_honours_the_mean() -> None:
    points, values = scattered()
    targets = np.array([[1.0, 2.0, 0.5], [-8.0, 4.0, -2.0]])
    holes = holes_of(len(values))
    base = krige(points, values, holes, targets, ISO, POINT, WIDE, mean=0.0)
    shifted = krige(points, values + 7.0, holes, targets, ISO, POINT, WIDE, mean=0.0)
    # Pesos OK que suman 1: sumar una constante a los datos la suma a la estimación.
    np.testing.assert_allclose(shifted["ok"], base["ok"] + 7.0)
    constant = krige(points, np.full(len(values), 3.0), holes, targets, ISO, POINT, WIDE, 3.0)
    np.testing.assert_allclose(constant["sk"], 3.0)
    np.testing.assert_allclose(constant["ok"], 3.0)


def test_kriging_variances_are_non_negative_and_sk_is_not_above_ok() -> None:
    points, values = scattered(seed=3)
    rng = np.random.default_rng(9)
    targets = rng.uniform(-25, 25, size=(30, 3))
    out = krige(points, values, holes_of(len(values)), targets, ISO, POINT, WIDE, mean=0.0)
    assert (out["ok_var"] >= -1e-10).all()
    assert (out["sk_var"] >= -1e-10).all()
    assert (out["sk_var"] <= out["ok_var"] + 1e-10).all()  # SK conoce la media
    assert (out["efficiency"] <= 1.0 + 1e-12).all()
    # Pendiente = λᵀc̄ / (λᵀc̄ − μ), con λᵀc̄ = C̄(V,V) − σ²_OK − μ.
    reduction = ISO.total_sill - out["ok_var"] - out["lagrange"]
    np.testing.assert_allclose(out["slope"], reduction / (reduction - out["lagrange"]))
    assert (out.loc[out["lagrange"] <= 0, "slope"] <= 1.0 + 1e-12).all()


def test_point_kriging_is_exact_at_a_datum_even_with_nugget() -> None:
    points, values = scattered()
    target = points[[5]]
    out = krige(points, values, holes_of(len(values)), target, ISO, POINT, WIDE, mean=0.0)
    assert out["ok"].iloc[0] == pytest.approx(values[5])
    assert out["sk"].iloc[0] == pytest.approx(values[5])
    assert out["ok_var"].iloc[0] == pytest.approx(0.0, abs=1e-9)


def test_block_estimate_is_the_mean_of_point_estimates() -> None:
    points, values = scattered(seed=4)
    holes = holes_of(len(values))
    offsets = discretization_offsets((10.0, 10.0, 5.0), (3, 3, 2))
    centre = np.array([[2.0, -1.0, 0.0]])
    block = krige(points, values, holes, centre, ISO, offsets, WIDE, mean=0.1)
    pointwise = krige(points, values, holes, centre + offsets, ISO, POINT, WIDE, mean=0.1)
    assert block["ok"].iloc[0] == pytest.approx(pointwise["ok"].mean())
    assert block["sk"].iloc[0] == pytest.approx(pointwise["sk"].mean())
    assert block["ok_var"].iloc[0] < pointwise["ok_var"].mean()


def test_targets_without_enough_samples_are_left_empty() -> None:
    points, values = scattered()
    far = np.array([[5000.0, 0.0, 0.0]])
    out = krige(points, values, holes_of(len(values)), far, ISO, POINT, WIDE, mean=0.0)
    assert np.isnan(out["ok"].iloc[0])
    assert np.isnan(out["sk_var"].iloc[0])
    assert out["n_samples"].iloc[0] == 0
    strict = WIDE.model_copy(update={"min_samples": 50})
    out = krige(points, values, holes_of(len(values)), POINT, ISO, POINT, strict, mean=0.0)
    assert np.isnan(out["ok"].iloc[0])


def test_octant_and_hole_limits_cap_the_neighbourhood() -> None:
    # 10 datos en el octante (+, +, +) de un mismo sondaje y 1 en cada uno de los otros 7.
    rng = np.random.default_rng(1)
    crowded = rng.uniform(1.0, 10.0, size=(10, 3))
    signs = np.array([[sx, sy, sz] for sx in (1, -1) for sy in (1, -1) for sz in (1, -1)])[1:]
    others = 5.0 * signs
    points = np.vstack([crowded, others])
    values = rng.normal(size=len(points))
    holes = np.array([0] * 10 + list(range(1, 8)), dtype=np.int64)
    octant = WIDE.model_copy(update={"max_per_octant": 3})
    out = krige(points, values, holes, POINT, ISO, POINT, octant, mean=0.0)
    assert out["n_samples"].iloc[0] == 3 + 7
    assert out["n_octants"].iloc[0] == 8
    per_hole = WIDE.model_copy(update={"max_per_hole": 2})
    out = krige(points, values, holes, POINT, ISO, POINT, per_hole, mean=0.0)
    assert out["n_samples"].iloc[0] == 2 + 7
    assert out["n_holes"].iloc[0] == 8
    total = WIDE.model_copy(update={"max_samples": 5})
    out = krige(points, values, holes, POINT, ISO, POINT, total, mean=0.0)
    assert out["n_samples"].iloc[0] == 5


def test_duplicate_samples_make_a_singular_system_that_is_left_empty() -> None:
    points = np.array([[1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [-1.0, 0.0, 0.0]])
    no_nugget = VariogramModel(0.0, (Structure(1.0, 50.0, 50.0, 50.0),))
    out = krige(points, np.array([1.0, 2.0, 3.0]), holes_of(3), POINT, no_nugget, POINT, WIDE, 0.0)
    assert np.isnan(out["ok"].iloc[0])
    assert out["n_samples"].iloc[0] == 3


def test_without_data_nothing_is_estimated() -> None:
    empty = np.zeros((0, 3))
    out = krige(empty, np.zeros(0), holes_of(0), POINT, ISO, POINT, WIDE, mean=0.0)
    assert out["n_samples"].iloc[0] == 0
    assert np.isnan(out["ok"].iloc[0])


def test_krige_columns_share_the_weights_of_ordinary_kriging() -> None:
    points, values = scattered(seed=13)
    holes = holes_of(len(values))
    targets = np.random.default_rng(14).uniform(-20, 20, size=(9, 3))
    offsets = discretization_offsets((10.0, 10.0, 5.0), (3, 3, 2))
    columns = np.column_stack([values, 2 * values + 1, (values > 0).astype(float)])
    frame, estimates = krige_columns(points, columns, holes, targets, ISO, offsets, WIDE)
    assert estimates.shape == (9, 3)
    single = krige(points, values, holes, targets, ISO, offsets, WIDE, mean=0.0)
    np.testing.assert_allclose(estimates[:, 0], single["ok"])
    np.testing.assert_allclose(frame["ok"], single["ok"])
    np.testing.assert_allclose(estimates[:, 1], 2 * single["ok"] + 1)  # pesos que suman 1
    indicator = krige(points, columns[:, 2], holes, targets, ISO, offsets, WIDE, mean=0.0)
    np.testing.assert_allclose(estimates[:, 2], indicator["ok"])
    far = np.array([[5000.0, 0.0, 0.0]])
    _, empty = krige_columns(points, columns, holes, far, ISO, offsets, WIDE)
    assert np.isnan(empty).all()


def test_batches_give_the_same_result() -> None:
    points, values = scattered()
    targets = np.random.default_rng(2).uniform(-20, 20, size=(25, 3))
    holes = holes_of(len(values))
    whole = krige(points, values, holes, targets, ISO, POINT, WIDE, mean=0.0)
    batched = krige(points, values, holes, targets, ISO, POINT, WIDE, mean=0.0, batch=7)
    np.testing.assert_allclose(whole.to_numpy(float), batched.to_numpy(float))


def test_ordinary_kriging_matches_pykrige() -> None:
    pykrige = pytest.importorskip("pykrige.ok3d")
    points, values = scattered(n=50, seed=5)
    targets = np.random.default_rng(6).uniform(-18, 18, size=(20, 3))
    out = krige(points, values, holes_of(len(values)), targets, ISO, POINT, WIDE, mean=0.0)
    reference = pykrige.OrdinaryKriging3D(
        points[:, 0],
        points[:, 1],
        points[:, 2],
        values,
        variogram_model="spherical",
        variogram_parameters={"psill": 0.8, "range": 60.0, "nugget": 0.2},
    )
    estimate, variance = reference.execute("points", targets[:, 0], targets[:, 1], targets[:, 2])
    np.testing.assert_allclose(out["ok"], np.asarray(estimate), rtol=1e-8, atol=1e-10)
    np.testing.assert_allclose(out["ok_var"], np.asarray(variance), rtol=1e-8, atol=1e-10)


@pytest.mark.parametrize("azimuth", [0.0, 30.0, 125.0])
def test_ordinary_and_simple_kriging_match_gstools_with_anisotropy(azimuth: float) -> None:
    gstools = pytest.importorskip("gstools")
    model = VariogramModel(0.15, (Structure(0.85, 200.0, 120.0, 60.0),), azimuth)
    points, values = scattered(n=45, seed=7)
    targets = np.random.default_rng(8).uniform(-18, 18, size=(15, 3)) * np.array([1, 1, 0.5])
    out = krige(points, values, holes_of(len(values)), targets, model, POINT, WIDE, mean=0.25)
    cov = gstools.Spherical(
        dim=3,
        var=0.85,
        len_scale=[200.0, 120.0, 60.0],
        nugget=0.15,
        # gstools: ángulo antihorario desde el este; aquí, azimut horario desde el norte.
        angles=[np.radians(90.0 - azimuth), 0.0, 0.0],
    )
    ordinary = gstools.krige.Ordinary(cov, points.T, values, exact=True)
    ok, ok_var = ordinary(targets.T, return_var=True)
    simple = gstools.krige.Simple(cov, points.T, values, mean=0.25, exact=True)
    sk, sk_var = simple(targets.T, return_var=True)
    np.testing.assert_allclose(out["ok"], ok, rtol=1e-7, atol=1e-9)
    np.testing.assert_allclose(out["ok_var"], ok_var, rtol=1e-7, atol=1e-9)
    np.testing.assert_allclose(out["sk"], sk, rtol=1e-7, atol=1e-9)
    np.testing.assert_allclose(out["sk_var"], sk_var, rtol=1e-7, atol=1e-9)


@pytest.mark.slow
def test_compiled_kernel_matches_the_python_kernel() -> None:
    """Compila el núcleo con numba en un subproceso y compara con la versión sin compilar."""
    points, values = scattered(n=30, seed=11)
    holes = np.arange(30, dtype=np.int64) // 3
    targets = np.random.default_rng(12).uniform(-15, 15, size=(12, 3))
    offsets = discretization_offsets((10.0, 10.0, 5.0), (3, 3, 2))
    search = WIDE.model_copy(update={"max_per_octant": 3, "max_per_hole": 2, "max_samples": 12})
    model = VariogramModel(0.1, (Structure(0.4, 20, 15, 8), Structure(0.5, 90, 60, 30)), 40.0)
    expected = krige(points, values, holes, targets, model, offsets, search, mean=0.3)
    script = (
        "import json, sys, numpy as np\n"
        "from minetwin.config import SearchConfig\n"
        "from minetwin.geostats.kriging import krige\n"
        "from minetwin.geostats.variography import VariogramModel\n"
        "a = json.loads(sys.stdin.read())\n"
        "out = krige(np.array(a['p']), np.array(a['v']), np.array(a['h'], dtype=np.int64),\n"
        "    np.array(a['t']), VariogramModel.from_dict(a['m']), np.array(a['o']),\n"
        "    SearchConfig(**a['s']), mean=0.3)\n"
        "print(json.dumps(out.to_numpy(float).tolist()))\n"
    )
    payload = json.dumps(
        {
            "p": points.tolist(),
            "v": values.tolist(),
            "h": holes.tolist(),
            "t": targets.tolist(),
            "m": model.to_dict(),
            "o": offsets.tolist(),
            "s": search.model_dump(),
        }
    )
    env = {k: v for k, v in os.environ.items() if k != "NUMBA_DISABLE_JIT"}
    done = subprocess.run(
        [sys.executable, "-c", script],
        input=payload,
        capture_output=True,
        text=True,
        env=env,
        check=True,
        timeout=600,
    )
    compiled = np.array(json.loads(done.stdout), dtype=float)
    np.testing.assert_allclose(compiled, expected.to_numpy(float), rtol=1e-9, atol=1e-12)
