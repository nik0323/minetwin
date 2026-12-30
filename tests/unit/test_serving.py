"""Capa de servicio sin base de datos: tablas, dirección y configuración (tarea 8.1)."""

from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, make_url

from minetwin.config import SourcesConfig, load_api_config, load_sources_config
from minetwin.economics.plan import base_case
from minetwin.serving import load
from minetwin.serving.assumptions import assumptions, lookup
from minetwin.serving.cases import CaseModel, case_result
from minetwin.serving.database import (
    DataUnavailableError,
    connect_engine,
    database_url,
    reading,
)
from minetwin.serving.frames import case_config, load_identity, serving_frames, sources
from tests.fixtures.pipeline import ROOT
from tests.fixtures.serving_gold import check_frames, make_serving_project

DEAD = "postgresql+psycopg://u:secreta@127.0.0.1:1/nada"


@pytest.fixture(scope="module")
def project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return make_serving_project(tmp_path_factory.mktemp("servicio"))


def test_every_table_has_its_columns(project: Path) -> None:
    check_frames(serving_frames(project))


def test_a_project_without_a_plan_can_be_loaded(tmp_path: Path) -> None:
    make_serving_project(tmp_path)
    pd.DataFrame({"scenario": []}).to_parquet(sources(tmp_path)["npv_distribution"], index=False)
    check_frames(serving_frames(tmp_path))


def test_grades_are_in_grams_per_tonne(project: Path) -> None:
    frames = serving_frames(project)
    assert frames["interval"]["au_gpt"].iloc[0] == 2.5
    assert frames["composite"][["au_gpt", "au_capped_gpt"]].iloc[0].tolist() == [2.5, 2.0]
    assert frames["drillhole"].set_index("hole_id").loc["05QD-1", "au_gpt"] == 2.5
    assert frames["block_summary"]["au_ok_gpt"].tolist() == [0.35, 0.9]
    block = frames["block"].query("i == 0 and j == 0 and k == 1")
    assert block[["au_ok", "p10", "p90"]].to_numpy().tolist() == [[0.2, 0.1, 0.4]]


def test_a_block_without_grade_keeps_its_row(project: Path) -> None:
    blocks = serving_frames(project)["block"].set_index(["i", "j", "k"])
    assert len(blocks) == 12
    assert blocks.loc[(1, 1, 2), ["au_ok", "p50", "category", "tonnes"]].isna().all()


def test_geometries(project: Path) -> None:
    holes = serving_frames(project)["drillhole"].set_index("hole_id")
    assert holes.loc["05QD-1", "geom"] == "POINT Z (1000.0 2000.0 150.0)"
    line = "LINESTRING Z (1000.0 2000.0 150.0, 1000.0 2000.0 146.0)"
    assert holes.loc["05QD-1", "trace"] == line
    # Con un punto, o sin traza, no hay línea.
    assert holes.loc[["06QD-2", "08QD-3"], "trace"].isna().all()


def test_planes_locate_each_level(project: Path) -> None:
    planes = serving_frames(project)["block_plane"]
    levels = {axis: part["at"].tolist() for axis, part in planes.groupby("axis")}
    assert levels == {"x": [1005.0, 1015.0], "y": [2005.0, 2015.0], "z": [102.5, 107.5, 112.5]}


def test_the_identity_follows_the_contents(project: Path, tmp_path: Path) -> None:
    config = case_config(project)
    first = load_identity(sources(project), config)
    other = make_serving_project(tmp_path)
    assert load_identity(sources(other), config) == first
    assert load_identity(sources(project), {**config, "economics": {}}) != first
    path = sources(other)["plan_summary"]
    changed = pd.read_parquet(path)
    changed["npv_usd"] = changed["npv_usd"] + 1
    changed.to_parquet(path, index=False)
    assert load_identity(sources(other), config) != first


def test_a_missing_table_is_named(tmp_path: Path) -> None:
    make_serving_project(tmp_path)
    sources(tmp_path)["block_geomet"].unlink()
    with pytest.raises(FileNotFoundError, match=r"block_geomet.*make pipeline"):
        serving_frames(tmp_path)


def test_database_url() -> None:
    assert database_url({}) is None
    stack = database_url({"POSTGRES_HOST": "db", "POSTGRES_USER": "u", "POSTGRES_PASSWORD": "a@b"})
    assert stack is not None
    assert (stack.host, stack.port, stack.password, stack.database) == (
        "db",
        5432,
        "a@b",
        "minetwin",
    )
    managed = database_url({"MINETWIN_DATABASE_URL": "postgres://u:p@h/x?sslmode=require"})
    assert managed is not None
    assert managed.drivername == "postgresql+psycopg"
    assert managed.query["sslmode"] == "require"


def test_an_unreachable_database_does_not_leak_its_address() -> None:
    engine = create_engine(DEAD, connect_args={"connect_timeout": 2})
    with pytest.raises(DataUnavailableError) as failure, reading(engine, 1):
        pass
    assert str(failure.value) == "la base de datos no responde"


def test_the_load_command_warns_about_pages_without_data(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MINETWIN_DATABASE_URL", DEAD)
    monkeypatch.setattr(load, "load_frames", lambda *args: {"plan": 4})
    assert load.main(["--root", str(project)]) == 0
    shown = capsys.readouterr().out
    assert "1 tablas, 4 filas" in shown
    assert "make ml" in shown
    assert "conjunto resources" not in shown
    # Las celdas salen de la simulación: con el kriging solo no basta.
    assert "conjunto estimation: falta block_model_sgs.zarr: corre `make sgs`" in shown


def test_load_command_explains_what_is_missing(
    project: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    for name in ("MINETWIN_DATABASE_URL", "POSTGRES_HOST"):
        monkeypatch.delenv(name, raising=False)
    assert load.main(["--root", str(project)]) == 1
    assert "MINETWIN_DATABASE_URL" in capsys.readouterr().err
    monkeypatch.setenv("MINETWIN_DATABASE_URL", DEAD)
    assert load.main(["--root", str(project)]) == 1
    shown = capsys.readouterr().err
    assert "make up" in shown
    assert "secreta" not in shown
    make_serving_project(tmp_path)
    sources(tmp_path)["block_model"].unlink()
    assert load.main(["--root", str(tmp_path)]) == 1
    assert "make pipeline" in capsys.readouterr().err


def test_api_yaml(tmp_path: Path) -> None:
    source = ROOT / "configs" / "api.yaml"
    config = load_api_config(source)
    assert config.page_size <= config.max_page_size
    assert set(config.economics.ranges) == {
        "price_usd_oz",
        "cost_factor",
        "capex_factor",
        "discount_rate",
        "plant_mt_y",
        "mining_mt_y",
        "max_benches_y",
        "metal_factor",
    }
    bad = tmp_path / "api.yaml"
    text = source.read_text(encoding="utf-8").replace("[0.5, 2.0]", "[2.0, 0.5]", 1)
    bad.write_text(text, encoding="utf-8")
    with pytest.raises(ValidationError, match="rangos vacíos"):
        load_api_config(bad)


def _model(blocks: pd.DataFrame, benches: pd.DataFrame, project: Path) -> CaseModel:
    return CaseModel.build("x", blocks, benches, case_config(project))


def test_a_case_without_ore_is_not_feasible(project: Path) -> None:
    frames = serving_frames(project)
    blocks, benches = frames["plan_case_block"], frames["plan_case_bench"]
    model = _model(blocks, benches, project)
    assert case_result(model, model.base)["feasible"] is True
    # Con este precio paga tan poco mineral que el mejor plan se lo salta.
    assert case_result(model, replace(model.base, price_usd_oz=1.0)) == {"feasible": False}
    empty = _model(blocks.iloc[:0], benches.iloc[:0], project)
    assert case_result(empty, empty.base) == {"feasible": False}


def test_a_case_says_when_it_uses_the_largest_pit(project: Path) -> None:
    frames = serving_frames(project)
    model = _model(frames["plan_case_block"], frames["plan_case_bench"], project)
    found = case_result(model, model.base)
    largest = model.config.nested.revenue_factors[-1]
    assert found["largest_pit"] is (found["revenue_factor"] == largest)


def test_a_plan_that_never_processes_ore_is_not_feasible(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    frames = serving_frames(project)
    model = _model(frames["plan_case_block"], frames["plan_case_bench"], project)
    years = pd.DataFrame({"year": [1], "rock_t": 1.0, "ore_t": 0.0, "cash_usd": -1.0})
    monkeypatch.setattr("minetwin.serving.cases.case_years", lambda *args: years)
    assert case_result(model, model.base) == {"feasible": False}


def test_the_items_of_a_case_add_up_to_its_value(project: Path) -> None:
    frames = serving_frames(project)
    model = _model(frames["plan_case_block"], frames["plan_case_bench"], project)
    found = case_result(model, model.base)
    items = found["present_value"]
    spent = sum(value for name, value in items.items() if name != "sales_usd")
    assert items["sales_usd"] - spent == pytest.approx(found["npv_usd"])
    for year in found["years"]:
        out = sum(year[f"{n}_usd"] for n in ("costs", "capex", "private_royalty", "taxes"))
        assert year["sales_usd"] - out == pytest.approx(year["cash_usd"])


def test_more_gold_is_worth_the_same_as_a_better_grade(project: Path) -> None:
    frames = serving_frames(project)
    blocks, benches = frames["plan_case_block"], frames["plan_case_bench"]
    model = _model(blocks, benches, project)
    richer = _model(blocks.assign(au_gpt=blocks["au_gpt"] * 1.1), benches, project)
    more = case_result(model, replace(model.base, metal_factor=1.1))
    assert more["npv_usd"] == pytest.approx(case_result(richer, richer.base)["npv_usd"])
    assert more["npv_usd"] > case_result(model, model.base)["npv_usd"]


SOURCES = load_sources_config(ROOT / "configs" / "sources.yaml")


def test_every_assumption_shows_its_current_value(project: Path) -> None:
    frames = serving_frames(project)
    model = _model(frames["plan_case_block"], frames["plan_case_bench"], project)
    limits = load_api_config(ROOT / "configs" / "api.yaml").economics
    found = assumptions(model, SOURCES, limits)
    values = {a["key"]: a["value"] for a in found["assumptions"]}
    assert values["economics.revenue.price_usd_oz"] == model.economics.revenue.price_usd_oz
    assert values["mine_plan.tax.income_rate"] == model.config.tax.income_rate
    for a in found["assumptions"]:
        assert (a["document"] is None) == (a["kind"] == "supuesto")
    base = base_case(model.economics, model.config)
    for lever in found["levers"]:
        assert lever["value"] == getattr(base, lever["name"])
        assert lever["min"] <= lever["value"] <= lever["max"]
        assert lever["assumption"] in values


def test_a_key_that_is_not_a_number_is_rejected() -> None:
    for key in ("economics.nada", "economics.pit", "nada"):
        with pytest.raises(KeyError):
            lookup({"economics": {"pit": {"slope_deg": 45.0}}}, key)


@pytest.mark.parametrize(
    "change",
    [
        {"documents": {}},
        {"assumptions": SOURCES.model_dump()["assumptions"] * 2},
        {"levers": [{**SOURCES.model_dump()["levers"][0], "assumption": "economics.nada"}]},
    ],
)
def test_sources_must_be_consistent(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SourcesConfig.model_validate({**SOURCES.model_dump(), **change})


def test_a_connection_is_not_reused_after_a_suspension() -> None:
    """Las máquinas publicadas se suspenden tras más de un minuto sin visitas (ADR-051)."""
    assert vars(connect_engine(make_url(DEAD)).pool)["_recycle"] <= 60
