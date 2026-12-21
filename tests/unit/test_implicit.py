"""Pruebas del modelamiento implícito de sólidos de dominio (`minetwin.geology.implicit`)."""

import numpy as np
import pandas as pd
import pytest

from minetwin.config import SolidsConfig
from minetwin.geology.implicit import (
    Grid,
    build_solids,
    cross_validate,
    extract_solid,
    fit_fields,
    group_folds,
    make_grid,
    pad_groups,
    partition_level,
    signed_distances,
    smooth_mesh,
)

CONFIG = SolidsConfig(
    cell_m=5.0,
    cap_m=20.0,
    mask_m=15.0,
    kernel="linear",
    neighbors=16,
    smoothing=0.0,
    folds=3,
    pad_m=0.0,
    mesh_smoothing=0,
)


def hole(hole_id: str, blocks: list[tuple[float, float, str]], step: float = 2.0) -> pd.DataFrame:
    """Muestras de `step` m de un sondaje a partir de bloques `(desde, hasta, dominio)`."""
    rows = []
    for top, bottom, domain in blocks:
        for start in np.arange(top, bottom, step):
            rows.append((hole_id, float(start), float(min(start + step, bottom)), domain))
    return pd.DataFrame(rows, columns=["hole_id", "depth_from", "depth_to", "domain"])


def test_signed_distance_is_negative_inside_and_measured_to_the_nearest_contact() -> None:
    samples = hole("H1", [(0, 10, "A"), (10, 20, "B"), (20, 40, "A")])
    dist = signed_distances(samples, ["A", "B"], cap_m=12.0)
    mids = (samples["depth_from"] + samples["depth_to"]).to_numpy() / 2
    a, b = dist[:, 0], dist[:, 1]
    # Muestra en 1 m (A): contacto A|B en 10 m → −9; el borde del collar no cuenta.
    assert a[mids == 1][0] == pytest.approx(-9.0)
    assert b[mids == 1][0] == pytest.approx(9.0)
    # Muestra en 15 m (B): contactos en 10 y 20 m.
    assert b[mids == 15][0] == pytest.approx(-5.0)
    assert a[mids == 15][0] == pytest.approx(5.0)
    # Muestra en 39 m (A): 19 m al contacto, truncado en 12.
    assert a[mids == 39][0] == pytest.approx(-12.0)
    assert b[mids == 39][0] == pytest.approx(12.0)


def test_signed_distance_without_contacts_is_the_cap() -> None:
    samples = pd.concat([hole("H1", [(0, 8, "A")]), hole("H2", [(0, 8, "B")])])
    dist = signed_distances(samples, ["A", "B", "C"], cap_m=30.0)
    in_h1 = (samples["hole_id"] == "H1").to_numpy()
    assert (dist[in_h1, 0] == -30).all()
    assert (dist[in_h1, 1] == 30).all()
    assert (dist[~in_h1, 0] == 30).all()
    assert (dist[:, 2] == 30).all()  # dominio sin muestras


def test_signed_distance_keeps_the_input_order() -> None:
    samples = hole("H1", [(0, 10, "A"), (10, 20, "B")])
    shuffled = samples.sample(frac=1.0, random_state=3)
    expected = signed_distances(samples, ["A", "B"], cap_m=50.0)
    got = signed_distances(shuffled, ["A", "B"], cap_m=50.0)
    np.testing.assert_allclose(got, expected[shuffled.index.to_numpy()])


def test_signed_distance_rejects_unknown_or_missing_domains() -> None:
    samples = hole("H1", [(0, 4, "A"), (4, 8, "Z")])
    with pytest.raises(ValueError, match="Z"):
        signed_distances(samples, ["A"], cap_m=10.0)
    samples.loc[0, "domain"] = None
    with pytest.raises(ValueError, match="nulo"):
        signed_distances(samples, ["A", "Z"], cap_m=10.0)


def test_grid_covers_the_points_with_padding() -> None:
    points = np.array([[0.0, 0.0, 0.0], [12.0, 7.0, 3.0]])
    grid = make_grid(points, cell_m=5.0, pad_m=5.0)
    centres = grid.points()
    assert grid.shape == (5, 4, 3)
    assert len(centres) == 5 * 4 * 3
    assert (centres.min(axis=0) <= points.min(axis=0) - 5.0 + 1e-9).all()
    assert (centres.max(axis=0) >= points.max(axis=0) + 5.0 - 5.0).all()
    np.testing.assert_allclose(centres[0], grid.origin)
    np.testing.assert_allclose(centres[1] - centres[0], [0.0, 0.0, 5.0])  # orden 'ij': z más rápido


def test_fit_fields_interpolates_exactly_without_smoothing() -> None:
    rng = np.random.default_rng(0)
    points = rng.uniform(0, 100, size=(200, 3))
    values = np.column_stack([points @ [0.3, -0.2, 0.1], points[:, 2] - 50])
    fitted = fit_fields(points, values, points[:20], CONFIG)
    np.testing.assert_allclose(fitted, values[:20], atol=1e-6)


def sphere_level(grid: Grid, centre: np.ndarray, radius: float) -> np.ndarray:
    distance = np.linalg.norm(grid.points() - centre, axis=1) - radius
    return np.asarray(distance, dtype=np.float64).reshape(grid.shape)


def test_extract_solid_of_a_sphere_is_closed_with_its_volume() -> None:
    grid = Grid(origin=np.array([0.0, 0.0, 0.0]), cell_m=2.0, shape=(30, 30, 30))
    level = sphere_level(grid, np.array([29.0, 29.0, 29.0]), 20.0)
    mesh = extract_solid(level, grid)
    assert mesh.volume() == pytest.approx(4 / 3 * np.pi * 20.0**3, rel=0.03)
    assert np.linalg.norm(mesh.vertices - 29.0, axis=1) == pytest.approx(20.0, abs=1.0)


def test_extract_solid_closes_bodies_cut_by_the_grid_border() -> None:
    grid = Grid(origin=np.array([0.0, 0.0, 0.0]), cell_m=1.0, shape=(10, 10, 10))
    level = np.full(grid.shape, -1.0)  # todo adentro: un cubo cerrado por el relleno
    mesh = extract_solid(level, grid)
    assert mesh.volume() == pytest.approx(10.0**3, rel=0.15)


def test_extract_solid_is_empty_when_the_domain_is_absent() -> None:
    grid = Grid(origin=np.zeros(3), cell_m=1.0, shape=(4, 4, 4))
    mesh = extract_solid(np.ones(grid.shape), grid)
    assert (mesh.n_vertices, mesh.n_faces) == (0, 0)


def test_partition_level_assigns_each_cell_to_one_domain() -> None:
    fields = np.array([[-5.0, 3.0, 10.0], [4.0, -1.0, 2.0], [6.0, 6.0, 6.0], [1.0, 2.0, 3.0]])
    mask = np.array([True, True, True, False])
    levels = np.column_stack([partition_level(fields, j, mask, cap_m=20.0) for j in range(3)])
    inside = levels < 0
    assert inside[:3].sum(axis=1).tolist() == [1, 1, 0]  # empate: ningún dominio gana
    assert not inside[3].any()  # fuera del volumen modelado
    assert levels[0, 0] == pytest.approx(-8.0)


def test_group_folds_keep_each_group_together_and_are_reproducible() -> None:
    holes = np.repeat([f"H{i}" for i in range(10)], 5)
    folds = group_folds(holes, folds=3, seed=7)
    assert (pd.Series(folds).groupby(holes).nunique() == 1).all()
    counts = pd.Series(folds).groupby(holes).first().value_counts()
    assert sorted(counts.tolist()) == [3, 3, 4]
    np.testing.assert_array_equal(folds, group_folds(holes, folds=3, seed=7))
    with pytest.raises(ValueError, match="plataformas"):
        group_folds(np.array(["H1", "H1"]), folds=3, seed=7)


def test_pad_groups_join_fan_holes_from_one_collar_transitively() -> None:
    rows = [
        # Abanico: tres sondajes desde collares a 4 m, 4 m (cadena) del anterior.
        ("A1", 0.0, 0.0, 0.0, 100.0),
        ("A1", 10.0, 5.0, 0.0, 90.0),
        ("A2", 0.0, 4.0, 0.0, 100.0),
        ("A3", 0.0, 8.0, 0.0, 100.0),
        ("B1", 0.0, 50.0, 0.0, 100.0),
    ]
    samples = pd.DataFrame(rows, columns=["hole_id", "depth_from", "x_mid", "y_mid", "z_mid"])
    pads = pad_groups(samples, pad_m=5.0)
    assert len(set(pads[:4])) == 1  # A1, A2 y A3 en la misma plataforma (A1–A3 por cadena)
    assert pads[4] != pads[0]
    assert len(set(pad_groups(samples, pad_m=0.0))) == 4  # cada sondaje solo


def test_fit_fields_needs_four_samples() -> None:
    points = np.eye(3)
    with pytest.raises(ValueError, match="4 muestras"):
        fit_fields(points, np.ones((3, 1)), points, CONFIG)


def layered_samples() -> tuple[pd.DataFrame, np.ndarray]:
    """Sondajes verticales en grilla de 10 m: A arriba de la cota 50, B abajo."""
    frames, coords = [], []
    for i, (x, y) in enumerate((x, y) for x in range(0, 60, 10) for y in range(0, 60, 10)):
        h = hole(f"H{i:02d}", [(0, 40 + (x % 20) / 10, "A"), (40 + (x % 20) / 10, 80, "B")])
        mid = (h["depth_from"] + h["depth_to"]).to_numpy() / 2
        coords.append(np.column_stack([np.full(len(h), x), np.full(len(h), y), 90.0 - mid]))
        frames.append(h)
    return pd.concat(frames, ignore_index=True), np.vstack(coords).astype(float)


def test_cross_validate_recovers_a_layered_model() -> None:
    samples, points = layered_samples()
    dist = signed_distances(samples, ["A", "B"], CONFIG.cap_m)
    pred_rbf, pred_nn = cross_validate(points, dist, samples["hole_id"].to_numpy(), CONFIG, seed=1)
    truth = samples["domain"].map({"A": 0, "B": 1}).to_numpy()
    assert (pred_rbf == truth).mean() > 0.95
    assert (pred_nn == truth).mean() > 0.9


def test_build_solids_splits_the_volume_between_domains() -> None:
    samples, points = layered_samples()
    samples[["x_mid", "y_mid", "z_mid"]] = points
    result = build_solids(samples, ["A", "B", "C"], CONFIG, seed=1)
    summary = result.summary.set_index("domain")
    assert list(summary.index) == ["A", "B", "C"]
    assert summary.loc["A", "volume_m3"] == pytest.approx(summary.loc["B", "volume_m3"], rel=0.2)
    assert summary.loc["C", "volume_m3"] == 0
    assert result.meshes["C"].n_faces == 0
    assert result.meshes["A"].volume() == pytest.approx(summary.loc["A", "volume_m3"], rel=0.25)
    assert summary.loc["A", "sample_m"] == pytest.approx(36 * 40.0, rel=0.05)
    assert summary["cv_accuracy"].between(0.9, 1.0).loc[["A", "B"]].all()
    assert summary["cv_accuracy"].isna().loc["C"]
    assert result.overall["cv_accuracy"] > 0.95
    assert set(result.overall) == {
        "cv_accuracy",
        "nn_accuracy",
        "cv_balanced",
        "nn_balanced",
        "pads",
        "folds",
        "modelled_m3",
        "cells",
    }
    assert result.overall["pads"] == 36
    assert result.overall["cv_balanced"] == pytest.approx(
        summary.loc[["A", "B"], "cv_accuracy"].mean()
    )
    assert result.overall["folds"] == CONFIG.folds
    # Las mallas están en coordenadas del proyecto, dentro de la envolvente de las muestras.
    vertices = result.meshes["A"].vertices
    assert vertices[:, 2].max() <= points[:, 2].max() + CONFIG.mask_m + CONFIG.cell_m


def test_build_solids_returns_the_partition_cells() -> None:
    samples, points = layered_samples()
    samples[["x_mid", "y_mid", "z_mid"]] = points
    result = build_solids(samples, ["A", "B", "C"], CONFIG, seed=1)
    cells = result.cells
    assert list(cells.columns) == ["ix", "iy", "iz", "x", "y", "z", "domain"]
    assert len(cells) == result.overall["cells"]
    counts = cells["domain"].value_counts()
    summary = result.summary.set_index("domain")
    assert counts["A"] == summary.loc["A", "cells"]
    assert counts["B"] == summary.loc["B", "cells"]
    assert "C" not in counts
    # El centro de cada celda sale de sus índices y de la grilla.
    grid = result.grid
    expected = grid.origin + grid.cell_m * cells[["ix", "iy", "iz"]].to_numpy()
    np.testing.assert_allclose(cells[["x", "y", "z"]].to_numpy(), expected)
    assert not cells.duplicated(["ix", "iy", "iz"]).any()


def test_build_solids_with_few_holes_uses_fewer_folds_or_skips_validation() -> None:
    samples, points = layered_samples()
    samples[["x_mid", "y_mid", "z_mid"]] = points
    two = samples["hole_id"].isin(["H00", "H07"]).to_numpy()
    result = build_solids(samples[two], ["A", "B"], CONFIG, seed=1)
    assert result.overall["folds"] == 2
    one = (samples["hole_id"] == "H07").to_numpy()
    single = build_solids(samples[one], ["A", "B"], CONFIG, seed=1)
    assert single.overall["folds"] == 0
    assert np.isnan(single.overall["cv_accuracy"])
    assert single.summary["cv_accuracy"].isna().all()


def test_smooth_mesh_rounds_a_blocky_sphere_and_keeps_its_volume() -> None:
    grid = Grid(origin=np.zeros(3), cell_m=4.0, shape=(16, 16, 16))
    blocky = extract_solid(np.sign(sphere_level(grid, np.array([30.0, 30.0, 30.0]), 22.0)), grid)
    smooth = smooth_mesh(blocky, iterations=20)
    np.testing.assert_array_equal(smooth.faces, blocky.faces)
    assert smooth.volume() == pytest.approx(blocky.volume(), rel=0.05)
    assert smooth.area() < blocky.area()
    radii = np.linalg.norm(smooth.vertices - 30.0, axis=1)
    assert radii.std() < np.linalg.norm(blocky.vertices - 30.0, axis=1).std()


def test_smooth_mesh_with_no_iterations_or_empty_mesh_is_unchanged() -> None:
    grid = Grid(origin=np.zeros(3), cell_m=2.0, shape=(10, 10, 10))
    mesh = extract_solid(sphere_level(grid, np.array([9.0, 9.0, 9.0]), 6.0), grid)
    np.testing.assert_array_equal(smooth_mesh(mesh, iterations=0).vertices, mesh.vertices)
    empty = extract_solid(np.ones(grid.shape), grid)
    assert smooth_mesh(empty, iterations=5).n_vertices == 0


def test_build_solids_skips_validation_when_a_fold_would_have_too_few_samples() -> None:
    samples, points = layered_samples()
    samples[["x_mid", "y_mid", "z_mid"]] = points
    # H07 aporta 2 muestras: el ajuste sin H00 tendría menos de 4.
    tiny = pd.concat(
        [samples[samples["hole_id"] == "H00"], samples[samples["hole_id"] == "H07"].head(2)]
    )
    result = build_solids(tiny, ["A", "B"], CONFIG, seed=1)
    assert result.overall["folds"] == 0
    assert np.isnan(result.overall["cv_accuracy"])
