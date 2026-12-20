"""Pruebas de la capa de sólidos del visor (`minetwin.viz.solids`)."""

import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.config import load_domains_config
from minetwin.io.vtk import TriangleMesh, write_vtk_polydata
from minetwin.viz.solids import (
    estimation_colors,
    load_solids,
    solid_traces,
    solids_help,
    solids_stamp,
)

ROOT = Path(__file__).resolve().parents[2]


def tetra(offset: float = 0.0) -> TriangleMesh:
    vertices = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 10.0]])
    return TriangleMesh(vertices + offset, np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]]))


def test_load_solids_follows_the_table_order_and_skips_missing_files(tmp_path: Path) -> None:
    folder = tmp_path / "solids"
    write_vtk_polydata(tetra(), folder / "MB.vtk", "MB")
    write_vtk_polydata(tetra(5.0), folder / "BX.vtk", "BX")
    pd.DataFrame(
        {"domain": ["BX", "SK", "MB"], "volume_m3": [8000.0, 0.0, 16000.0], "faces": [4, 0, 4]}
    ).to_parquet(tmp_path / "domain_solids.parquet")
    solids = load_solids(tmp_path)
    assert list(solids) == ["BX", "MB"]
    assert solids["BX"].mesh.vertices[0, 0] == 5.0
    assert solids["MB"].volume_m3 == 16000.0


def test_load_solids_without_table_is_empty(tmp_path: Path) -> None:
    assert load_solids(tmp_path) == {}


def test_estimation_colors_take_the_first_lithology_colour() -> None:
    domains = load_domains_config(ROOT / "configs" / "domains.yaml")
    lith = {"Breccia": "#111111", "Marble": "#222222", "Carbonates": "#333333", "QDP": "#444444"}
    colors = estimation_colors(domains, lith)
    assert colors["BX"] == "#111111"
    assert colors["MB"] == "#222222"
    assert colors["QDP"] == "#444444"
    assert "SK" not in colors  # sin color de litología: lo decide quien dibuja


def test_solid_traces_are_semi_transparent_meshes_with_hover(tmp_path: Path) -> None:
    folder = tmp_path / "solids"
    write_vtk_polydata(tetra(), folder / "BX.vtk", "BX")
    pd.DataFrame({"domain": ["BX"], "volume_m3": [2.5e6], "faces": [4]}).to_parquet(
        tmp_path / "domain_solids.parquet"
    )
    solids = load_solids(tmp_path)
    (trace,) = solid_traces(solids, ["BX"], {"BX": "#338CED"})
    assert trace.type == "mesh3d"
    assert trace.name == "Sólido BX"
    assert trace.color == "#338CED"
    assert 0 < trace.opacity < 1
    assert list(trace.i) == [0, 0, 0, 1]
    assert "2.5 Mm³" in trace.hovertemplate
    assert solid_traces(solids, ["SK"], {}) == []  # dominio sin sólido


@pytest.mark.parametrize("selected", [[], ["BX", "MB"]])
def test_solid_traces_respects_the_selection_order(tmp_path: Path, selected: list[str]) -> None:
    folder = tmp_path / "solids"
    for name in ("BX", "MB"):
        write_vtk_polydata(tetra(), folder / f"{name}.vtk", name)
    pd.DataFrame({"domain": ["BX", "MB"], "volume_m3": [1.0, 1.0], "faces": [4, 4]}).to_parquet(
        tmp_path / "domain_solids.parquet"
    )
    traces = solid_traces(load_solids(tmp_path), selected, {})
    assert [t.name for t in traces] == [f"Sólido {d}" for d in selected]
    assert all(t.color for t in traces)  # color de respaldo si falta en el mapa


def test_solids_stamp_changes_when_the_table_is_rewritten(tmp_path: Path) -> None:
    assert solids_stamp(tmp_path) == 0.0
    table = tmp_path / "domain_solids.parquet"
    pd.DataFrame({"domain": ["BX"], "volume_m3": [1.0], "faces": [0]}).to_parquet(table)
    first = solids_stamp(tmp_path)
    assert first > 0
    os.utime(table, (first + 10, first + 10))
    assert solids_stamp(tmp_path) == first + 10


def test_solids_help_lists_the_configured_groups() -> None:
    text = solids_help(load_domains_config(ROOT / "configs" / "domains.yaml"))
    assert "MB: Marble, Carbonates" in text
    assert "BX: Breccia" in text
