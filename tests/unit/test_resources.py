"""Pruebas de clasificación y curvas tonelaje-ley (`minetwin.block_model.resources`)."""

from pathlib import Path

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from minetwin.block_model.resources import (
    CATEGORIES,
    GRAMS_PER_OZ,
    classify,
    grade_tonnage,
    hole_distances,
    moving_panel_error,
    panel_codes,
    panel_error,
)
from minetwin.config import (
    ClassificationConfig,
    find_project_root,
    load_resources_config,
)


def classification() -> ClassificationConfig:
    root = find_project_root(Path(__file__).parent)
    return load_resources_config(root / "configs" / "resources.yaml").classification


def test_hole_distances_use_one_distance_per_hole() -> None:
    # H0 tiene dos muestras cerca; H1 y H2 una cada uno.
    data = np.array([[0.0, 0, 0], [1.0, 0, 0], [10.0, 0, 0], [0.0, 30.0, 0]])
    holes = np.array([0, 0, 1, 2])
    out = hole_distances(np.array([[0.0, 0, 0], [0.0, 0, 500.0]]), data, holes, 3, 100.0)
    np.testing.assert_allclose(out[0], [0.0, 10.0, 30.0])
    assert np.isinf(out[1]).all()  # nada a menos de 100 m
    near = hole_distances(np.array([[0.0, 0, 0]]), data, holes, 3, 20.0)
    np.testing.assert_allclose(near[0], [0.0, 10.0, np.inf])


def test_panel_codes_group_blocks_by_production_panel() -> None:
    ijk = np.array([[0, 0, 0], [9, 9, 3], [10, 0, 0], [0, 0, 4]])
    codes = panel_codes(ijk, (10.0, 10.0, 5.0), (100.0, 100.0, 20.0))
    assert codes[0] == codes[1]
    assert len({int(codes[0]), int(codes[2]), int(codes[3])}) == 3


def test_panel_error_is_the_relative_half_width_of_the_interval() -> None:
    rng = np.random.default_rng(0)
    # Un panel de 2 bloques con toneladas distintas: el promedio va ponderado por tonelaje.
    values = np.vstack([rng.normal(10, 1, 20000), rng.normal(20, 1, 20000)])
    tonnes = np.array([1.0, 3.0])
    err = panel_error(values, tonnes, np.array([0, 0]), 0.90)
    mean = (10 + 3 * 20) / 4
    sd = np.sqrt((1 / 4) ** 2 + (3 / 4) ** 2)
    np.testing.assert_allclose(err, 1.645 * sd / mean, rtol=0.03)
    # Más bloques independientes por panel: menos error.
    many = rng.normal(10, 5, (400, 500))
    small = panel_error(many, np.ones(400), np.arange(400), 0.90).mean()
    large = panel_error(many, np.ones(400), np.repeat(np.arange(4), 100), 0.90).mean()
    assert large < small / 5
    zero = panel_error(np.zeros((1, 10)), np.ones(1), np.array([0]), 0.90)
    assert np.isinf(zero).all()  # sin ley media no hay error relativo


def test_moving_panel_error_does_not_depend_on_the_grid_origin() -> None:
    rng = np.random.default_rng(1)
    ijk = np.stack(np.meshgrid(np.arange(40), np.arange(40), [0], indexing="ij"), -1).reshape(-1, 3)
    values = rng.lognormal(0, 1, (len(ijk), 60))
    tonnes = np.ones(len(ijk))
    size, panel = (10.0, 10.0, 5.0), (100.0, 100.0, 20.0)
    here = moving_panel_error(values, tonnes, ijk, size, panel, 0.9)
    # Correr el modelo medio panel no cambia el error de ningún bloque.
    there = moving_panel_error(values, tonnes, ijk + np.array([5, 5, 2]), size, panel, 0.9)
    np.testing.assert_allclose(here, there)
    fixed = panel_error(values, tonnes, panel_codes(ijk, size, panel), 0.9)
    moved = panel_error(values, tonnes, panel_codes(ijk + np.array([5, 5, 2]), size, panel), 0.9)
    assert not np.allclose(fixed, moved)  # con una sola grilla sí cambia


def test_grade_tonnage_rejects_missing_grades() -> None:
    with pytest.raises(ValueError, match="sin valor"):
        grade_tonnage(
            np.array([[np.nan]]), np.ones(1), np.zeros(1, dtype=np.int64), 1, np.array([0.0, 1.0])
        )


def test_classify_requires_every_criterion() -> None:
    c = classification()
    spacing = np.array([20.0, 20.0, 20.0, 40.0, 40.0, 80.0, 80.0])
    nearest = np.array([10.0, 10.0, 10.0, 20.0, 20.0, 45.0, 70.0])
    holes = np.array([3, 2, 3, 3, 3, 1, 1])
    quarter = np.array([0.10, 0.10, 0.40, 0.40, 0.40, 0.9, 0.9])
    year = np.array([0.05, 0.05, 0.10, 0.10, 0.40, 0.9, 0.9])
    out = classify(spacing, nearest, holes, quarter, year, c)
    names = [CATEGORIES[k] for k in out]
    # Un trimestre dentro del ±15 % no basta si el año no lo está.
    only_quarter = classify(
        spacing[:1], nearest[:1], holes[:1], np.array([0.1]), np.array([0.4]), c
    )
    assert CATEGORIES[only_quarter[0]] == "Inferido"
    assert names == [
        "Medido",
        "Inferido",  # solo 2 sondajes: ni Medido ni Indicado
        "Indicado",  # el error trimestral no alcanza, el anual sí
        "Indicado",
        "Inferido",  # espaciamiento de Indicado pero demasiada incertidumbre
        "Inferido",
        "Sin clasificar",
    ]


def test_grade_tonnage_on_a_known_case() -> None:
    values = np.array([[1.0, 0.2], [3.0, 2.0], [0.4, 5.0]])  # g/t: 3 bloques × 2 realizaciones
    tonnes = np.array([100.0, 200.0, 300.0])
    t, m = grade_tonnage(values, tonnes, np.array([0, 0, 1]), 2, np.array([0.0, 0.5, 2.0]))
    assert t.shape == m.shape == (2, 3, 2)
    np.testing.assert_allclose(t[0, :, 0], [300.0, 300.0, 200.0])
    np.testing.assert_allclose(t[0, :, 1], [300.0, 200.0, 200.0])  # el corte se incluye (2.0 ≥ 2)
    np.testing.assert_allclose(m[0, :, 0], np.array([700.0, 700.0, 600.0]) / GRAMS_PER_OZ)
    np.testing.assert_allclose(t[1, :, 0], [300.0, 0.0, 0.0])
    np.testing.assert_allclose(m[1, :, 1], np.array([1500.0] * 3) / GRAMS_PER_OZ)


def test_grade_tonnage_ignores_grades_below_the_first_cutoff() -> None:
    t, m = grade_tonnage(
        np.array([[-0.1], [1.0]]), np.ones(2), np.zeros(2, dtype=np.int64), 1, np.array([0.0, 0.5])
    )
    np.testing.assert_allclose(t[0, :, 0], [1.0, 1.0])
    np.testing.assert_allclose(m[0, :, 0], 1.0 / GRAMS_PER_OZ)


@settings(max_examples=40, deadline=None)
@given(st.integers(0, 10_000))
def test_tonnage_never_grows_and_grade_never_falls_with_the_cutoff(seed: int) -> None:
    """PLAN §9.3: tonelaje monótono decreciente con la ley de corte."""
    rng = np.random.default_rng(seed)
    values = rng.lognormal(-1, 1.2, (50, 3))
    tonnes = rng.uniform(1, 5, 50)
    cutoffs = np.array([0.0, 0.1, 0.5, 1.0, 2.0, 4.0])
    t, m = grade_tonnage(values, tonnes, rng.integers(0, 2, 50), 2, cutoffs)
    assert np.all(np.diff(t, axis=1) <= 1e-9)
    assert np.all(np.diff(m, axis=1) <= 1e-9)
    both = (t[:, 1:] > 0) & (t[:, :-1] > 0)
    before = (m[:, :-1] / np.where(t[:, :-1] > 0, t[:, :-1], 1.0))[both]
    after = (m[:, 1:] / np.where(t[:, 1:] > 0, t[:, 1:], 1.0))[both]
    assert np.all(after >= before - 1e-9)
    np.testing.assert_allclose(t[:, 0].sum(axis=0), tonnes.sum())


def test_panel_error_rejects_mismatched_input() -> None:
    with pytest.raises(ValueError, match="toneladas"):
        panel_error(np.zeros((2, 3)), np.ones(3), np.zeros(2, dtype=np.int64), 0.9)
