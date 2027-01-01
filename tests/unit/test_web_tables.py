"""Tablas que la carga guarda para las páginas de la web (tareas 8.2 y 9.9)."""

import io
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.economics.plan_io import (
    NESTED_TABLE,
    PLAN_TABLE,
    SUMMARY_TABLE,
    SURFACE_TABLE,
    YEARLY_SURFACE_TABLE,
)
from minetwin.io.vtk import TriangleMesh, write_vtk_polydata
from minetwin.serving import grinding, lab, model_views, scene, variography
from minetwin.serving.web_tables import BUILDERS, build_datasets, to_parquet
from minetwin.viz.viewer_data import write_viewer_data
from tests.fixtures.pipeline import ROOT
from tests.unit.test_viewer_data import _gold

USED = {
    *scene.TABLES,
    *variography.TABLES,
    *lab.ML_TABLES,
    *lab.PLANT_TABLES,
    *grinding.GRINDING_TABLES,
    *model_views.ROCK_TABLES,
    *model_views.VALIDATION_TABLES,
    *model_views.RESOURCE_TABLES,
    *model_views.MINE_TABLES,
    *model_views.PRICE_TABLES,
}
"""Lo que piden las vistas de la API."""


def tetra(offset: float = 0.0) -> TriangleMesh:
    vertices = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 10.0]])
    return TriangleMesh(vertices + offset, np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]]))


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Proyecto con las tablas del visor y los sólidos; lo demás no se ha calculado."""
    (tmp_path / "pyproject.toml").touch()
    shutil.copytree(ROOT / "configs", tmp_path / "configs")
    gold = _gold(tmp_path)
    write_viewer_data(gold)
    write_vtk_polydata(tetra(), gold / "solids" / "BX.vtk", "BX")
    write_vtk_polydata(tetra(20.0), gold / "solids" / "MB.vtk", "MB")
    pd.DataFrame({"domain": ["MB", "SK", "BX"], "volume_m3": [2.0e6, 0.0, 1.0e6]}).to_parquet(
        gold / "domain_solids.parquet"
    )
    return tmp_path


def _tables(project: Path, name: str) -> dict[str, pd.DataFrame]:
    dataset = next(d for d in build_datasets(project) if d.name == name)
    return {t.name: pd.read_parquet(io.BytesIO(t.content)) for t in dataset.tables}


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
    pd.testing.assert_frame_equal(pd.read_parquet(io.BytesIO(to_parquet(frame))), frame)
    assert to_parquet(frame) == to_parquet(frame.copy())


def test_every_view_has_its_dataset() -> None:
    assert {dataset for dataset, _ in USED} == set(BUILDERS)


def test_an_uncomputed_dataset_says_what_to_run(project: Path) -> None:
    found = {d.name: d for d in build_datasets(project)}
    assert set(found) == set(BUILDERS)
    assert found["viewer"].missing is None
    assert found["plan"].tables == ()
    assert "make plan" in str(found["plan"].missing)
    assert "make kriging" in str(found["estimation"].missing)
    # Sin rutas de este equipo.
    assert all(str(project) not in (d.missing or "") for d in found.values())


def test_one_missing_table_leaves_out_the_whole_dataset(project: Path) -> None:
    gold = project / "data" / "03_gold"
    for name in (NESTED_TABLE, PLAN_TABLE, SUMMARY_TABLE, YEARLY_SURFACE_TABLE):
        pd.DataFrame({"a": [1]}).to_parquet(gold / f"{name}.parquet")
    plan = next(d for d in build_datasets(project) if d.name == "plan")
    assert plan.tables == ()
    assert plan.missing == f"faltan ['{SURFACE_TABLE}.parquet']: corre `make plan`"


def test_the_version_follows_the_contents(project: Path) -> None:
    def versions() -> dict[str, str]:
        return {t.name: t.version for d in build_datasets(project) for t in d.tables}

    before = versions()
    assert versions() == before
    path = project / "data" / "03_gold" / "viewer_collars.parquet"
    pd.read_parquet(path).assign(max_depth_m=1.0).to_parquet(path)
    after = versions()
    assert {name for name in before if before[name] != after[name]} == {"collars"}


def test_the_solids_keep_the_order_of_their_table(project: Path) -> None:
    tables = _tables(project, "solids")
    vertices, faces = tables["vertices"], tables["faces"]
    assert faces["domain"].unique().tolist() == ["MB", "BX"]  # SK no tiene muestras
    mb = vertices.loc[vertices["domain"] == "MB", ["x", "y", "z"]].to_numpy()
    np.testing.assert_array_equal(mb, tetra(20.0).vertices)
    bx = faces.loc[faces["domain"] == "BX", ["a", "b", "c"]].to_numpy()
    np.testing.assert_array_equal(bx, tetra().faces)


def test_without_meshes_there_are_no_solids(project: Path) -> None:
    shutil.rmtree(project / "data" / "03_gold" / "solids")
    found = next(d for d in build_datasets(project) if d.name == "solids")
    assert "make solids" in str(found.missing)
