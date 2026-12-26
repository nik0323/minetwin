"""Conjuntos de tablas que la web pide a la API (tarea 8.2)."""

import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.io.vtk import write_vtk_polydata
from minetwin.viz.datasets import (
    BUILDERS,
    build_datasets,
    from_parquet,
    solids_from,
    to_parquet,
    viewer_from,
    web_blocks,
)
from minetwin.viz.viewer_data import write_viewer_data
from tests.fixtures.pipeline import ROOT
from tests.unit.test_viewer_data import _gold
from tests.unit.test_viz_solids import tetra


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Proyecto con las tablas del visor y los sólidos; lo demás no se ha calculado."""
    (tmp_path / "pyproject.toml").touch()
    shutil.copytree(ROOT / "configs", tmp_path / "configs")
    gold = _gold(tmp_path)
    write_viewer_data(gold)
    write_vtk_polydata(tetra(), gold / "solids" / "BX.vtk", "BX")
    write_vtk_polydata(tetra(20.0), gold / "solids" / "MB.vtk", "MB")
    pd.DataFrame({"domain": ["MB", "BX"], "volume_m3": [2.0e6, 1.0e6]}).to_parquet(
        gold / "domain_solids.parquet"
    )
    return tmp_path


def test_a_table_survives_the_trip() -> None:
    frame = pd.DataFrame(
        {
            "domain": pd.Series(["BX", None], dtype="str"),
            "au": [0.1, np.nan],
            "n": pd.array([1, None], dtype="Int64"),
            "month": pd.to_datetime(["2026-11-01", "2026-12-01"]),
            "ok": [True, False],
        }
    )
    pd.testing.assert_frame_equal(from_parquet(to_parquet(frame)), frame)
    assert to_parquet(frame) == to_parquet(frame.copy())


def test_an_uncomputed_dataset_says_what_to_run(project: Path) -> None:
    found = {d.name: d for d in build_datasets(project)}
    assert set(found) == set(BUILDERS)
    assert found["viewer"].missing is None
    assert found["plan"].tables == ()
    assert "make plan" in str(found["plan"].missing)
    # El mensaje llega al público: sin rutas de este equipo.
    assert all(str(project) not in (d.missing or "") for d in found.values())


def test_the_version_follows_the_contents(project: Path) -> None:
    def versions() -> dict[str, str]:
        return {t.name: t.version for d in build_datasets(project) for t in d.tables}

    before = versions()
    assert versions() == before
    path = project / "data" / "03_gold" / "viewer_collars.parquet"
    pd.read_parquet(path).assign(max_depth_m=1.0).to_parquet(path)
    after = versions()
    assert {name for name in before if before[name] != after[name]} == {"collars"}


def _tables(project: Path, name: str) -> dict[str, pd.DataFrame]:
    dataset = next(d for d in build_datasets(project) if d.name == name)
    return {t.name: from_parquet(t.content) for t in dataset.tables}


def test_the_viewer_is_rebuilt(project: Path) -> None:
    data = viewer_from(_tables(project, "viewer"))
    assert set(data.collars["hole_id"]) == {"A", "B"}
    assert data.campaigns == tuple(sorted(data.campaigns))
    assert data.colors["Breccia"].startswith("#")
    assert next(iter(data.colors)) == "Coarse-clastic"  # el orden de los códigos


def test_the_solids_are_rebuilt_in_order(project: Path) -> None:
    solids = solids_from(_tables(project, "solids"))
    assert list(solids) == ["MB", "BX"]
    assert solids["MB"].volume_m3 == 2.0e6
    np.testing.assert_array_equal(solids["MB"].mesh.vertices, tetra(20.0).vertices)
    np.testing.assert_array_equal(solids["BX"].mesh.faces, tetra().faces)


def test_the_block_model_keeps_what_is_drawn() -> None:
    blocks = pd.DataFrame(
        {
            "i": [0],
            "j": [1],
            "k": [2],
            "x": [712_345.25],
            "y": [4_123_456.75],
            "z": [1_502.5],
            "domain": ["BX"],
            "n_samples": [12],
            "au_ppb_ok": [123.456789],
            "sgs_prob_above_cutoff": [0.7],
            "lagrange": [0.1],
            "slope": [0.9],
        }
    )
    out = web_blocks(blocks)
    assert "lagrange" not in out
    assert "slope" not in out
    assert out["au_ppb_ok"].dtype == np.float32
    # Múltiplos exactos de 1/n: en precisión simple dejarían de serlo.
    assert out["sgs_prob_above_cutoff"].dtype == np.float64
    # Las coordenadas grandes no caben en precisión simple.
    assert out[["x", "y", "z"]].iloc[0].tolist() == [712_345.25, 4_123_456.75, 1_502.5]


def test_the_block_model_travels_compact() -> None:
    n = 1000
    blocks = pd.DataFrame(
        {
            "i": np.arange(n),
            "j": np.arange(n),
            "k": np.arange(n),
            "x": np.arange(n) * 10.0,
            "domain": pd.Series(["BX", "MB"] * (n // 2), dtype="str"),
            "category": pd.Series(["Inferido", None] * (n // 2), dtype="str"),
            "n_samples": np.full(n, 24),
            "au_ppb_ok": np.ones(n),
        }
    )
    out = from_parquet(to_parquet(web_blocks(blocks)))
    assert out.memory_usage(deep=True).sum() < 0.5 * blocks.memory_usage(deep=True).sum()
    # Mismos valores: solo cambia cómo se guardan.
    for column in blocks:
        assert out[column].isna().equals(blocks[column].isna())
        assert (out[column].dropna() == blocks[column].dropna()).all()


@pytest.mark.parametrize(("index", "dtype"), [(32_766, "int16"), (32_767, "int64")])
def test_an_index_is_compact_only_if_the_next_one_fits(index: int, dtype: str) -> None:
    """Las figuras recorren hasta el índice mayor más uno."""
    blocks = pd.DataFrame({"i": [index], "domain": ["BX"], "au_ppb_ok": [1.0]})
    out = web_blocks(blocks)["i"]
    assert out.tolist() == [index]
    assert out.dtype == dtype
