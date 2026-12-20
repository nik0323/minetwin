"""Pruebas de las figuras de variografía (`minetwin.viz.variography`)."""

from pathlib import Path

import numpy as np
import pytest

from minetwin.geostats.variography_io import build_variography, tables
from minetwin.viz.variography import (
    DIRECTION_STYLE,
    downhole_figure,
    load_variography,
    model_of,
    variogram_figure,
    variogram_map_figure,
    variography_stamp,
)
from tests.unit.test_variography_io import composites, config


@pytest.fixture(scope="module")
def gold(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("gold")
    experimental, maps, models, _ = tables(build_variography(composites(), config(), 7))
    experimental.to_parquet(folder / "variogram_experimental.parquet")
    maps.to_parquet(folder / "variogram_maps.parquet")
    models.to_parquet(folder / "variogram_models.parquet")
    return folder


def test_load_variography_requires_tables(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make variography"):
        load_variography(tmp_path)


def test_model_of_finds_the_model_or_fails(gold: Path) -> None:
    data = load_variography(gold)
    assert model_of(data["models"], "A", "au_ppb_cap_ns").azimuth_deg == 0.0
    with pytest.raises(KeyError, match="Z"):
        model_of(data["models"], "Z", "au_ppb_cap")


def test_variogram_figure_has_points_and_model_per_direction(gold: Path) -> None:
    data = load_variography(gold)
    model = model_of(data["models"], "A", "au_ppb_cap_ns")
    fig = variogram_figure(data["experimental"], model, 1.0, "A", "au_ppb_cap_ns", 30)
    names = [t.name for t in fig.data]
    assert names == [
        n for label, _ in DIRECTION_STYLE.values() for n in (label, f"Modelo {label.lower()}")
    ]
    assert fig.data[0].mode == "markers"
    assert fig.data[1].mode == "lines"
    assert fig.data[1].y[0] == 0.0  # el modelo parte de 0
    assert fig.layout.yaxis.title.text == "γ (normal scores)"


def test_variogram_figure_caps_the_axis_when_classes_are_extreme(gold: Path) -> None:
    data = load_variography(gold)
    model = model_of(data["models"], "A", "au_ppb_cap")
    exp = data["experimental"].copy()
    mask = (exp["variable"] == "au_ppb_cap") & (exp["direction"] == "mayor")
    exp.loc[exp[mask].index[0], "gamma"] = 1e12
    variance = float(data["models"].query("variable == 'au_ppb_cap'")["variance"].iloc[0])
    fig = variogram_figure(exp, model, variance, "A", "au_ppb_cap", 30)
    assert fig.layout.yaxis.range[1] == pytest.approx(1.6 * variance)
    assert "puntos sobre 1.6× la varianza" in fig.layout.annotations[-1].text
    relaxed = variogram_figure(
        exp[~mask | (exp["gamma"] < 1e11)], model, 1e13, "A", "au_ppb_cap", 30
    )
    assert relaxed.layout.yaxis.range is None  # nada sobre el tope: eje automático
    assert fig.layout.yaxis.title.text == "γ (ppb²)"


def test_downhole_and_map_figures(gold: Path) -> None:
    data = load_variography(gold)
    model = model_of(data["models"], "A", "au_ppb_cap_ns")
    hole = downhole_figure(data["experimental"], model, "A", "au_ppb_cap_ns")
    assert len(hole.data[0].x) > 0
    assert hole.layout.shapes[0].y0 == pytest.approx(model.nugget)
    vmap = variogram_map_figure(data["maps"], model, "A", "au_ppb_cap_ns")
    heat = vmap.data[0]
    assert heat.type == "heatmap"
    z = np.asarray(heat.z, float)
    assert heat.zmax == pytest.approx(float(np.nanquantile(z, 0.95)))
    assert heat.zmin == pytest.approx(float(np.nanquantile(z, 0.05)))
    assert vmap.data[1].name == "Dirección mayor (0°)"
    assert vmap.layout.yaxis.scaleanchor == "x"


def test_variography_stamp_and_map_filter(gold: Path, tmp_path: Path) -> None:
    assert variography_stamp(tmp_path) == 0.0
    assert variography_stamp(gold) > 0
    data = load_variography(gold)
    model = model_of(data["models"], "A", "au_ppb_cap_ns")
    full = variogram_map_figure(data["maps"], model, "A", "au_ppb_cap_ns")
    strict = variogram_map_figure(data["maps"], model, "A", "au_ppb_cap_ns", min_pairs=10**9)
    assert np.isfinite(np.asarray(full.data[0].z, float)).any()
    assert len(strict.data[0].x) == 0  # ninguna celda tiene tantos pares
