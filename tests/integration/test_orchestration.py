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
from dagster_dbt import DbtCliResource
from orchestration.assets import BRONZE_KEYS, SILVER_KEYS, intervals_merged, machine_learning
from orchestration.dbt_assets import DBT_PROJECT
from orchestration.definitions import all_assets, defs
from orchestration.resources import HttpClient, ProjectPaths

from minetwin.config import (
    find_project_root,
    load_prices_config,
)
from minetwin.drillholes.desurvey import build_traces
from minetwin.serving.frames import serving_frames
from minetwin.serving.web_tables import build_datasets
from tests.fixtures.ml_registry import empty_registry
from tests.fixtures.ml_registry import inputs as ml_inputs
from tests.fixtures.pipeline import CSV_BY_TABLE, make_project
from tests.fixtures.public_sources import GOLD_LINK, FakeWeb
from tests.fixtures.serving_gold import check_frames
from tests.unit.test_intervals_merged import COLLAR, SURVEY, silver_assay, silver_lithology
from tests.unit.test_ml_io import result as ml_run
from tests.unit.test_web_tables import USED

pytestmark = pytest.mark.integration

ROOT = find_project_root(Path(__file__).parent)

ALL_KEYS = {
    dg.AssetKey("raw_files"),
    *BRONZE_KEYS,
    *SILVER_KEYS,
    dg.AssetKey("silver_duckdb"),
    dg.AssetKey("data_quality_report"),
    dg.AssetKey("drillhole_traces"),
    dg.AssetKey("intervals_merged"),
}
DBT_KEYS = {
    dg.AssetKey(name)
    for name in (
        "stg_collar",
        "stg_intervals_merged",
        "stg_drillhole_traces",
        "drillhole_summary",
        "domain_stats",
        "campaign_stats",
    )
}
EDA_KEYS = {dg.AssetKey("eda_stats"), dg.AssetKey("grade_caps"), dg.AssetKey("eda_report")}
CONTRAST_KEYS = {dg.AssetKey("public_contrast"), dg.AssetKey("public_contrast_report")}
PRICE_KEYS = {
    dg.AssetKey(name)
    for name in (
        "price_files",
        "gold_price_monthly",
        "price_summary",
        "price_crosscheck",
        "price_sources",
        "price_report",
    )
}
VIEWER_KEYS = {dg.AssetKey("viewer_segments"), dg.AssetKey("viewer_collars")}
DOMAIN_KEYS = {
    dg.AssetKey(name)
    for name in (
        "domain_contacts",
        "contact_profiles",
        "contact_classes",
        "domain_grade_stats",
        "domain_report",
    )
}
SOLIDS_KEYS = {
    dg.AssetKey("domain_solids"),
    dg.AssetKey("domain_cells"),
    dg.AssetKey("solids_report"),
}
VARIOGRAPHY_KEYS = {
    dg.AssetKey(name)
    for name in (
        "variogram_experimental",
        "variogram_maps",
        "variogram_models",
        "variogram_azimuths",
        "variography_report",
    )
}
VARIOGRAPHY_VIEW_KEYS = {dg.AssetKey("variogram_fan"), dg.AssetKey("variogram_sections")}
KRIGING_KEYS = {
    dg.AssetKey(name) for name in ("block_model", "block_model_summary", "kriging_report")
}
VALIDATION_KEYS = {
    dg.AssetKey(name)
    for name in (
        "validation_global",
        "validation_swaths",
        "validation_crossval",
        "validation_crossval_summary",
        "validation_qkna",
        "validation_report",
    )
}
IK_KEYS = {
    dg.AssetKey(name)
    for name in ("ik_cutoffs", "ik_variograms", "block_model_ik", "ik_summary", "ik_report")
}
SGS_KEYS = {
    dg.AssetKey(name)
    for name in (
        "block_model_sgs",
        "block_model_sgs_summary",
        "sgs_realizations",
        "sgs_summary",
        "sgs_report",
    )
}
SGS_VALIDATION_KEYS = {
    dg.AssetKey(name)
    for name in (
        "sgs_validation_histogram",
        "sgs_validation_variogram",
        "sgs_validation_summary",
        "sgs_validation_report",
    )
}
RESOURCES_KEYS = {
    dg.AssetKey(name)
    for name in (
        "block_class",
        "grade_tonnage",
        "grade_tonnage_summary",
        "probability_tonnage",
        "resources_report",
    )
}
PIT_KEYS = {
    dg.AssetKey(name)
    for name in ("block_value", "pit_scenarios", "pit_sensitivity", "pit_surface", "pit_report")
}
PLAN_KEYS = {
    dg.AssetKey(name)
    for name in (
        "nested_pits",
        "mine_plan",
        "plan_summary",
        "npv_distribution",
        "plan_sensitivity",
        "plan_surface",
        "plan_surface_years",
        "plan_case_blocks",
        "plan_case_benches",
        "plan_report",
    )
}
GEOMET_KEYS = {
    dg.AssetKey(name)
    for name in (
        "arsenic_models",
        "block_geomet",
        "geomet_summary",
        "geomet_arsenic_bins",
        "geomet_sensitivity",
        "geomet_report",
    )
}
ML_KEYS = {
    dg.AssetKey(name)
    for name in (
        "ml_grade_metrics",
        "ml_grade_predictions",
        "ml_grade_intervals",
        "ml_grade_shap",
        "ml_grade_buffer",
        "ml_grade_bias",
        "ml_domain_metrics",
        "ml_domain_confusion",
        "ml_domain_review",
        "ml_anomaly_detection",
        "ml_anomalies",
        "ml_report",
        "ml_grade_model",
    )
}
PLANT_KEYS = {
    dg.AssetKey(name)
    for name in (
        "plant_files",
        "plant_hours",
        "plant_metrics",
        "plant_gain",
        "plant_monthly",
        "plant_drift",
        "plant_report",
    )
}
GRINDING_KEYS = {
    dg.AssetKey(name)
    for name in (
        "grinding_files",
        "grinding_effects",
        "grinding_bins",
        "grinding_tradeoff",
        "grinding_report",
    )
}
COMPOSITE_KEYS = {
    dg.AssetKey(name)
    for name in (
        "composites_2m",
        "composites_4m",
        "composites_6m",
        "composite_stats",
        "composite_metal_balance",
        "composites_report",
    )
}
SERVING_KEYS = {dg.AssetKey("serving_database")}
ALL_KEYS = (
    ALL_KEYS
    | SERVING_KEYS
    | DBT_KEYS
    | EDA_KEYS
    | CONTRAST_KEYS
    | PRICE_KEYS
    | VIEWER_KEYS
    | DOMAIN_KEYS
    | SOLIDS_KEYS
    | COMPOSITE_KEYS
    | VARIOGRAPHY_KEYS
    | VARIOGRAPHY_VIEW_KEYS
    | KRIGING_KEYS
    | VALIDATION_KEYS
    | IK_KEYS
    | SGS_KEYS
    | SGS_VALIDATION_KEYS
    | RESOURCES_KEYS
    | GEOMET_KEYS
    | PIT_KEYS
    | PLAN_KEYS
    | ML_KEYS
    | PLANT_KEYS
    | GRINDING_KEYS
)


class FakeHttp(HttpClient):
    """Sirve las páginas de `FakeWeb`; `offline` nombra una dirección que no responde."""

    offline: str = ""

    def get(self, url: str) -> bytes:
        if url == self.offline:
            raise OSError("sin conexión")
        return FakeWeb(load_prices_config(ROOT / "configs" / "prices.yaml"))(url)


def materialize(
    root: Path,
    *,
    raise_on_error: bool = True,
    selection: dg.AssetSelection | None = None,
    http: HttpClient | None = None,
) -> dg.ExecuteInProcessResult:
    return dg.materialize(
        all_assets,
        resources={
            "paths": ProjectPaths(root=str(root)),
            "dbt": DbtCliResource(project_dir=DBT_PROJECT),
            "http": http or FakeHttp(),
        },
        raise_on_error=raise_on_error,
        selection=selection,
    )


def graph_parents(key: str) -> set[dg.AssetKey]:
    return set(defs.resolve_asset_graph().get(dg.AssetKey(key)).parent_keys)


def test_definitions_load() -> None:
    dg.Definitions.validate_loadable(defs)
    keys = set(defs.resolve_asset_graph().get_all_asset_keys())
    assert keys == ALL_KEYS
    phase1 = defs.resolve_job_def("fase1_ingesta").asset_layer.selected_asset_keys
    assert dg.AssetKey("drillhole_traces") not in phase1
    assert dg.AssetKey("silver_duckdb") in phase1
    assert not DBT_KEYS & phase1
    assert not EDA_KEYS & phase1
    assert not CONTRAST_KEYS & phase1
    assert not VIEWER_KEYS & phase1
    assert not DOMAIN_KEYS & phase1
    assert dg.AssetKey("drillhole_summary") in graph_parents("viewer_segments")
    graph = defs.resolve_asset_graph()
    assert dg.AssetKey("silver_duckdb") in graph.get(dg.AssetKey("stg_collar")).parent_keys
    # la marca Q12 del collar decide qué tramos entran a la estimación
    assert dg.AssetKey("silver_collar") in graph.get(dg.AssetKey("intervals_merged")).parent_keys
    assert (
        dg.AssetKey("intervals_merged")
        in graph.get(dg.AssetKey("stg_intervals_merged")).parent_keys
    )
    assert (
        dg.AssetKey("drillhole_traces")
        in graph.get(dg.AssetKey("stg_drillhole_traces")).parent_keys
    )
    assert graph.get(dg.AssetKey("domain_stats")).group_name == "gold"
    assert dg.AssetKey("intervals_merged") in graph.get(dg.AssetKey("grade_caps")).parent_keys
    assert dg.AssetKey("grade_caps") in graph.get(dg.AssetKey("public_contrast")).parent_keys


def test_materialize_phase1(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("MLFLOW_TRACKING_URI", "MINETWIN_DATABASE_URL", "POSTGRES_HOST"):
        monkeypatch.delenv(name, raising=False)
    root = make_project(tmp_path)
    result = materialize(root)
    assert result.success
    materialized = {m.asset_key for m in result.get_asset_materialization_events()}
    # El modelo solo se registra si hay un servidor de MLflow; los datos solo se cargan si hay base.
    assert materialized == ALL_KEYS - {dg.AssetKey("ml_grade_model")} - SERVING_KEYS
    # Las tablas que produce el pipeline son las que espera la capa de servicio.
    check_frames(serving_frames(root))
    # Y la carga espera a todas las tablas que lee para la web.
    opened: set[str] = set()
    read = pd.read_parquet

    def spy(path: Path, *args: object, **kwargs: object) -> pd.DataFrame:
        opened.add(Path(path).stem)
        return read(path, *args, **kwargs)  # type: ignore[call-overload,no-any-return]

    with monkeypatch.context() as patched:
        patched.setattr(pd, "read_parquet", spy)
        datasets = build_datasets(root)
    assert not [d.name for d in datasets if d.missing]
    # Ni falta una tabla que pida alguna vista ni sobra una que nadie lee.
    assert {(d.name, t.name) for d in datasets for t in d.tables} == USED
    assert opened <= {k.to_user_string() for k in graph_parents("serving_database")}

    checks = {
        (e.asset_key.to_user_string(), e.check_name): e.passed
        for e in result.get_asset_check_evaluations()
    }
    python_assets = {"raw_files", "silver_load_audit", "composites_2m"}
    python_checks = {k: v for k, v in checks.items() if k[0] in python_assets}
    assert python_checks == {
        ("raw_files", "coincide_con_manifiesto"): True,
        ("silver_load_audit", "filas_cuadran"): True,
        ("silver_load_audit", "esquemas_pandera"): True,
        ("composites_2m", "conserva_metal"): True,
    }
    # Los avisos de precios dependen de la fecha en que corre el test.
    not_dbt = python_checks.keys() | {k for k in checks if k[0] == "gold_price_monthly"}
    dbt_checks = {k: v for k, v in checks.items() if k not in not_dbt}
    assert ("drillhole_summary", "unique_drillhole_summary_hole_id") in dbt_checks
    assert all(dbt_checks.values())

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
    with duckdb.connect(str(root / "data" / "03_gold" / "gold.duckdb"), read_only=True) as con:
        holes = con.execute("SELECT hole_id FROM drillhole_summary ORDER BY hole_id").fetchall()
    assert holes == [("05QD-179",), ("08QD-200",)]
    eda = (root / "reports" / "eda.md").read_text(encoding="utf-8")
    assert "Ejercicio académico" in eda
    assert (root / "data" / "03_gold" / "eda_stats.parquet").is_file()
    contrast = (root / "reports" / "contraste_publico.md").read_text(encoding="utf-8")
    assert "Ejercicio académico" in contrast
    assert (root / "data" / "03_gold" / "gold_price_monthly.parquet").is_file()
    assert "Ejercicio académico" in (root / "reports" / "dominios.md").read_text(encoding="utf-8")
    viewer = pd.read_parquet(root / "data" / "03_gold" / "viewer_segments.parquet")
    assert set(viewer["hole_id"]) == {"05QD-179", "08QD-200"}


PRICE_SELECTION = dg.AssetSelection.assets(*PRICE_KEYS)


def test_the_pipeline_job_does_not_use_the_network() -> None:
    pipeline = defs.resolve_job_def("pipeline").asset_layer.selected_asset_keys
    downloads = {dg.AssetKey(n) for n in ("price_files", "plant_files", "grinding_files")}
    assert pipeline == ALL_KEYS - downloads
    assert defs.resolve_job_def("precios").asset_layer.selected_asset_keys == (
        PRICE_KEYS | SERVING_KEYS  # la web lee los precios de la base
    )


def test_prices_are_scheduled_and_active() -> None:
    schedule = defs.resolve_schedule_def("precios_mensual")
    config = load_prices_config(ROOT / "configs" / "prices.yaml").schedule
    assert schedule.job_name == "precios"
    assert (schedule.cron_schedule, schedule.execution_timezone) == (config.cron, config.timezone)
    assert schedule.default_status == dg.DefaultScheduleStatus.RUNNING


def test_prices_job_survives_an_offline_crosscheck(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    assert materialize(root, selection=PRICE_SELECTION).success
    result = materialize(root, selection=PRICE_SELECTION, http=FakeHttp(offline=GOLD_LINK))
    assert result.success
    by_key = {m.asset_key: m for m in result.get_asset_materialization_events()}
    files = by_key[dg.AssetKey("price_files")].materialization.metadata
    assert "sin conexión" in str(files["cochilco_gold"].value)
    checks = {e.check_name: e for e in result.get_asset_check_evaluations()}
    assert set(checks) == {"serie_al_dia", "coincide_con_cochilco", "precio_base_vigente"}
    assert all(e.severity == dg.AssetCheckSeverity.WARN for e in checks.values())
    assert checks["coincide_con_cochilco"].passed
    assert checks["precio_base_vigente"].passed
    assert "Ejercicio académico" in (root / "reports" / "precios.md").read_text(encoding="utf-8")


def test_a_failed_price_check_does_not_fail_the_job(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    path = root / "configs" / "economics.yaml"
    text = path.read_text(encoding="utf-8")
    assert "price_usd_oz: 2750.0" in text
    path.write_text(text.replace("price_usd_oz: 2750.0", "price_usd_oz: 2400.0"), encoding="utf-8")
    result = materialize(root, selection=PRICE_SELECTION)
    assert result.success
    checks = {e.check_name: e.passed for e in result.get_asset_check_evaluations()}
    assert not checks["precio_base_vigente"]


def test_prices_job_fails_when_the_main_source_is_offline(tmp_path: Path) -> None:
    page = load_prices_config(ROOT / "configs" / "prices.yaml").primary.page
    result = materialize(
        make_project(tmp_path),
        raise_on_error=False,
        selection=PRICE_SELECTION,
        http=FakeHttp(offline=page),
    )
    assert not result.success
    assert not (tmp_path / "data" / "03_gold" / "gold_price_monthly.parquet").exists()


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
    # Los precios no dependen de los crudos.
    evaluations = [
        e
        for e in result.get_asset_check_evaluations()
        if e.asset_key != dg.AssetKey("gold_price_monthly")
    ]
    assert [(e.check_name, e.passed) for e in evaluations] == [("coincide_con_manifiesto", False)]
    assert not (root / "data" / "01_bronze").exists()


@pytest.mark.parametrize("exclude", [True, False])
def test_intervals_merged_follows_the_suspect_collar_setting(tmp_path: Path, exclude: bool) -> None:
    """El asset pasa `exclude_from_estimation` de `configs/silver.yaml` (ADR-033)."""
    (tmp_path / "pyproject.toml").touch()
    shutil.copytree(ROOT / "configs", tmp_path / "configs")
    config = tmp_path / "configs" / "silver.yaml"
    line = "exclude_from_estimation: true"
    text = config.read_text(encoding="utf-8")
    assert line in text
    config.write_text(text.replace(line, f"exclude_from_estimation: {exclude}"), encoding="utf-8")
    silver, gold = tmp_path / "data" / "02_silver", tmp_path / "data" / "03_gold"
    silver.mkdir(parents=True)
    gold.mkdir(parents=True)
    COLLAR.assign(coord_quality=["ok", "suspect"]).to_parquet(silver / "collar.parquet")
    silver_assay().to_parquet(silver / "assay.parquet")
    silver_lithology().to_parquet(silver / "lithology.parquet")
    build_traces(COLLAR, SURVEY).to_parquet(gold / "drillhole_traces.parquet")
    result = dg.materialize(
        [intervals_merged], resources={"paths": ProjectPaths(root=str(tmp_path))}
    )
    assert result.success
    merged = pd.read_parquet(gold / "intervals_merged.parquet")
    assert set(merged.loc[~merged["for_estimation"], "hole_id"]) == ({"E"} if exclude else set())


@pytest.mark.parametrize("server", ["up", "down", "none"])
def test_machine_learning_registers_the_model_only_with_a_server(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, server: str
) -> None:
    """Sin MLflow, o con MLflow caído, el pipeline corre igual y el modelo no se materializa."""
    (tmp_path / "pyproject.toml").touch()
    shutil.copytree(ROOT / "configs", tmp_path / "configs")
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "ml.md").write_text("# Reporte", encoding="utf-8")
    monkeypatch.setattr("orchestration.assets.read_inputs", lambda root: ml_inputs())
    monkeypatch.setattr("orchestration.assets.write_result", lambda root, given: ml_run())
    monkeypatch.delenv("MLFLOW_TRACKING_URI", raising=False)
    if server != "none":
        uri = empty_registry(tmp_path) if server == "up" else "http://127.0.0.1:9"
        monkeypatch.setenv("MLFLOW_TRACKING_URI", uri)
    result = dg.materialize(
        [machine_learning], resources={"paths": ProjectPaths(root=str(tmp_path))}
    )
    assert result.success
    done = {
        e.asset_key.to_user_string(): e
        for e in result.get_asset_materialization_events()
        if e.asset_key is not None
    }
    assert "ml_report" in done
    assert ("ml_grade_model" in done) is (server == "up")
    if server == "up":
        metadata = done["ml_grade_model"].materialization.metadata
        assert metadata["version"].value == 1
        assert metadata["la_sirve_la_api"].value is True
