"""Prueba de humo de la web (Streamlit `AppTest`) sobre un proyecto temporal (tarea 2.6)."""

import base64
import functools
import json
import re
import shutil
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import numpy as np
import pandas as pd
import pytest
import streamlit as st
from api.schemas_data import CaseResult, EconomicsRun
from streamlit.testing.v1 import AppTest

from minetwin.block_model.grid import blocks_from_cells
from minetwin.config import find_project_root, load_prices_config
from minetwin.economics.pit_io import TABLES as PIT_TABLES
from minetwin.economics.pit_io import result_frames as pit_frames
from minetwin.economics.plan_io import TABLES as PLAN_TABLES
from minetwin.economics.plan_io import result_frames as plan_frames
from minetwin.economics.prices_io import write_prices
from minetwin.geology.domain_validation import TABLES, build_domain_validation
from minetwin.geomet.geomet_io import TABLES as GEOMET_TABLES
from minetwin.geomet.geomet_io import result_frames as geomet_frames
from minetwin.geostats.ik_io import IkResult
from minetwin.geostats.kriging_io import estimate_domains
from minetwin.geostats.sgs_io import SgsResult
from minetwin.geostats.sgs_validation_io import TABLES as SGS_VALIDATION_TABLES
from minetwin.geostats.validation_io import TABLES as VALIDATION_TABLES
from minetwin.geostats.validation_io import ValidationResult
from minetwin.geostats.variography_io import DomainVariography, build_variography
from minetwin.geostats.variography_io import tables as variography_tables
from minetwin.io import api_client
from minetwin.io.api_client import ApiError
from minetwin.io.parquet import write_parquet_atomic
from minetwin.io.vtk import write_vtk_polydata
from minetwin.ml.ml_io import TABLES as ML_TABLES
from minetwin.ml.ml_io import result_frames as ml_frames
from minetwin.plant.plant_io import TABLES as PLANT_TABLES
from minetwin.plant.plant_io import metric
from minetwin.plant.plant_io import result_frames as plant_frames
from minetwin.viz.block_model3d import parent_cells
from minetwin.viz.datasets import build_datasets, from_parquet
from minetwin.viz.viewer_data import write_viewer_data
from tests.fixtures.public_sources import register_fake_prices
from tests.fixtures.web_api import WebApi, install, serve
from tests.unit.test_domain_validation import CONFIG as DOMAINS
from tests.unit.test_domain_validation import _merged as domain_merged
from tests.unit.test_geomet_io import run as geomet_run
from tests.unit.test_ik_io import run as ik_run
from tests.unit.test_kriging_io import cells as kriging_cells
from tests.unit.test_kriging_io import composites as kriging_composites
from tests.unit.test_kriging_io import config as kriging_config
from tests.unit.test_kriging_io import declustering as kriging_declustering
from tests.unit.test_kriging_io import models as kriging_models
from tests.unit.test_ml_io import result as ml_run
from tests.unit.test_pit_io import result as pit_run
from tests.unit.test_plan_io import result as plan_run
from tests.unit.test_plant_io import result as plant_run
from tests.unit.test_resources_io import run as resources_run
from tests.unit.test_sgs_io import run as sgs_run
from tests.unit.test_sgs_validation_io import run as sgs_validation_run
from tests.unit.test_validation_io import result as checked_result
from tests.unit.test_variography_io import composites as variography_composites
from tests.unit.test_variography_io import config as variography_config
from tests.unit.test_viewer_data import _gold
from tests.unit.test_viz_solids import tetra

ROOT = find_project_root(Path(__file__).parent)
APP = ROOT / "web" / "app.py"


@functools.cache
def variography_results() -> list[DomainVariography]:
    """Variografía del fixture, calculada una vez y solo si un test la usa."""
    return build_variography(variography_composites(), variography_config(), 7)


@functools.cache
def estimation_results() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Modelo de bloques del fixture de `test_kriging_io`, calculado una vez."""
    _, blocks = blocks_from_cells(kriging_cells(), 20.0, (10.0, 10.0, 5.0))
    return estimate_domains(
        kriging_composites(), kriging_models(), blocks, kriging_config(), kriging_declustering()
    )


@functools.cache
def sgs_result() -> SgsResult:
    """SGS del fixture de `test_sgs_io`, calculada una vez."""
    return sgs_run()


@functools.cache
def ik_result() -> IkResult:
    """IK del fixture de `test_ik_io`, calculado una vez."""
    return ik_run()


@functools.cache
def validation_result() -> ValidationResult:
    """Validación del fixture de `test_validation_io`, calculada una vez."""
    return checked_result()


DISCLAIMER = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"


@pytest.fixture(scope="module")
def server() -> Iterator[str]:
    with serve() as url:
        yield url


@pytest.fixture
def api(server: str, monkeypatch: pytest.MonkeyPatch) -> WebApi:
    st.cache_data.clear()
    st.cache_resource.clear()
    return install(server, monkeypatch)


@pytest.fixture
def project(template: Path, tmp_path: Path, api: WebApi, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Copia propia del proyecto: el test puede cambiar sus archivos."""
    shutil.copytree(template, tmp_path, dirs_exist_ok=True)
    api.root = tmp_path
    monkeypatch.setenv("MINETWIN_ROOT", str(tmp_path))
    return tmp_path


@pytest.fixture(scope="module")
def template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Proyecto con todas las tablas, armado una vez: calcularlas toma segundos."""
    tmp_path = tmp_path_factory.mktemp("proyecto")
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    configs = tmp_path / "configs"
    configs.mkdir()
    for name in (
        "project.yaml",
        "silver.yaml",
        "contrast.yaml",
        "domains.yaml",
        "variography.yaml",
        "kriging.yaml",
        "validation.yaml",
        "ik.yaml",
        "solids.yaml",
        "resources.yaml",
        "geomet.yaml",
        "ml.yaml",
        "economics.yaml",
        "mine_plan.yaml",
        "prices.yaml",
        "composites.yaml",
        "api.yaml",
        "plant.yaml",
    ):
        shutil.copy(ROOT / "configs" / name, configs / name)
    (configs / "domain_mapping.csv").write_text(
        "description,rock_type,domain,domain_code,domain_group\n"
        "Marble,MRBL,Marble,4,Host_Rock\n"
        "Skarn,SKRN,Skarn,5,Minz_Host\n"
        "Breccia,BX,Breccia,6,Breccia\n",
        encoding="utf-8",
    )
    gold = _gold(tmp_path)
    register_fake_prices(
        tmp_path / "data" / "external", load_prices_config(configs / "prices.yaml")
    )
    write_prices(tmp_path)
    write_viewer_data(gold)
    result = build_domain_validation(
        domain_merged(), DOMAINS, factor=0.5, dl_ppb=5.0, tolerance_m=0.001
    )
    for name, table in zip(
        TABLES, (result.contacts, result.profiles, result.classes, result.stats), strict=True
    ):
        write_parquet_atomic(table, gold / f"{name}.parquet")
    for name, frame in zip(
        ("variogram_experimental", "variogram_maps", "variogram_models", "variogram_azimuths"),
        variography_tables(variography_results()),
        strict=True,
    ):
        write_parquet_atomic(frame, gold / f"{name}.parquet")
    block_model, summary = estimation_results()
    write_parquet_atomic(block_model, gold / "block_model.parquet")
    write_parquet_atomic(summary, gold / "block_model_summary.parquet")
    write_parquet_atomic(kriging_composites(), gold / "composites_2m.parquet")
    write_parquet_atomic(ik_result().blocks, gold / "block_model_ik.parquet")
    write_parquet_atomic(sgs_result().block_stats, gold / "block_model_sgs_summary.parquet")
    resources = resources_run()
    write_parquet_atomic(resources.blocks, gold / "block_class.parquet")
    write_parquet_atomic(resources.summary, gold / "grade_tonnage_summary.parquet")
    write_parquet_atomic(resources.probability, gold / "probability_tonnage.parquet")
    for name, frame in zip(GEOMET_TABLES, geomet_frames(geomet_run()), strict=True):
        if name in ("geomet_summary", "geomet_arsenic_bins"):  # la web usa el corte del proyecto
            frame = frame.replace({"cutoff_gpt": {0.3: 0.5}}) if "cutoff_gpt" in frame else frame
        write_parquet_atomic(frame, gold / f"{name}.parquet")
    for name, frame in zip(ML_TABLES, ml_frames(ml_run()), strict=True):
        write_parquet_atomic(frame, gold / f"{name}.parquet")
    for name, frame in zip(PLANT_TABLES, plant_frames(plant_run()), strict=True):
        write_parquet_atomic(frame, gold / f"{name}.parquet")
    for name, frame in zip(PIT_TABLES, pit_frames(pit_run()), strict=True):
        write_parquet_atomic(frame, gold / f"{name}.parquet")
    for name, frame in zip(PLAN_TABLES, plan_frames(plan_run()), strict=True):
        write_parquet_atomic(frame, gold / f"{name}.parquet")
    simulated = sgs_validation_run()
    for name, frame in zip(
        SGS_VALIDATION_TABLES,
        (simulated.histogram, simulated.variogram, simulated.summary),
        strict=True,
    ):
        write_parquet_atomic(frame, gold / f"{name}.parquet")
    checks = validation_result()
    frames = (
        checks.global_check,
        checks.swaths,
        checks.crossval,
        checks.crossval_summary,
        checks.qkna,
    )
    for name, frame in zip(VALIDATION_TABLES, frames, strict=True):
        write_parquet_atomic(frame, gold / f"{name}.parquet")
    return tmp_path


def _html(app: AppTest) -> str:
    return " ".join(str(el.proto.body) for el in app.get("html"))


def _scene_meshes(app: AppTest) -> list[str]:
    """Nombres de las mallas de la escena 3D (primer gráfico Plotly de la página del visor)."""
    spec = json.loads(app.get("plotly_chart")[0].proto.spec)
    return [t["name"] for t in spec["data"] if t["type"] == "mesh3d"]


def _main_html(app: AppTest) -> str:
    return " ".join(str(el.proto.body) for el in app.main.get("html"))


def _viewer() -> AppTest:
    """Página del visor 3D, ya dibujada."""
    app = AppTest.from_file(str(APP), default_timeout=60)
    return app.switch_page("views/visor.py").run()


def _overview() -> AppTest:
    """Página de entrada, ya dibujada."""
    return AppTest.from_file(str(APP), default_timeout=60).run()


def test_overview_is_the_landing_page(project: Path) -> None:
    app = _overview()
    assert not app.exception
    assert app.title[0].value == "Resumen del proyecto"
    assert DISCLAIMER in app.warning[0].value
    assert DISCLAIMER in _main_html(app)
    assert len(app.get("plotly_chart")) == 4
    assert len(app.get("page_link")) == 4
    assert not app.info


def _figures(app: AppTest) -> list[str]:
    """Las cifras de la franja, como texto plano: `valor unidad rótulo`."""
    strip = next(h for h in map(str, (e.proto.body for e in app.get("html"))) if "mt-value" in h)
    cells = strip.split('<div class="mt-figure">')[1:]
    return [" ".join(re.sub(r"<[^>]+>", " ", c).replace("\u00a0", " ").split()) for c in cells]


def _overview_notes(app: AppTest) -> str:
    return " ".join(m.value for m in app.main.markdown)


def test_overview_figures_match_the_tables(project: Path) -> None:
    gold = project / "data" / "03_gold"
    # Valores distintos entre sí y entre escenarios: un cruce de columnas se nota.
    path = gold / "plan_summary.parquet"
    plan = pd.read_parquet(path)
    is_sgs = plan["scenario"] == "sgs"
    assert is_sgs.any()
    assert not is_sgs.all()
    for column, value in {
        "npv_total_p10_usd": -111e6,
        "npv_total_p50_usd": 222e6,
        "npv_total_p90_usd": 3333e6,
        "negative_share": 0.29,
    }.items():
        plan[column] = np.where(is_sgs, value, 7 * value)
    plan.to_parquet(path)
    path = gold / "grade_tonnage_summary.parquet"
    resources = pd.read_parquet(path)
    chosen = (resources["domain"] == "TOTAL") & (resources["category"] == "Clasificado")
    for column, value in {"ounces_p10": 4.1e6, "ounces_p50": 5.2e6, "ounces_p90": 6.3e6}.items():
        resources[column] = np.where(chosen, value, 9e6)
    resources.to_parquet(path)
    npv, negative, ounces, price = _figures(_overview())
    assert npv == "222 MUSD de VAN después de impuestos, P50 (P10–P90: -111 a 3 333)"
    assert negative.startswith("29 % ")
    assert ounces == "5.2 Moz de oro en el recurso clasificado, P50 (P10–P90: 4.1 a 6.3)"
    assert price == "3 000 USD/oz en 11-2026; el proyecto usa 2 750"


def test_overview_shows_the_alerts(project: Path) -> None:
    path = project / "data" / "03_gold" / "plan_summary.parquet"
    pd.read_parquet(path).assign(npv_usd=-1e6).to_parquet(path)
    notes = _overview_notes(_overview())
    assert "El caso base pierde valor" in notes
    assert "Sin alertas" not in notes


@pytest.mark.parametrize(
    ("table", "command", "charts"),
    [
        ("grade_tonnage_summary", "make resources", 3),
        ("plan_summary", "make plan", 2),
        ("price_summary", "make prices", 3),
    ],
)
def test_overview_shows_the_rest_when_a_table_is_missing(
    project: Path, table: str, command: str, charts: int
) -> None:
    (project / "data" / "03_gold" / f"{table}.parquet").unlink()
    app = _overview()
    assert not app.exception
    assert any(command in box.value for box in app.info)
    assert len(app.get("plotly_chart")) == charts
    assert "Sin revisar" in _overview_notes(app)
    assert "Sin alertas" not in _overview_notes(app)


def test_overview_without_plan_nor_resources_says_so(project: Path) -> None:
    gold = project / "data" / "03_gold"
    for name in ("plan_summary", "grade_tonnage_summary"):
        path = gold / f"{name}.parquet"
        pd.read_parquet(path).iloc[:0].to_parquet(path)
    app = _overview()
    assert not app.exception
    assert any("Ningún rajo" in box.value for box in app.info)
    assert any("No hay bloques simulados" in box.value for box in app.info)
    assert len(app.get("plotly_chart")) == 1
    assert "Ningún rajo paga su desmonte" in _overview_notes(app)
    assert "Sin revisar" in _overview_notes(app)  # el recurso


def test_overview_says_when_only_the_simulation_has_no_plan(project: Path) -> None:
    path = project / "data" / "03_gold" / "plan_summary.parquet"
    plan = pd.read_parquet(path)
    plan[plan["scenario"] != "sgs"].to_parquet(path)
    app = _overview()
    assert not app.exception
    assert "Con las leyes de la simulación, ningún rajo" in _overview_notes(app)


def test_viewer_page_renders(project: Path) -> None:
    app = _viewer()
    assert not app.exception
    assert app.title[0].value == "Visor de sondajes"
    assert len(app.get("plotly_chart")) == 2
    assert DISCLAIMER in _main_html(app)  # visible también con la barra lateral cerrada
    assert "sondajes en la selección" in _html(app)
    assert "2 sondajes" in _html(app)
    assert app.selectbox(key="hole").value == "A"  # más metros sobre 0.5 g/t


def test_viewer_filters_and_modes(project: Path) -> None:
    app = _viewer()
    app.select_slider(key="min_au").set_value(1.0).run()
    assert not app.exception
    app.segmented_control(key="mode").set_value("Dominio").run()
    app.segmented_control(key="frame").set_value("Todo").run()
    assert not app.exception
    app.selectbox(key="hole").set_value("B").run()
    assert not app.exception


def test_all_selected_keeps_segments_without_lithology(project: Path) -> None:
    # B 0–10 m tiene ensayo; se le quita la litología: con todos los dominios marcados sigue.
    gold = project / "data" / "03_gold"
    segments = pd.read_parquet(gold / "viewer_segments.parquet")
    segments.loc[segments["hole_id"] == "B", "domain"] = None
    segments.to_parquet(gold / "viewer_segments.parquet")
    app = _viewer()
    # 16 m ensayados (A: 2 + 4, B: 10): el tramo de B sin litología no se pierde.
    assert 'mt-value">16<span class="mt-unit">m' in _html(app)


def test_empty_selection_renders(project: Path) -> None:
    app = _viewer()
    app.pills(key="campaigns").set_value([]).run()
    assert not app.exception
    app.pills(key="campaigns").set_value([2005]).run()
    app.pills(key="domains").set_value([]).run()
    assert not app.exception
    assert "—" in _html(app)


def test_viewer_without_solids_has_no_solid_control(project: Path) -> None:
    app = _viewer()
    assert not app.exception
    assert not [p for p in app.get("button_group") if p.proto.label == "Sólidos de dominio"]


def test_viewer_draws_domain_solids(project: Path) -> None:
    gold = project / "data" / "03_gold"
    write_vtk_polydata(tetra(), gold / "solids" / "BX.vtk", "BX")
    write_vtk_polydata(tetra(20.0), gold / "solids" / "MB.vtk", "MB")
    pd.DataFrame({"domain": ["BX", "MB"], "volume_m3": [1.0e6, 2.0e6], "faces": [4, 4]}).to_parquet(
        gold / "domain_solids.parquet"
    )
    st.cache_resource.clear()
    app = _viewer()
    assert not app.exception
    assert app.pills(key="solids").value == ["BX"]  # brecha encendida por defecto
    assert _scene_meshes(app) == ["Sólido BX"]
    app.pills(key="solids").set_value(["BX", "MB"]).run()
    assert not app.exception
    assert _scene_meshes(app) == ["Sólido BX", "Sólido MB"]
    app.pills(key="solids").set_value([]).run()
    assert not app.exception


def _scene_names(app: AppTest) -> list[str]:
    spec = json.loads(app.get("plotly_chart")[0].proto.spec)
    return [str(t.get("name", "")) for t in spec["data"]]


def test_viewer_draws_the_block_model_on_demand(project: Path) -> None:
    app = _viewer()
    assert not app.exception
    assert not any(n.startswith("Bloques") for n in _scene_names(app))  # oculto por defecto
    app.selectbox(key="blocks").set_value("Ley OK").run()
    app.select_slider(key="block_grade").set_value(0.3).run()
    assert not app.exception
    assert "Bloques OK ≥ 0.3 g/t" in _scene_names(app)
    app.selectbox(key="blocks").set_value("Ley P90 (SGS)").run()
    assert "Bloques P90 ≥ 0.3 g/t" in _scene_names(app)
    app.selectbox(key="blocks").set_value("P(Au > corte)").run()
    app.select_slider(key="block_probability").set_value(0.1).run()
    assert not app.exception
    assert "Bloques con P(Au > corte) ≥ 10 %" in _scene_names(app)
    app.selectbox(key="blocks").set_value("Categoría").run()
    app.select_slider(key="block_grade").set_value(0.0).run()
    assert not app.exception
    assert any(n.endswith("(OK ≥ 0 g/t)") for n in _scene_names(app))
    app.selectbox(key="blocks").set_value("Recuperación de Au").run()
    assert not app.exception
    assert any(n.startswith("Recuperación de Au: ") for n in _scene_names(app))


def test_viewer_does_not_download_the_block_model(project: Path, api: WebApi) -> None:
    app = _viewer()
    app.selectbox(key="blocks").set_value("Ley OK").run()
    assert not app.exception
    assert "estimation/cells" in api.downloads
    assert "estimation/blocks" not in api.downloads  # la mayor parte de los datos de la web


def test_viewer_works_with_a_database_loaded_before_the_cells(project: Path, api: WebApi) -> None:
    api.absent = {"estimation/cells"}
    app = _viewer()
    assert not app.exception
    assert not app.error
    assert "make load-postgis" in app.sidebar.warning[0].value
    assert all(s.key != "blocks" for s in app.selectbox)
    assert _scene_names(app)  # los sondajes se ven igual


def test_the_viewer_cells_have_the_size_their_label_says(project: Path) -> None:
    tables = {
        t.name: from_parquet(t.content)
        for d in build_datasets(project)
        if d.name == "estimation"
        for t in d.tables
    }
    # Celdas de 20 m con bloques de 10 × 10 × 5 m.
    expected = parent_cells(tables["blocks"], (2, 2, 4))
    pd.testing.assert_frame_equal(
        tables["cells"][["x", "y", "z", "blocks"]].reset_index(drop=True),
        expected[["x", "y", "z", "blocks"]].reset_index(drop=True),
        check_dtype=False,
    )
    assert len(tables["cells"]) < len(tables["blocks"])


def test_viewer_without_block_model_has_no_block_control(project: Path) -> None:
    (project / "data" / "03_gold" / "block_model.parquet").unlink()
    app = _viewer()
    assert not app.exception
    assert all(s.key != "blocks" for s in app.selectbox)


def test_domains_page_renders(project: Path) -> None:
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/dominios.py").run()
    assert not app.exception
    assert app.title[0].value == "Dominios de estimación"
    assert len(app.get("plotly_chart")) == 2
    assert DISCLAIMER in _main_html(app)
    app.segmented_control(key="level").set_value("Litológico").run()
    assert not app.exception
    assert "Duro." in _html(app)  # Breccia|Marble, el par con más contactos


def test_variography_page_renders_and_switches(project: Path) -> None:
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/variografia.py").run()
    assert not app.exception
    assert app.title[0].value == "Variografía"
    assert len(app.get("plotly_chart")) == 3
    assert DISCLAIMER in _main_html(app)
    assert "compósitos" in _html(app)
    app.segmented_control(key="variable").set_value("Ley con tope").run()
    assert not app.exception
    assert "pepita" in _html(app)


def test_variography_page_without_tables_explains_how_to_fix(project: Path) -> None:
    (project / "data" / "03_gold" / "variogram_models.parquet").unlink()
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/variografia.py").run()
    assert "make variography" in app.error[0].value


def test_variography_page_with_no_models_says_so(project: Path) -> None:
    gold = project / "data" / "03_gold"
    models = pd.read_parquet(gold / "variogram_models.parquet")
    models.iloc[0:0].to_parquet(gold / "variogram_models.parquet")
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/variografia.py").run()
    assert not app.exception
    assert "Ningún dominio" in app.info[0].value


def test_estimation_page_renders_and_switches(project: Path) -> None:
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/estimacion.py").run()
    assert not app.exception
    assert app.title[0].value == "Estimación"
    assert len(app.get("plotly_chart")) == 1
    assert DISCLAIMER in _main_html(app)
    assert "bloques estimados" in _html(app)
    for view in ("Sección N-S", "Sección E-O"):
        app.segmented_control(key="view").set_value(view).run()
        assert not app.exception
    for layer in (
        "Ley SK",
        "σ OK",
        "Eficiencia",
        "E-type IK",
        "P(Au > corte)",
        "SGS P50",
        "SGS P90 − P10",
        "SGS P(Au > corte)",
        "Categoría",
        "As",
        "Recuperación de Au",
        "Penalidad por As",
    ):
        app.selectbox(key="layer").set_value(layer).run()
        assert not app.exception
    app.selectbox(key="layer").set_value("Categoría").run()
    assert "más claro = más confianza" in _html(app)


def test_estimation_page_without_tables_explains_how_to_fix(project: Path) -> None:
    (project / "data" / "03_gold" / "block_model.parquet").unlink()
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/estimacion.py").run()
    assert "make kriging" in app.error[0].value


def test_estimation_page_without_estimates_says_so(project: Path) -> None:
    gold = project / "data" / "03_gold"
    summary = pd.read_parquet(gold / "block_model_summary.parquet")
    summary.assign(estimated_blocks=0).to_parquet(gold / "block_model_summary.parquet")
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/estimacion.py").run()
    assert not app.exception
    assert "Ningún dominio" in app.info[0].value


def test_validation_page_renders_and_switches(project: Path) -> None:
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/validacion.py").run()
    assert not app.exception
    assert app.title[0].value == "Validación"
    assert len(app.get("plotly_chart")) == 3
    assert DISCLAIMER in _main_html(app)
    assert "vecino más cercano" in _html(app)
    assert "ganancia frente a usar la media" in _html(app)
    assert "P5–P95" in _html(app)
    assert "mejor que la media" not in _html(app)  # en el fixture la ley sigue una tendencia
    app.segmented_control(key="scheme").set_value("Plataforma").run()
    assert not app.exception
    for axis in ("Norte (Y)", "Cota (Z)"):
        app.segmented_control(key="axis").set_value(axis).run()
        assert not app.exception
    assert "plataforma" in _html(app)


def test_validation_page_without_tables_explains_how_to_fix(project: Path) -> None:
    (project / "data" / "03_gold" / "validation_global.parquet").unlink()
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/validacion.py").run()
    assert "make validation" in app.error[0].value


def test_validation_page_warns_when_kriging_does_not_beat_the_mean(project: Path) -> None:
    gold = project / "data" / "03_gold"
    summary = pd.read_parquet(gold / "validation_crossval_summary.parquet")
    summary.assign(skill=-0.08).to_parquet(gold / "validation_crossval_summary.parquet")
    table = pd.read_parquet(gold / "validation_global.parquet")
    table.assign(difference_low=0.1, difference_high=0.2).to_parquet(
        gold / "validation_global.parquet"
    )
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/validacion.py").run()
    assert not app.exception
    assert "por su ley media" in _html(app)
    assert "el muestreo por sí solo no la explica" in _html(app)
    app.segmented_control(key="scheme").set_value("Plataforma").run()
    assert "mejor que la media" in _html(app)
    assert "por su ley media" not in _html(app)  # lejos de los datos no se juzga el bloque


def test_validation_page_without_domains_says_so(project: Path) -> None:
    gold = project / "data" / "03_gold"
    table = pd.read_parquet(gold / "validation_global.parquet")
    table.iloc[0:0].to_parquet(gold / "validation_global.parquet")
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/validacion.py").run()
    assert not app.exception
    assert "nada que validar" in app.info[0].value


def test_simulation_page_renders_and_switches(project: Path) -> None:
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/simulacion.py").run()
    assert not app.exception
    assert app.title[0].value == "Simulación"
    assert len(app.get("plotly_chart")) == 2
    assert DISCLAIMER in _main_html(app)
    app.segmented_control(key="space").set_value("Ley (g/t)").run()
    assert not app.exception
    assert "variograma" in _html(app)


def test_simulation_page_without_tables_explains_how_to_fix(project: Path) -> None:
    (project / "data" / "03_gold" / "sgs_validation_summary.parquet").unlink()
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/simulacion.py").run()
    assert "make sgs-validation" in app.error[0].value


def test_simulation_page_without_domains_says_so(project: Path) -> None:
    gold = project / "data" / "03_gold"
    table = pd.read_parquet(gold / "sgs_validation_summary.parquet")
    table.iloc[0:0].to_parquet(gold / "sgs_validation_summary.parquet")
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/simulacion.py").run()
    assert not app.exception
    assert "No hay dominios simulados" in app.info[0].value


def test_resources_page_renders_and_switches(project: Path) -> None:
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/recursos.py").run()
    assert not app.exception
    assert app.title[0].value == "Recursos"
    assert len(app.get("plotly_chart")) == 4
    assert DISCLAIMER in app.warning[0].value  # etiqueta obligatoria (PLAN §6 M6), arriba
    assert DISCLAIMER in _main_html(app)
    assert "P10–P90" in _html(app)
    app.select_slider(key="cutoff").set_value(5.0).run()
    assert not app.exception
    assert "sin material sobre el corte" in _html(app)
    assert "Ningún bloque sobre el corte llega a Medido ni a Indicado" in _html(app)
    app.pills(key="domain").set_value("A").run()
    app.segmented_control(key="category").set_value("Medido + Indicado").run()
    assert not app.exception


def test_resources_page_without_simulated_blocks_says_so(project: Path) -> None:
    gold = project / "data" / "03_gold"
    table = pd.read_parquet(gold / "grade_tonnage_summary.parquet")
    table.iloc[0:0].to_parquet(gold / "grade_tonnage_summary.parquet")
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/recursos.py").run()
    assert not app.exception
    assert "No hay bloques simulados" in app.info[0].value


def test_resources_page_without_tables_explains_how_to_fix(project: Path) -> None:
    (project / "data" / "03_gold" / "grade_tonnage_summary.parquet").unlink()
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/recursos.py").run()
    assert "make resources" in app.error[0].value


def test_geomet_page_renders_and_switches(project: Path) -> None:
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/geometalurgia.py").run()
    assert not app.exception
    assert app.title[0].value == "Geometalurgia"
    assert len(app.get("plotly_chart")) == 4
    assert DISCLAIMER in app.warning[0].value
    assert "No hay ensayos metalúrgicos" in app.warning[0].value
    assert DISCLAIMER in _main_html(app)
    assert "recuperables, simulación P50" in _html(app)
    app.pills(key="domain").set_value("A").run()
    for layer in ("As", "Penalidad por As"):
        app.segmented_control(key="layer").set_value(layer).run()
        assert not app.exception
    app.segmented_control(key="view").set_value("Planta").run()
    assert not app.exception


def test_geomet_page_without_classified_blocks_says_so(project: Path) -> None:
    gold = project / "data" / "03_gold"
    table = pd.read_parquet(gold / "geomet_summary.parquet")
    table.iloc[0:0].to_parquet(gold / "geomet_summary.parquet")
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/geometalurgia.py").run()
    assert not app.exception
    assert "No hay bloques clasificados" in app.info[0].value


@pytest.mark.parametrize(
    ("table", "command"), [("geomet_summary", "make geomet"), ("block_model", "make kriging")]
)
def test_geomet_page_without_tables_explains_how_to_fix(
    project: Path, table: str, command: str
) -> None:
    (project / "data" / "03_gold" / f"{table}.parquet").unlink()
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/geometalurgia.py").run()
    assert command in app.error[0].value


def _ml_page() -> AppTest:
    app = AppTest.from_file(str(APP), default_timeout=60)
    return app.switch_page("views/ml.py").run()


def test_ml_page_renders_and_switches(project: Path) -> None:
    app = _ml_page()
    assert not app.exception
    assert app.title[0].value == "ML Lab"
    assert len(app.get("plotly_chart")) == 9
    assert "franja de" in _main_html(app)
    assert DISCLAIMER in app.warning[0].value
    assert DISCLAIMER in _main_html(app)
    app.pills(key="domain").set_value("MB").run()
    app.segmented_control(key="element").set_value("Cu").run()
    assert not app.exception


REQUEST = api_client.request_json


def _fake_api(url: str, path: str, payload: object = None, timeout_s: float = 10) -> object:
    """Respuestas de los modelos con la forma del contrato; lo demás lo contesta la API."""
    if not path.startswith("/ml/"):
        return REQUEST(url, path, payload, timeout_s)
    if path == "/ml/models":
        version = {
            "version": 2,
            "served": True,
            "created": "2026-12-23T12:00:00Z",
            "run_id": "abc",
            "r2_block": 0.57,
            "evaluation": "k1",
        }
        domains = [
            {
                "domain": name,
                "composites": 240,
                "bias": bias,
                "bias_uncapped": bias - 0.05,
                "rock_types": rocks,
                "elements": [
                    {"element": e, "min_ppm": 0.1, "typical_ppm": typical, "max_ppm": 1000.0}
                    for e in ("ag_ppm", "as_ppm", "cu_ppm", "zn_ppm")
                ],
            }
            for name, bias, rocks, typical in (
                ("BX", -0.1, ["MXBX", "TBX"], 40.0),
                ("MB", 0.2, ["MRWH"], 7.0),
            )
        ]
        serving = {"version": 2, "domains": domains}
        old = version | {"version": 1, "served": False, "evaluation": "k0", "r2_block": None}
        return {"registry_available": True, "versions": [version, old], "serving": serving}
    assert isinstance(payload, dict)
    (sample,) = payload["samples"]
    return {
        "model": {"name": "m", "version": 2},
        "disclaimer": DISCLAIMER,
        "predictions": [
            {
                "au_gpt": 0.004 * sample["as_ppm"],
                "p10_gpt": 0.0012,
                "p50_gpt": 0.002,
                "p90_gpt": 9.0,
                "domain_bias": -0.1 if sample["domain"] == "BX" else 0.2,
                "domain_bias_uncapped": -0.15 if sample["domain"] == "BX" else 0.15,
                "domain_composites": 240,
                "warnings": ["as fuera del rango"] if sample["as_ppm"] > 1000 else [],
            }
        ],
    }


def test_ml_page_tries_the_served_model(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("minetwin.io.api_client.request_json", _fake_api)
    app = _ml_page()
    assert not app.exception
    assert len(app.get("plotly_chart")) == 10
    # Cada dominio ofrece sus rocas y parte de sus valores típicos.
    assert app.selectbox(key="try_rock_BX").options == ["MXBX", "TBX"]
    assert app.number_input(key="try_as_ppm_BX").value == 40.0
    app.selectbox(key="try_domain").set_value("MB").run()
    assert app.selectbox(key="try_rock_MB").options == ["MRWH"]
    assert app.number_input(key="try_as_ppm_MB").value == 7.0
    app.number_input(key="try_as_ppm_MB").set_value(500.0).run()
    assert not app.exception
    html = _main_html(app)
    assert "2.00" in html
    assert "+20" in html
    assert "+15\u00a0%" in html  # contra el Au sin tope
    assert "0.0012" in html  # una ley baja no se muestra como 0.00
    assert "As fuera del rango" not in html
    app.number_input(key="try_as_ppm_MB").set_value(5000.0).run()
    assert "As fuera del rango" in _main_html(app)
    versions = app.dataframe[0].value
    assert versions["version"].tolist() == [2, 1]
    assert versions["comparable"].tolist() == [True, False]


def test_ml_page_keeps_predicting_when_only_mlflow_is_down(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake(url: str, path: str, payload: object = None, timeout_s: float = 10) -> object:
        answer = _fake_api(url, path, payload, timeout_s)
        assert isinstance(answer, dict)
        gone = {"registry_available": False, "versions": []}
        return answer | gone if path == "/ml/models" else answer

    monkeypatch.setattr("minetwin.io.api_client.request_json", fake)
    app = _ml_page()
    assert not app.exception
    assert len(app.get("plotly_chart")) == 10
    assert any("MLflow no responde" in i.value for i in app.info)


def test_ml_page_does_not_ask_for_the_models_on_every_click(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []

    def down(url: str, path: str, payload: object = None, timeout_s: float = 10) -> object:
        asked.append(path)
        if path == "/datasets":
            return REQUEST(url, path, payload, timeout_s)
        raise ApiError("la API no responde")

    monkeypatch.setattr("minetwin.io.api_client.request_json", down)
    app = _ml_page()
    app.pills(key="domain").set_value("MB").run()
    assert not app.exception
    assert asked == ["/datasets", "/ml/models"]
    assert any("la API no responde" in i.value for i in app.info)


def test_ml_page_works_without_a_registered_model(project: Path) -> None:
    app = _ml_page()
    assert not app.exception
    assert any("make ml-track" in i.value for i in app.info)


def test_ml_page_figures_match_the_tables(project: Path) -> None:
    metrics = ml_run().grade_metrics
    row = metrics[(metrics["model"] == "geochem") & (metrics["domain"] == "TOTAL")]
    r2 = row.groupby("scheme")["r2"].mean()
    values = _figures(_ml_page())
    assert values[0].startswith(f"{r2['block']:.2f}")
    assert values[3].startswith("20")  # el tramo mal logueado del fixture (m)


@pytest.mark.parametrize(
    ("prefixes", "message"),
    [
        (("ml_grade", "ml_domain"), "No hay suficientes grupos"),
        (("ml_anomal",), "No hay suficientes ensayos"),
    ],
)
def test_ml_page_says_when_a_case_is_empty(
    project: Path, prefixes: tuple[str, ...], message: str
) -> None:
    for path in (project / "data" / "03_gold").glob("ml_*.parquet"):
        if path.name.startswith(prefixes):
            pd.read_parquet(path).iloc[0:0].to_parquet(path)
    app = _ml_page()
    assert not app.exception
    assert any(message in i.value for i in app.info)


def test_ml_page_without_tables_explains_how_to_fix(project: Path) -> None:
    (project / "data" / "03_gold" / "ml_grade_metrics.parquet").unlink()
    assert "make ml" in _ml_page().error[0].value


def _plant_page() -> AppTest:
    return AppTest.from_file(str(APP), default_timeout=60).switch_page("views/planta.py").run()


def test_plant_page_renders_and_says_it_is_another_plant(project: Path) -> None:
    app = _plant_page()
    assert not app.exception
    assert app.title[0].value == "Planta"
    assert DISCLAIMER in app.warning[0].value
    assert "planta de flotación de hierro" in app.warning[0].value
    assert len(app.get("plotly_chart")) == 4
    r2 = metric(plant_run().metrics, 1, "lab", "r2")
    assert _figures(app)[0].startswith(f"{r2:.2f}")


def test_plant_replay_only_shows_assays_that_have_arrived(project: Path) -> None:
    app = _plant_page()
    app.slider(key="plant_position").set_value(100).run()
    spec = json.loads(app.get("plotly_chart")[0].proto.spec)
    traces = {t["name"]: t for t in spec["data"]}
    hours = plant_run().hours["hour"]
    assert pd.Timestamp(traces["Predicción"]["x"][-1]) == hours.iloc[171]
    sent = traces["Ensayo"]["y"]  # Plotly manda los arreglos en base64
    shown = np.frombuffer(base64.b64decode(sent["bdata"]), dtype=sent["dtype"])
    assert np.isnan(shown[-1])
    assert np.isfinite(shown[-2])
    app.toggle(key="plant_playing").set_value(True).run()
    assert app.session_state["plant_position"] == 102


def test_plant_page_without_tables_explains_how_to_fix(project: Path) -> None:
    (project / "data" / "03_gold" / "plant_gain.parquet").unlink()
    assert "make plant" in _plant_page().error[0].value


def test_pit_page_renders_and_switches(project: Path) -> None:
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/rajo.py").run()
    assert not app.exception
    assert app.title[0].value == "Rajo"
    assert len(app.get("plotly_chart")) == 3
    assert DISCLAIMER in app.warning[0].value
    assert "No es el valor del proyecto" in app.warning[0].value
    assert DISCLAIMER in _main_html(app)
    app.segmented_control(key="grade").set_value("Kriging").run()
    assert not app.exception
    app.toggle(key="unsaleable").set_value(True).run()
    assert not app.exception
    app.segmented_control(key="view").set_value("Sección N-S").run()
    assert not app.exception


def test_pit_page_without_a_pit_says_so(project: Path) -> None:
    gold = project / "data" / "03_gold"
    table = pd.read_parquet(gold / "pit_scenarios.parquet")
    table.assign(total_t=0.0).to_parquet(gold / "pit_scenarios.parquet")
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/rajo.py").run()
    assert not app.exception
    assert "Ningún rajo paga" in app.info[0].value


@pytest.mark.parametrize(
    ("table", "command"), [("pit_scenarios", "make pit"), ("block_model", "make kriging")]
)
def test_pit_page_without_tables_explains_how_to_fix(
    project: Path, table: str, command: str
) -> None:
    (project / "data" / "03_gold" / f"{table}.parquet").unlink()
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/rajo.py").run()
    assert command in app.error[0].value


def test_plan_page_renders_and_switches(project: Path) -> None:
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/plan.py").run()
    assert not app.exception
    assert app.title[0].value == "Plan y VAN"
    assert len(app.get("plotly_chart")) == 6
    assert DISCLAIMER in app.warning[0].value
    assert "Adónde va el dinero" in [s.value for s in app.subheader]
    assert "después de impuestos" in app.warning[0].value
    assert DISCLAIMER in _main_html(app)
    app.segmented_control(key="grade").set_value("Kriging").run()
    assert not app.exception
    assert "leyes del kriging" in _main_html(app)
    app.toggle(key="unsaleable").set_value(True).run()
    assert not app.exception


def test_plan_page_without_a_pit_says_so(project: Path) -> None:
    path = project / "data" / "03_gold" / "plan_summary.parquet"
    table = pd.read_parquet(path)
    table[table["scenario"] != "sgs_as"].to_parquet(path)
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/plan.py").run()
    app.toggle(key="unsaleable").set_value(True).run()
    assert not app.exception
    assert "sin vender el As alto" in app.info[0].value
    table.iloc[:0].to_parquet(path)
    st.cache_data.clear()
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/plan.py").run()
    assert not app.exception
    assert "Ningún rajo paga" in app.info[0].value


def test_plan_page_without_tables_explains_how_to_fix(project: Path) -> None:
    (project / "data" / "03_gold" / "mine_plan.parquet").unlink()
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/plan.py").run()
    assert "make plan" in app.error[0].value


def test_prices_page_renders_and_zooms(project: Path) -> None:
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/precios.py").run()
    assert not app.exception
    assert app.title[0].value == "Precio del oro"
    assert len(app.get("plotly_chart")) == 3
    assert DISCLAIMER in app.warning[0].value
    assert DISCLAIMER in _main_html(app)
    assert "3\u00a0000" in _main_html(app)
    app.segmented_control(key="range").set_value("Desde 1960").run()
    assert not app.exception


def test_prices_page_warns_when_the_base_price_is_far(project: Path) -> None:
    path = project / "configs" / "economics.yaml"
    text = path.read_text(encoding="utf-8")
    assert "price_usd_oz: 2750.0" in text
    path.write_text(text.replace("price_usd_oz: 2750.0", "price_usd_oz: 2400.0"), encoding="utf-8")
    st.cache_data.clear()
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/precios.py").run()
    assert not app.exception
    assert any("precio base" in box.value for box in app.info)


def test_prices_page_warns_when_the_sources_disagree(project: Path) -> None:
    gold = project / "data" / "03_gold"
    path = gold / "price_crosscheck.parquet"
    pd.read_parquet(path).assign(relative_difference=0.3).to_parquet(path)
    # La plata va un mes atrás: el rótulo del precio debe seguir al oro.
    sources = pd.read_parquet(gold / "price_sources.parquet")
    sources["last_month"] = pd.Timestamp("2026-10-01")
    sources.to_parquet(gold / "price_sources.parquet")
    st.cache_data.clear()
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/precios.py").run()
    assert not app.exception
    assert any("no coinciden" in box.value for box in app.info)
    assert "descarta errores" not in _main_html(app)
    assert "en 11-2026" in _main_html(app)


def test_prices_page_without_tables_explains_how_to_fix(project: Path) -> None:
    (project / "data" / "03_gold" / "price_summary.parquet").unlink()
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/precios.py").run()
    assert "make prices" in app.error[0].value


def test_viewer_adds_the_pit_by_phases(project: Path) -> None:
    app = _viewer()
    assert "Rajo por fases" not in app.get("plotly_chart")[0].proto.spec
    app.toggle(key="pit").set_value(True).run()
    assert not app.exception
    assert "Rajo por fases" in app.get("plotly_chart")[0].proto.spec


def test_project_page_renders(project: Path) -> None:
    app = AppTest.from_file(str(APP), default_timeout=60)
    app.switch_page("views/proyecto.py").run()
    assert not app.exception
    assert app.title[0].value == "Sobre el proyecto"
    assert DISCLAIMER in _main_html(app)


def test_viewer_without_tables_explains_how_to_fix(
    tmp_path: Path, api: WebApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copytree(ROOT / "configs", tmp_path / "configs")
    monkeypatch.setenv("MINETWIN_ROOT", str(tmp_path))
    api.root = tmp_path
    app = _viewer()
    assert "make viewer" in app.error[0].value
    assert "make load-postgis" in app.error[0].value


# --- los datos llegan por la API (8.2)

PAGES = sorted(p.stem for p in (ROOT / "web" / "views").glob("*.py"))


def _page(name: str) -> AppTest:
    app = AppTest.from_file(str(APP), default_timeout=60)
    return app.switch_page(f"views/{name}.py").run()


@pytest.mark.parametrize("name", PAGES)
def test_no_page_reads_the_data_folder(
    project: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """Con la web en una carpeta que solo tiene `configs/`, como en su imagen."""
    alone = project / "web"
    shutil.copytree(project / "configs", alone / "configs")
    monkeypatch.setenv("MINETWIN_ROOT", str(alone))
    app = _page(name)
    assert not app.exception
    assert not app.error
    assert app.title
    # Las tablas se comparten entre visitas: ninguna página puede modificarlas.
    import ui

    for dataset in build_datasets(project):
        for table in dataset.tables:
            shared = ui.load(dataset.name)[table.name]
            pd.testing.assert_frame_equal(shared, from_parquet(table.content))


@pytest.mark.parametrize("name", [p for p in PAGES if p != "proyecto"])
def test_without_the_api_every_page_says_how_to_start_it(
    project: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setenv("MINETWIN_API_URL", "http://127.0.0.1:9")
    app = _page(name)
    assert not app.exception
    shown = app.info if name == "resumen" else app.error
    assert "La API no responde" in shown[0].value
    assert "make up" in shown[0].value


def test_a_table_is_downloaded_once_until_it_changes(project: Path, api: WebApi) -> None:
    _page("recursos")
    assert sorted(api.downloads) == ["resources/probability", "resources/summary"]
    app = _page("recursos")
    app.select_slider(key="cutoff").set_value(5.0).run()
    assert len(api.downloads) == 2
    path = project / "data" / "03_gold" / "probability_tonnage.parquet"
    pd.read_parquet(path).iloc[:-1].to_parquet(path)
    ui_catalog_expires()
    _page("recursos")
    assert api.downloads[2:] == ["resources/probability"]  # la otra tabla no cambió


def ui_catalog_expires() -> None:
    """Pasan los 15 s que se guarda el catálogo."""
    import ui

    ui._catalog.clear()


def test_a_load_in_the_middle_does_not_mix_data(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = api_client.request_bytes
    monkeypatch.setattr(
        "minetwin.io.api_client.request_bytes", lambda *args: (real(*args)[0], "otra")
    )
    assert "recarga la página" in _page("recursos").error[0].value
    monkeypatch.setattr("minetwin.io.api_client.request_bytes", real)
    assert not _page("recursos").error


@pytest.mark.parametrize("dataset", ["solids", "estimation", "plan"])
def test_the_viewer_explains_a_cut_download(
    project: Path, monkeypatch: pytest.MonkeyPatch, dataset: str
) -> None:
    gold = project / "data" / "03_gold"
    write_vtk_polydata(tetra(), gold / "solids" / "BX.vtk", "BX")
    pd.DataFrame({"domain": ["BX"], "volume_m3": [1.0]}).to_parquet(gold / "domain_solids.parquet")
    real = api_client.request_bytes

    def cut(url: str, path: str) -> tuple[bytes, str]:
        if path.startswith(f"/datasets/{dataset}/"):
            raise ApiError("la API no responde")
        return real(url, path)

    monkeypatch.setattr("minetwin.io.api_client.request_bytes", cut)
    app = _page("visor")
    assert not app.exception
    assert "No se pudieron bajar los datos" in app.error[0].value


def _case_api(result: dict[str, object] | None, sent: list[object]) -> object:
    """API que resuelve un caso en dos consultas, con el esquema del contrato."""
    states = iter(["running", "done" if result else "failed"])

    def answer(url: str, path: str, payload: object = None, timeout_s: float = 10) -> object:
        if not path.startswith("/economics/"):
            return REQUEST(url, path, payload, timeout_s)
        if payload is not None:
            sent.append(payload)
        status = "queued" if payload is not None else next(states)
        over = status in ("done", "failed")
        run = EconomicsRun(
            disclaimer=DISCLAIMER,
            id=UUID(int=7),
            status=status,
            params={},
            created_at=datetime(2026, 12, 24, tzinfo=UTC),
            finished_at=None,
            result=CaseResult.model_validate(result) if over and result else None,
            error="error al resolver el caso" if status == "failed" else None,
        )
        return run.model_dump(mode="json")

    return answer


def test_plan_page_solves_a_case(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[object] = []
    plan = pd.read_parquet(project / "data" / "03_gold" / "plan_summary.parquet")
    npv = float(plan.set_index("scenario")["npv_usd"]["sgs"])
    year = {
        "year": 1,
        "rock_t": 1.0,
        "ore_t": 1.0,
        "taxes_usd": 0.0,
        "cash_usd": 1.0,
        "cumulative_npv_usd": 1.0,
    }
    result: dict[str, object] = {
        "feasible": True,
        "npv_usd": npv + 250e6,
        "taxes_usd": 120e6,
        "irr": None,
        "operating_years": 9.0,
        "largest_pit": True,
        "ore_t": 40e6,
        "years": [year],
    }
    monkeypatch.setattr("minetwin.io.api_client.request_json", _case_api(result, sent))
    app = _page("plan")
    charts = len(app.get("plotly_chart"))
    app.slider(key="case_price_usd_oz").set_value(3500.0)
    app.slider(key="case_discount_rate").set_value(8.0)
    app.button[0].click().run()
    assert not app.exception
    # Solo viaja lo que cambió, en las unidades de la API.
    assert sent == [{"price_usd_oz": 3500.0, "discount_rate": 0.08}]
    assert "+250 respecto del plan vigente" in _main_html(app)
    assert "paga 120 MUSD de impuestos en total" in _main_html(app)
    assert "puede quedar corto" in _main_html(app)
    assert len(app.get("plotly_chart")) == charts + 1


def test_plan_page_explains_a_case_without_a_plan(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("minetwin.io.api_client.request_json", _case_api({"feasible": False}, []))
    app = _page("plan")
    app.button[0].click().run()
    assert not app.exception
    assert any("ningún mineral paga la planta" in i.value for i in app.info)


def test_plan_page_says_when_a_case_fails(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("minetwin.io.api_client.request_json", _case_api(None, []))
    app = _page("plan")
    app.button[0].click().run()
    assert not app.exception
    assert "error al resolver el caso" in app.error[0].value


def test_a_case_is_not_compared_with_an_old_plan(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """La página sigue abierta mientras entra una carga nueva."""
    year = {
        "year": 1,
        "rock_t": 1.0,
        "ore_t": 1.0,
        "taxes_usd": 0.0,
        "cash_usd": 1.0,
        "cumulative_npv_usd": 1.0,
    }
    result: dict[str, object] = {
        "feasible": True,
        "npv_usd": 9e8,
        "taxes_usd": 1e8,
        "irr": 0.1,
        "operating_years": 9.0,
        "largest_pit": False,
        "ore_t": 40e6,
        "years": [year],
    }
    monkeypatch.setattr("minetwin.io.api_client.request_json", _case_api(result, []))
    app = _page("plan")
    path = project / "data" / "03_gold" / "plan_summary.parquet"
    pd.read_parquet(path).assign(npv_usd=9e8).to_parquet(path)
    app.button[0].click().run()
    assert not app.exception
    assert any("recarga la página" in i.value for i in app.info)
    assert "respecto del plan vigente" not in _main_html(app)
