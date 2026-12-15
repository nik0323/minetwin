"""Assets Dagster de la Fase 1 sobre un proyecto temporal (tarea 1.6, PLAN §9.1).

No necesitan el stack docker: se materializan en proceso con `dagster.materialize`.
"""

import os
import shutil
import stat
from pathlib import Path

import dagster as dg
import duckdb
import pandas as pd
import pytest
from orchestration.assets import BRONZE_KEYS, SILVER_KEYS, phase1_assets
from orchestration.definitions import defs
from orchestration.resources import ProjectPaths

from minetwin.config import find_project_root, load_ingest_config
from minetwin.io.manifest import build_manifest, write_manifest

pytestmark = pytest.mark.integration

ROOT = find_project_root(Path(__file__).parent)

CSV_BY_TABLE = {
    "collar": (
        "HOLE_NUMBER,northsouth_decimal,eastwest_decimal,elevation\n"
        "05QD-179  ,2534802.48,6713823.27,2033.06\n"
        "08QD-200,2534900,6713900,2040\n"
    ),
    "survey": (
        "HOLE_NUMBER,DEPTH,azimuth_decimal,dip_decimal\n"
        "05QD-179,0,228,-60\n08QD-200,0,90,-45\n07QD-459,0,NULL,NULL\n"
    ),
    "assay": (
        "HOLE_NUMBER;depth_from;depth_to;Length;Ag_ppm_Lab;Au_ppb_Lab;As_ppm_Lab;Cu_ppm_Lab;"
        "Zn_ppm_Lab;SAMPLE_NUMBER\n"
        "05QD-179;0;2;2;-99;5;10;3;-99;S1\n"
        "05QD-179;2;4;2;1.5;2500;800;12;40;S2\n"
        "08QD-200;0;2;2;2;120;55;8;9;S3\n"
    ),
    "lithology": (
        "HOLE_NUMBER,depth_from,depth_to,rock_type,short_description,Rock_Domain,Rock_Code,,\n"
        "05QD-179,0,5,MRBX,Marble Breccia,,13,,\n"
        "08QD-200,0,3,QDP,Quartz diorte porphy,QDP,7,,\n"
    ),
    "domain_codification": "short_description,DOMAINS\n,Marble\n",
}

ALL_KEYS = {
    dg.AssetKey("raw_files"),
    *BRONZE_KEYS,
    *SILVER_KEYS,
    dg.AssetKey("silver_duckdb"),
    dg.AssetKey("data_quality_report"),
    dg.AssetKey("drillhole_traces"),
    dg.AssetKey("intervals_merged"),
}


def make_project(root: Path) -> Path:
    """Copia los `configs/` del repo y crea un `data/00_raw` mínimo con su manifiesto."""
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    shutil.copytree(ROOT / "configs", root / "configs")
    ingest = load_ingest_config(root / "configs" / "ingest.yaml")
    raw = root / "data" / "00_raw"
    raw.mkdir(parents=True)
    for table, file in ingest.tables.items():
        (raw / file).write_text(CSV_BY_TABLE[table], encoding="utf-8")
    write_manifest(build_manifest(raw), root / "data" / "raw_manifest.json")
    return root


def materialize(root: Path, *, raise_on_error: bool = True) -> dg.ExecuteInProcessResult:
    return dg.materialize(
        phase1_assets,
        resources={"paths": ProjectPaths(root=str(root))},
        raise_on_error=raise_on_error,
    )


def test_definitions_load() -> None:
    dg.Definitions.validate_loadable(defs)
    keys = set(defs.resolve_asset_graph().get_all_asset_keys())
    assert keys == ALL_KEYS
    phase1 = defs.resolve_job_def("fase1_ingesta").asset_layer.selected_asset_keys
    assert dg.AssetKey("drillhole_traces") not in phase1
    assert dg.AssetKey("silver_duckdb") in phase1
    assert defs.resolve_job_def("pipeline").asset_layer.selected_asset_keys == ALL_KEYS


def test_materialize_phase1(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    result = materialize(root)
    assert result.success
    materialized = {m.asset_key for m in result.get_asset_materialization_events()}
    assert materialized == ALL_KEYS

    checks = {
        (e.asset_key.to_user_string(), e.check_name): e.passed
        for e in result.get_asset_check_evaluations()
    }
    assert checks == {
        ("raw_files", "coincide_con_manifiesto"): True,
        ("silver_load_audit", "filas_cuadran"): True,
        ("silver_load_audit", "esquemas_pandera"): True,
    }

    with duckdb.connect(str(root / "data" / "02_silver" / "silver.duckdb"), read_only=True) as con:
        assert con.execute("SELECT count(*) FROM assay").fetchone() == (3,)
        assert con.execute("SELECT rule FROM quarantine").fetchall() == [("TYPE",)]
        assert con.execute("SELECT domain FROM lithology ORDER BY hole_id").fetchall() == [
            ("Breccia",),
            ("QDP",),
        ]
    report = (root / "reports" / "data_quality.md").read_text(encoding="utf-8")
    assert "Ejercicio académico" in report
    traces = pd.read_parquet(root / "data" / "03_gold" / "drillhole_traces.parquet")
    assert sorted(traces["hole_id"].unique()) == ["05QD-179", "08QD-200"]
    merged = pd.read_parquet(root / "data" / "03_gold" / "intervals_merged.parquet")
    assert merged["sample_id"].notna().sum() == 3
    assert merged["z_mid"].notna().all()


def test_bronze_metadata_has_rows_and_load_id(tmp_path: Path) -> None:
    result = materialize(make_project(tmp_path))
    by_key = {m.asset_key: m for m in result.get_asset_materialization_events()}
    meta = by_key[dg.AssetKey("bronze_assay")].materialization.metadata
    assert meta["filas"].value == 3
    assert str(meta["load_id"].value).startswith("assay-")


def test_modified_raw_blocks_the_pipeline(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    target = next((root / "data" / "00_raw").glob("ASSAYS*"))
    os.chmod(target, stat.S_IREAD | stat.S_IWRITE)
    target.write_text(CSV_BY_TABLE["assay"] + "05QD-179;4;6;2;1;1;1;1;1;S9\n", encoding="utf-8")
    result = materialize(root, raise_on_error=False)
    assert not result.success
    evaluations = result.get_asset_check_evaluations()
    assert [(e.check_name, e.passed) for e in evaluations] == [("coincide_con_manifiesto", False)]
    assert not (root / "data" / "01_bronze").exists()
