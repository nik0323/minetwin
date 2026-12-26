"""Vistas de la variografía para la web (tarea 9.3)."""

import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.geostats.variography_io import MODELS_TABLE, build_variography, tables
from minetwin.geostats.variography_views import (
    FAN_COLUMNS,
    SECTION_COLUMNS,
    TABLES,
    build_views,
    domain_views,
    main,
)
from tests.fixtures.pipeline import ROOT
from tests.unit.test_variography_io import composites, config


def test_the_fan_repeats_the_directions_of_the_fit() -> None:
    """Mismos datos y parámetros: en sus dos ejes, el abanico es el experimental del ajuste."""
    ns = build_variography(composites(), config(), 7)[1]
    fan, _ = build_views(composites(), {"A": ns.model.azimuth_deg}, config(), 7)
    assert fan["azimuth_deg"].nunique() == 12
    by_direction = dict(list(ns.experimental[ns.experimental["n_pairs"] > 0].groupby("direction")))
    for name, turn in (("mayor", 0.0), ("menor", 90.0)):
        azimuth = (ns.model.azimuth_deg + turn) % 180
        found = fan[fan["azimuth_deg"] == azimuth]
        expected = by_direction[name]
        for column in ("mean_distance_m", "gamma", "n_pairs"):
            np.testing.assert_allclose(found[column], expected[column], err_msg=column)


def test_sections_are_symmetric_and_cover_both_planes() -> None:
    # Fuera de una grilla regular: una distancia justo en el borde cae en una celda distinta en −h.
    data, axes = composites(), ["x_mid", "y_mid", "z_mid"]
    data[axes] += np.random.default_rng(1).uniform(-0.5, 0.5, (len(data), 3))
    _, sections = build_views(data, {"A": 0.0}, config(), 7)
    assert set(sections["plane"]) == {"mayor", "menor"}
    for _, plane in sections.groupby("plane"):
        cells = plane.set_index(["along_m", "up_m"])["gamma"]
        for along, up in cells.index:
            assert cells[(along, up)] == pytest.approx(cells[(-along, -up)])


def test_without_models_the_tables_are_empty_with_columns() -> None:
    fan, sections = build_views(composites(), {}, config(), 7)
    assert list(fan.columns) == list(FAN_COLUMNS)
    assert list(sections.columns) == list(SECTION_COLUMNS)


def test_main_writes_the_tables(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pyproject.toml").touch()
    (tmp_path / "configs").mkdir()
    for name in ("project.yaml", "composites.yaml", "variography.yaml"):
        shutil.copy(ROOT / "configs" / name, tmp_path / "configs" / name)
    assert main(["--root", str(tmp_path)]) == 1
    assert "make variography" in capsys.readouterr().err
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    composites().to_parquet(gold / "composites_2m.parquet")
    models = tables(build_variography(composites(), config(), 7))[2]
    models.to_parquet(gold / f"{MODELS_TABLE}.parquet")
    assert main(["--root", str(tmp_path)]) == 0
    assert "celdas verticales" in capsys.readouterr().out
    for name in TABLES:
        assert len(pd.read_parquet(gold / f"{name}.parquet")) > 0


def test_each_plane_points_to_its_own_azimuth() -> None:
    """Con el eje mayor a 150°, la derecha del corte menor es 240°, no 60°."""
    away = np.array([np.sin(np.radians(240.0)), np.cos(np.radians(240.0)), 0.0]) * 50
    points = np.array([[0.0, 0.0, 0.0], away + np.array([0.0, 0.0, 30.0])])
    _, sections = domain_views(np.array([0.0, 1.0]), points, 150.0, config())
    minor = sections[sections["plane"] == "menor"]
    assert {(a, u) for a, u in zip(minor["along_m"], minor["up_m"], strict=True)} == {
        (50.0, 30.0),
        (-50.0, -30.0),
    }
