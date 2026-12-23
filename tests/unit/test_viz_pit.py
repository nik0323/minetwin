"""Pruebas de las figuras del rajo (`minetwin.viz.pit`)."""

from pathlib import Path

import numpy as np
import plotly.graph_objects as go
import pytest

from minetwin.economics.pit_io import TABLES, result_frames
from minetwin.viz.pit import (
    add_pit_lines,
    load_pit,
    pit_scene_figure,
    pit_stamp,
    sensitivity_figure,
)
from tests.unit.test_pit_io import economics, result


def section() -> go.Figure:
    return go.Figure(go.Heatmap(x=[5, 35], y=[62.5, 77.5], z=[[1, 0], [1, 0]]))


def test_load_pit_requires_tables(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make pit"):
        load_pit(tmp_path)
    assert pit_stamp(tmp_path) == 0.0
    for name, frame in zip(TABLES, result_frames(result()), strict=True):
        frame.to_parquet(tmp_path / f"{name}.parquet")
    assert pit_stamp(tmp_path) > 0
    assert set(load_pit(tmp_path)) == {"scenarios", "sensitivity", "surface"}


def test_scene_colours_the_excavation_by_depth() -> None:
    (trace,) = pit_scene_figure(result().surface, "ok").data
    assert np.asarray(trace.z).shape == (len(trace.y), len(trace.x))
    depth = np.asarray(trace.surfacecolor)
    assert depth.min() == 0
    assert depth.max() == trace.cmax == 40
    np.testing.assert_allclose(np.asarray(trace.z) + depth, 100)
    positions = [at for at, _ in trace.colorscale]
    assert positions == sorted(positions)
    assert positions[0] == 0
    assert positions[-1] == 1


def test_camera_looks_at_the_excavation() -> None:
    surface = result().surface
    # El mineral está en la mitad oeste: el centro de lo excavado también.
    west = pit_scene_figure(surface, "ok").layout.scene.camera.center
    assert west.x < 0
    assert west.y == pytest.approx(0)
    # Con el rajo corrido hacia el este, la cámara lo sigue.
    east = surface.assign(ok_m=surface["ok_m"].where(surface["ix"] >= 5, surface["terrain_m"]))
    assert pit_scene_figure(east, "ok").layout.scene.camera.center.x > west.x
    intact = surface.assign(ok_m=surface["terrain_m"])
    assert pit_scene_figure(intact, "ok").layout.scene.camera.center.x == 0


def test_section_shows_terrain_and_both_pits() -> None:
    fig = add_pit_lines(section(), result().surface, "ew", 10.0)
    names = [t.name for t in fig.data]
    assert names == [None, "Terreno interpolado", "Rajo con kriging", "Rajo con simulación"]
    assert np.nanmin(np.asarray(fig.data[2].y)) == 60
    assert fig.layout.yaxis.range[1] >= 100
    assert fig.layout.xaxis.range[0] < 0  # las paredes salen del cuerpo


def test_section_away_from_the_pit_only_shows_terrain_or_nothing() -> None:
    surface = result().surface
    edge = float(surface["y"].min())
    assert len(add_pit_lines(section(), surface, "ew", edge).data) == 2
    assert len(add_pit_lines(section(), surface, "ew", edge - 500).data) == 1
    assert len(add_pit_lines(section(), surface.iloc[:0], "ns", 0.0).data) == 1


def test_sensitivity_puts_the_largest_effect_on_top() -> None:
    (bars,) = sensitivity_figure(result().sensitivity, "ok", economics()).data
    delta = np.abs(np.asarray(bars.x))
    assert len(delta) == 10
    assert delta[-2:].max() == delta.max()
    assert not any("base" in label for label in bars.y)


def test_scene_without_a_pit_shows_the_whole_terrain() -> None:
    surface = result().surface
    (trace,) = pit_scene_figure(surface.assign(ok_m=surface["terrain_m"]), "ok").data
    assert np.asarray(trace.z).size == len(surface)
    assert np.asarray(trace.surfacecolor).max() == 0
