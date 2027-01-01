"""Tests de `dvc.yaml`: está al día, declara lo que cada etapa usa y calza con Dagster (7.3)."""

import json
import shutil
from pathlib import Path
from typing import Any

import dagster as dg
import pytest
import yaml
from orchestration.definitions import defs

from minetwin.io.dvc_pipeline import (
    DVC_FILE,
    build_pipeline,
    code_files,
    main,
    render,
    stages,
)

ROOT = Path(__file__).resolve().parents[2]
STAGES = {s.name: s for s in stages(ROOT)}
# Un asset de cada etapa: los demás assets del mismo paso comparten sus dependencias.
ASSET_OF = {
    "bronze": "bronze_collar",
    "silver": "silver_collar",
    "silver_duckdb": "silver_duckdb",
    "quality": "data_quality_report",
    "traces": "drillhole_traces",
    "intervals": "intervals_merged",
    "dbt": "drillhole_summary",
    "eda": "grade_caps",
    "contrast": "public_contrast",
    "prices": "gold_price_monthly",
    "viewer": "viewer_segments",
    "domains": "domain_contacts",
    "solids": "domain_solids",
    "composites": "composites_2m",
    "variography": "variogram_models",
    "variography_views": "variogram_fan",
    "kriging": "block_model",
    "validation": "validation_global",
    "ik": "ik_summary",
    "sgs": "block_model_sgs",
    "sgs_validation": "sgs_validation_summary",
    "resources": "block_class",
    "geomet": "block_geomet",
    "pit": "pit_scenarios",
    "plan": "mine_plan",
    "ml": "ml_grade_metrics",
    "plant": "plant_hours",
    "grinding": "grinding_effects",
}


def _producer(dep: str) -> str | None:
    """Etapa que produce `dep`, o `None` si es un archivo de entrada."""
    return next((s.name for s in STAGES.values() if dep in s.outs), None)


def _ancestors(name: str) -> set[str]:
    direct = {p for d in STAGES[name].deps if (p := _producer(d)) is not None}
    return direct.union(*(_ancestors(p) for p in direct))


def _pipeline() -> dict[str, Any]:
    loaded: dict[str, Any] = yaml.safe_load((ROOT / DVC_FILE).read_text(encoding="utf-8"))
    return loaded


def test_the_committed_file_is_up_to_date() -> None:
    assert (ROOT / DVC_FILE).read_text(encoding="utf-8") == render(ROOT), "corre `make dvc-yaml`"


def test_every_output_has_one_producer_and_every_input_exists_before() -> None:
    outs = [o for s in STAGES.values() for o in s.outs]
    assert len(outs) == len(set(outs))
    seen: set[str] = set()
    for stage in STAGES.values():
        for dep in stage.deps:
            producer = _producer(dep)
            if producer is not None:
                assert producer in seen, f"{stage.name} usa {dep} antes de que exista"
            else:
                assert (
                    dep.startswith(("data/00_raw", "data/raw_manifest", "data/external"))
                    or (ROOT / dep).exists()
                ), f"{stage.name}: {dep} no lo produce ninguna etapa"
        seen.add(stage.name)


def test_the_stages_depend_on_each_other_as_in_dagster() -> None:
    assert set(ASSET_OF) == set(STAGES)
    graph = defs.resolve_asset_graph()
    stage_of = {}
    for name, asset in ASSET_OF.items():
        for key in graph.get(dg.AssetKey(asset)).execution_set_asset_keys:
            stage_of[key] = name
    for name, asset in ASSET_OF.items():
        key = dg.AssetKey(asset)
        upstream = graph.get_ancestor_asset_keys(key)
        assert {stage_of[k] for k in upstream if k in stage_of} - {name} == _ancestors(name), name


def test_the_gold_layer_is_complete() -> None:
    """Todo lo que Dagster escribe en gold y en reportes sale de alguna etapa."""
    outs = {Path(o).stem for s in STAGES.values() for o in s.outs}
    keys = {
        node.key.to_user_string(): node.group_name
        for node in defs.resolve_asset_graph().asset_nodes
    }
    dbt_models = {"drillhole_summary", "domain_stats", "campaign_stats"}
    staging = {k for k in keys if k.startswith("stg_")}
    gold = {k for k, group in keys.items() if group == "gold"} - dbt_models - staging
    assert gold - outs == set()
    reports = {k for k, group in keys.items() if group == "reports"}
    assert len(reports) == sum(o.startswith("reports/") for s in STAGES.values() for o in s.outs)


def test_code_files_follow_the_imports() -> None:
    files = code_files("minetwin.geostats.kriging_io", ROOT)
    assert "src/minetwin/geostats/kriging_io.py" in files
    assert "src/minetwin/config.py" in files  # la usa todo
    assert "src/minetwin/geostats/declustering.py" in files  # importada por otro módulo
    assert not any("/ml/" in f or "/viz/" in f for f in files)
    assert files == sorted(files)
    with pytest.raises(FileNotFoundError, match="no_existe"):
        code_files("minetwin.no_existe", ROOT)


def test_every_parameter_exists_in_its_file() -> None:
    for name, stage in _pipeline()["stages"].items():
        for entry in stage.get("params", []):
            ((file, keys),) = entry.items()
            known = yaml.safe_load((ROOT / file).read_text(encoding="utf-8"))
            assert set(keys or known) <= set(known), (name, file)


def test_reports_and_tables_stay_out_of_git() -> None:
    """DVC guarda los datos en su caché; en git solo quedan las huellas."""
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "data/\n" in ignored
    assert all(o.startswith(("data/", "reports/")) for s in STAGES.values() for o in s.outs)
    docker = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    assert ".dvc/" in docker


def test_main_writes_and_checks_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "src").mkdir()
    shutil.copytree(ROOT / "src" / "minetwin", tmp_path / "src" / "minetwin")
    shutil.copytree(ROOT / "configs", tmp_path / "configs")
    args = ["--root", str(tmp_path)]
    assert main([*args, "--check"]) == 1
    assert "make dvc-yaml" in capsys.readouterr().err
    assert main(args) == 0
    assert main([*args, "--check"]) == 0
    assert yaml.safe_load((tmp_path / DVC_FILE).read_text(encoding="utf-8")) == build_pipeline(
        tmp_path
    )


def test_dvc_can_store_every_parameter() -> None:
    """DVC guarda los parámetros como JSON: una fecha sin comillas en un YAML lo hace fallar."""
    for name in {file for stage in STAGES.values() for file in stage.params}:
        text = (ROOT / "configs" / f"{name}.yaml").read_text(encoding="utf-8")
        json.dumps(yaml.safe_load(text))
