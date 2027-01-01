"""Carga en PostGIS y contrato de la API de datos, contra una base temporal (tarea 8.1)."""

import threading
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import dagster as dg
import httpx
import pytest
import yaml
from api.app import create_app
from orchestration.assets import serving_database
from orchestration.resources import ProjectPaths
from sqlalchemy import Engine, delete, func, insert, select, text

from minetwin.config import load_api_config, load_sources_config
from minetwin.economics.plan_io import SENSITIVITY_SCENARIO
from minetwin.grinding.grinding_io import TABLES as GRINDING_TABLES
from minetwin.grinding.grinding_io import result_frames as grinding_frames
from minetwin.ml.serving import ChampionModel
from minetwin.plant.plant_io import TABLES as PLANT_TABLES
from minetwin.plant.plant_io import result_frames as plant_frames
from minetwin.serving import load, queries
from minetwin.serving.cases import INTERRUPTED, CaseRunner, QueueFullError
from minetwin.serving.database import connect_engine, current_load, reading
from minetwin.serving.frames import case_config, serving_frames
from minetwin.serving.lab import PLANT_TABLES as PLANT_VIEW_TABLES
from minetwin.serving.pages import load_pages_config
from minetwin.serving.published_model import PublishedModel, publish
from minetwin.serving.schema import drillhole, economics_run, web_table
from minetwin.serving.web_tables import build_datasets, to_parquet
from tests.fixtures.ml_registry import empty_registry, register
from tests.fixtures.pipeline import ROOT
from tests.fixtures.serving_db import temporary_database
from tests.fixtures.serving_gold import make_serving_project
from tests.unit.test_grinding_io import result as grinding_run
from tests.unit.test_ml_io import config as ml_config
from tests.unit.test_plant_io import result as plant_run
from tests.unit.test_scene import scene_tables

pytestmark = pytest.mark.docker
CONFIG = load_api_config(ROOT / "configs" / "api.yaml")


@pytest.fixture(scope="module")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="module")
def project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = make_serving_project(tmp_path_factory.mktemp("servicio"))
    for name, frame in zip(PLANT_TABLES, plant_frames(plant_run()), strict=True):
        frame.to_parquet(root / "data" / "03_gold" / f"{name}.parquet")
    for name, frame in zip(GRINDING_TABLES, grinding_frames(grinding_run()), strict=True):
        frame.to_parquet(root / "data" / "03_gold" / f"{name}.parquet")
    return root


@pytest.fixture(scope="module")
def engine(project: Path) -> Iterator[Engine]:
    with temporary_database() as url:
        opened = connect_engine(url)
        load.load_project(opened, project)
        yield opened
        opened.dispose()


@pytest.fixture
async def client(engine: Engine) -> AsyncIterator[httpx.AsyncClient]:
    champion = ChampionModel("http://127.0.0.1:9", ml_config().registry)
    sources = load_sources_config(ROOT / "configs" / "sources.yaml")
    pages = load_pages_config(ROOT / "configs")
    app = create_app(champion, engine, CONFIG, sources, pages)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as opened:
        yield opened


async def _get(client: httpx.AsyncClient, url: str, status: int = 200, **params: Any) -> Any:
    response = await client.get(url, params=params)
    assert response.status_code == status, response.text
    if status != 200:
        assert response.headers["content-type"] == "application/problem+json"
    return response.json()


async def _finished(client: httpx.AsyncClient, location: str) -> dict[str, Any]:
    limit = time.monotonic() + 30
    while time.monotonic() < limit:
        body: dict[str, Any] = await _get(client, location)
        if body["status"] in ("done", "failed"):
            return body
        time.sleep(0.05)
    raise AssertionError("el caso no terminó")


# --- carga


def test_nulls_stay_null_and_geometry_is_spatial(engine: Engine) -> None:
    with engine.connect() as connection:
        nan = "SELECT count(*) FROM serving.interval WHERE au_gpt = 'NaN' OR domain = 'NaN'"
        assert connection.execute(text(nan)).scalar() == 0
        nulls = "SELECT count(*) FROM serving.interval WHERE au_gpt IS NULL AND sample_id IS NULL"
        assert connection.execute(text(nulls)).scalar() == 1
        # Una cadena vacía no es un nulo.
        assert connection.execute(
            text("SELECT count(*) FROM serving.interval WHERE domain = ''")
        ).scalar()
        length = "SELECT ST_3DLength(trace) FROM serving.drillhole WHERE hole_id = '05QD-1'"
        assert connection.execute(text(length)).scalar() == 4.0


def test_a_failed_load_changes_nothing(engine: Engine, project: Path) -> None:
    frames = serving_frames(project)
    with reading(engine, 5) as connection:
        before = current_load(connection)
    broken = {**frames, "plan": frames["plan"].drop(columns="npv_usd")}
    with pytest.raises(ValueError, match=r"plan.*npv_usd"):
        load.load_frames(engine, broken, "otra", case_config(project), [])
    with reading(engine, 5) as connection:
        assert current_load(connection) == before
        assert connection.execute(select(func.count()).select_from(drillhole)).scalar() == 3


def test_a_reader_never_mixes_two_loads(engine: Engine, project: Path) -> None:
    """La carga espera a quien está leyendo; si no, vería las tablas nuevas vacías."""
    frames, config = serving_frames(project), case_config(project)
    with reading(engine, 20) as connection:
        before = current_load(connection)
        everything = (engine, frames, before, config, build_datasets(project))
        worker = threading.Thread(target=load.load_frames, args=everything)
        worker.start()
        worker.join(3)
        assert worker.is_alive()
        assert queries.drillholes(connection, 10, 0).total == 3
        assert len(queries.variogram_detail(connection, "BX", "au_ppb_cap")["experimental"]) == 2
    worker.join(30)
    assert not worker.is_alive()
    with reading(engine, 5) as connection:
        assert queries.drillholes(connection, 10, 0).total == 3


def test_reading_cannot_write(engine: Engine) -> None:
    with pytest.raises(Exception, match="read-only"), reading(engine, 5) as connection:
        connection.execute(text("DELETE FROM serving.drillhole"))


# --- conjuntos de la web


def test_the_web_tables_are_stored_whole(engine: Engine, project: Path) -> None:
    want = {(d.name, t.name): t for d in build_datasets(project) for t in d.tables}
    assert set(PLANT_VIEW_TABLES) <= set(want)
    with reading(engine, 5) as connection:
        assert queries.web_versions(connection) == {k: t.version for k, t in want.items()}
        for key, table in want.items():
            assert queries.web_content(connection, *key).content == table.content


def test_an_unknown_web_table_is_not_found(engine: Engine) -> None:
    with (
        reading(engine, 5) as connection,
        pytest.raises(queries.NotFoundError, match="nada"),
    ):
        queries.web_content(connection, "plan", "nada")


def test_the_published_model_survives_a_new_load(
    engine: Engine, project: Path, tmp_path: Path
) -> None:
    uri = empty_registry(tmp_path)
    register(uri)
    champion = ChampionModel(uri, ml_config().registry)
    served, (info,) = champion.get(), champion.versions()
    for _ in range(2):  # reemplaza, no acumula
        publish(engine, served, info)
    load.load_project(engine, project)
    source = PublishedModel(engine, ml_config().registry, 5)
    assert source.versions() == [info]
    assert source.get().model.domains == served.model.domains


# --- sondajes y compósitos


@pytest.mark.anyio
async def test_drillholes_are_paged_and_filtered(client: httpx.AsyncClient) -> None:
    page = await _get(client, "/drillholes", limit=2, offset=1)
    assert (page["total"], page["limit"], page["offset"]) == (3, 2, 1)
    assert [h["hole_id"] for h in page["items"]] == ["06QD-2", "08QD-3"]
    assert "geom" not in page["items"][0]

    async def names(**params: Any) -> list[str]:
        return [h["hole_id"] for h in (await _get(client, "/drillholes", **params))["items"]]

    assert await names(bbox="1050,2050,1250,2150") == ["06QD-2"]
    assert await names(campaign=2005) == ["05QD-1"]
    assert await names(domain="MB") == ["05QD-1", "06QD-2"]
    assert await names(domain="' OR 1=1 --") == []


@pytest.mark.anyio
async def test_a_hole_and_its_trace(client: httpx.AsyncClient) -> None:
    hole = await _get(client, "/drillholes/05QD-1")
    assert hole["collar"]["au_gpt"] == 2.5
    assert [s["depth_m"] for s in hole["survey"]] == [0.0, 4.0]
    assert [i["au_gpt"] for i in hole["intervals"]] == [2.5, None]
    trace = await _get(client, "/drillholes/05QD-1/trace")
    assert trace["points"] == hole["survey"]
    # Existe pero no tiene traza ni ensayos: listas vacías, no un 404.
    empty = await _get(client, "/drillholes/08QD-3")
    assert (empty["survey"], empty["intervals"]) == ([], [])
    assert "no hay un sondaje" in (await _get(client, "/drillholes/nada", 404))["detail"]
    await _get(client, "/drillholes/nada/trace", 404)


@pytest.mark.anyio
async def test_composites(client: httpx.AsyncClient) -> None:
    assert (await _get(client, "/composites"))["total"] == 3
    rich = await _get(client, "/composites", min_au=1)
    assert [c["au_capped_gpt"] for c in rich["items"]] == [2.0]
    assert (await _get(client, "/composites", domain="MB", min_au=0))["total"] == 1


# --- variogramas, bloques y recursos


@pytest.mark.anyio
async def test_variograms(client: httpx.AsyncClient) -> None:
    listed = await _get(client, "/variograms")
    assert listed == [{"domain": "BX", "variable": "au_ppb_cap", "samples": 2}]
    found = await _get(client, "/variograms/BX/au_ppb_cap")
    assert found["model"]["nugget"] == 1.0
    assert [p["lag"] for p in found["experimental"]] == [0, 1]
    await _get(client, "/variograms/BX/nada", 404)


@pytest.mark.anyio
async def test_block_model(client: httpx.AsyncClient) -> None:
    summary = await _get(client, "/block-model/summary")
    assert (summary["blocks"], summary["x_min"], summary["z_max"]) == (12, 1005.0, 112.5)
    assert summary["fields"]["au_ok"] == "g/t"
    assert [d["domain"] for d in summary["domains"]] == ["BX", "MB"]

    bench = await _get(client, "/block-model/bench/104")
    assert (bench["z"], bench["unit"]) == (102.5, "g/t")
    # k = 0: au_ppb_ok de los bloques 0, 3, 6 y 9, ordenados por Este y Norte.
    assert bench["value"] == pytest.approx([0.1, 0.4, 0.7, 1.0])
    assert bench["x"] == [1005.0, 1005.0, 1015.0, 1015.0]
    assert bench["y"] == [2005.0, 2015.0, 2005.0, 2015.0]
    cut = await _get(client, "/block-model/bench/104", cutoff=0.5)
    assert cut["value"] == pytest.approx([0.7, 1.0])
    assert cut["domain"] == ["MB", "MB"]
    # El bloque sin ley no aparece.
    assert len((await _get(client, "/block-model/bench/9999"))["value"]) == 3
    assert (await _get(client, "/block-model/bench/104", cutoff=99))["value"] == []


@pytest.mark.anyio
async def test_sections(client: httpx.AsyncClient) -> None:
    north = await _get(client, "/block-model/section", axis="x", value=1000, field="p90")
    assert north["at"] == 1005.0
    assert north["across"] == [2005.0] * 3 + [2015.0] * 3
    assert north["z"] == [102.5, 107.5, 112.5] * 2
    assert north["value"] == pytest.approx([0.2, 0.4, 0.6, 0.8, 1.0, 1.2])
    east = await _get(client, "/block-model/section", axis="y", value=2015)
    assert east["across"] == [1005.0] * 3 + [1015.0] * 2


@pytest.mark.anyio
async def test_resources_use_the_nearest_cutoff(client: httpx.AsyncClient) -> None:
    query: dict[str, Any] = {"cutoff": 0.35, "class": "Indicado", "domain": "TOTAL"}
    body = await _get(client, "/resources", **query)
    assert [r["cutoff_gpt"] for r in body["items"]] == [0.3]
    assert "JORC" in body["disclaimer"]
    everything = (await _get(client, "/resources"))["items"]
    assert len(everything) == 12
    assert everything[0]["grade_gpt_p50"] is None


# --- economía


@pytest.mark.anyio
async def test_npv_distribution(client: httpx.AsyncClient) -> None:
    body = await _get(client, "/economics/npv-distribution")
    assert body["scenario"] == SENSITIVITY_SCENARIO
    for risk in {b["risk"] for b in body["bins"]}:
        assert sum(b["share"] for b in body["bins"] if b["risk"] == risk) == pytest.approx(1)


@pytest.mark.anyio
async def test_the_current_case_repeats_the_pipeline_plan(client: httpx.AsyncClient) -> None:
    response = await client.post("/economics/run", json={})
    assert response.status_code == 202
    location = response.headers["location"]
    done = await _finished(client, location)
    assert done["status"] == "done", done
    plan = await _get(client, "/economics/npv-distribution")
    assert done["result"]["npv_usd"] == pytest.approx(plan["npv_usd"], rel=1e-9)
    assert done["result"]["npv_pretax_usd"] == pytest.approx(plan["npv_pretax_usd"], rel=1e-9)
    assert done["result"]["taxes_usd"] == pytest.approx(
        sum(year["taxes_usd"] for year in done["result"]["years"])
    )
    assert done["result"]["ore_t"] == pytest.approx(plan["ore_t"], rel=1e-9)
    assert done["result"]["years"][-1]["cumulative_npv_usd"] == pytest.approx(plan["npv_usd"])
    # El mismo caso no se calcula dos veces.
    again = await client.post("/economics/run", json={})
    assert again.headers["location"] == location
    assert again.json()["status"] == "done"


@pytest.mark.anyio
async def test_the_assumptions_carry_their_source(client: httpx.AsyncClient) -> None:
    body = await _get(client, "/economics/assumptions")
    case = await client.post("/economics/run", json={})
    for lever in body["levers"]:
        assert lever["value"] == case.json()["params"][lever["name"]]
    assert {a["kind"] for a in body["assumptions"]} == {"ley", "referencia", "supuesto"}
    assert "JORC" in body["disclaimer"]


@pytest.mark.anyio
async def test_another_price_changes_the_plan(client: httpx.AsyncClient) -> None:
    base = await _finished(
        client, (await client.post("/economics/run", json={})).headers["location"]
    )
    body = {"price_usd_oz": 9000}
    rich = await _finished(
        client, (await client.post("/economics/run", json=body)).headers["location"]
    )
    assert rich["params"]["price_usd_oz"] == 9000
    assert rich["params"]["discount_rate"] == base["params"]["discount_rate"]
    assert rich["result"]["npv_usd"] > base["result"]["npv_usd"]


@pytest.mark.anyio
async def test_an_unknown_run(client: httpx.AsyncClient) -> None:
    await _get(client, "/economics/runs/00000000-0000-0000-0000-000000000000", 404)


@pytest.mark.anyio
async def test_a_case_saved_by_an_older_version_can_still_be_read(
    client: httpx.AsyncClient, engine: Engine
) -> None:
    year = {"year": 1, "rock_t": 1.0, "ore_t": 1.0, "cash_usd": 1.0}
    old = {"feasible": True, "npv_usd": 1.0, "years": [{**year, "cumulative_npv_usd": 1.0}]}
    run_id = uuid.uuid4()
    with engine.begin() as connection:
        connection.execute(
            insert(economics_run).values(
                id=run_id, load_id="vieja", params={}, params_key="v", status="done", result=old
            )
        )
    body = await _get(client, f"/economics/runs/{run_id}")
    with engine.begin() as connection:
        connection.execute(delete(economics_run).where(economics_run.c.id == run_id))
    year = body["result"]["years"][0]
    assert year["sales_usd"] is year["taxes_usd"] is None


@pytest.mark.anyio
async def test_the_scene_follows_the_loaded_tables(
    client: httpx.AsyncClient, engine: Engine
) -> None:
    missing = await _get(client, "/scene", 404)
    assert "faltan datos para la escena" in missing["detail"]
    tables = scene_tables()
    with engine.begin() as connection:
        # Lo que hubiera de antes se repone al final.
        saved = connection.execute(select(web_table)).mappings().all()
        connection.execute(delete(web_table))
        for (dataset, name), frame in tables.items():
            content = to_parquet(frame)
            connection.execute(
                insert(web_table).values(
                    dataset=dataset,
                    name=name,
                    version="1",
                    rows=len(frame),
                    bytes=len(content),
                    content=content,
                )
            )
    body = await _get(client, "/scene")
    assert body["facts"]["holes"] == 3
    layer = await client.get("/scene/surface")
    assert layer.status_code == 200
    assert layer.headers["etag"] == f'"{body["layers"]["surface"]["version"]}"'
    assert len(layer.content) == body["grid"][0] * body["grid"][1] * 4 * 4
    await _get(client, "/scene/nada", 404)
    with engine.begin() as connection:
        connection.execute(delete(web_table))
        if saved:
            connection.execute(insert(web_table), [dict(row) for row in saved])


def _pending(engine: Engine, key: str, age_s: int) -> uuid.UUID:
    """Un caso en espera que no es de este proceso, pedido hace `age_s` segundos."""
    with engine.begin() as connection:
        found: uuid.UUID = connection.execute(
            insert(economics_run)
            .values(id=uuid.uuid4(), load_id="otra", params={}, params_key=key, status="queued")
            .values(created_at=func.now() - timedelta(seconds=age_s))
            .returning(economics_run.c.id)
        ).scalar_one()
    return found


def _wait(runner: CaseRunner, run_id: uuid.UUID) -> dict[str, Any]:
    limit = time.monotonic() + 30
    while time.monotonic() < limit:
        found = runner.get(run_id)
        if found["status"] in ("done", "failed"):
            return found
        time.sleep(0.05)
    raise AssertionError("el caso no terminó")


def test_an_abandoned_case_is_closed_and_a_recent_one_is_not(engine: Engine) -> None:
    """El reciente puede ser de otra API que usa la misma base."""
    lost = _pending(engine, "perdido", CONFIG.economics.stale_after_s + 5)
    recent = _pending(engine, "reciente", 0)
    runner = CaseRunner(engine, CONFIG.economics, 5)
    found = runner.get(lost)
    assert (found["status"], found["error"]) == ("failed", INTERRUPTED)
    assert runner.get(recent)["status"] == "queued"
    runner.close()
    with engine.begin() as connection:
        connection.execute(delete(economics_run).where(economics_run.c.id == recent))


def test_a_cut_connection_does_not_block_the_queue(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    limits = CONFIG.economics.model_copy(update={"max_queued": 1, "stale_after_s": 0})
    runner = CaseRunner(engine, limits, 5)
    finish = runner._finish

    def cut(*args: Any, **kwargs: Any) -> None:
        raise ConnectionError("se cortó")

    monkeypatch.setattr(runner, "_finish", cut)
    lost = runner.submit({"price_usd_oz": 5001.0})["id"]
    while lost in runner.live:
        time.sleep(0.05)
    monkeypatch.setattr(runner, "_finish", finish)
    # Pedir otro no choca con la cola llena, y el perdido se puede volver a pedir.
    assert _wait(runner, runner.submit({"price_usd_oz": 5002.0})["id"])["status"] == "done"
    again = _wait(runner, runner.submit({"price_usd_oz": 5001.0})["id"])
    assert (again["status"], again["error"]) == ("done", None)
    runner.close()


def test_the_queue_and_the_store_have_a_limit(engine: Engine) -> None:
    limits = CONFIG.economics.model_copy(update={"max_queued": 1, "max_stored": 2})
    runner = CaseRunner(engine, limits, 5)
    waiting = _pending(engine, "en espera", 0)
    with pytest.raises(QueueFullError):
        runner.submit({"price_usd_oz": 4321.0})
    with engine.begin() as connection:
        connection.execute(delete(economics_run).where(economics_run.c.id == waiting))
    for price in (4001.0, 4002.0, 4003.0):
        _wait(runner, runner.submit({"price_usd_oz": price})["id"])
    runner.close()
    with engine.connect() as connection:
        stored = connection.execute(select(func.count()).select_from(economics_run)).scalar_one()
    assert stored == 3  # dos terminados y el último, que aún no lo estaba al borrar


def test_the_same_case_written_another_way_is_not_repeated(engine: Engine) -> None:
    runner = CaseRunner(engine, CONFIG.economics, 5)
    base = runner.model().base
    first = runner.submit({"discount_rate": 0.0})["id"]
    assert runner.submit({"discount_rate": -0.0})["id"] == first
    current = runner.submit({})["id"]
    assert runner.submit({"max_benches_y": base.max_benches_y})["id"] == current
    _wait(runner, current)
    runner.close()


def test_a_plan_from_another_configuration_is_not_loaded(tmp_path: Path, engine: Engine) -> None:
    """Editar un YAML sin rehacer el plan mezclaría costos viejos con precios nuevos."""
    make_serving_project(tmp_path)
    path = tmp_path / "configs" / "economics.yaml"
    values = yaml.safe_load(path.read_text(encoding="utf-8"))
    values["revenue"]["price_usd_oz"] *= 1.2
    path.write_text(yaml.safe_dump(values), encoding="utf-8")
    with reading(engine, 5) as connection:
        before = current_load(connection)
    with pytest.raises(load.StalePlanError, match="make plan"):
        load.load_project(engine, tmp_path)
    with reading(engine, 5) as connection:
        assert current_load(connection) == before


@pytest.mark.anyio
@pytest.mark.parametrize("cutoff", [0.35, 0.7, 0.9, 1e300, -1e300, 1e-300])
async def test_the_cutoff_includes_its_own_value(
    engine: Engine, client: httpx.AsyncClient, cutoff: float
) -> None:
    """La columna es `real`: 0.7 guardado es menor que 0.7 en doble precisión."""
    kept = (await _get(client, "/block-model/bench/104", field="au_ok"))["value"]
    cut = (await _get(client, "/block-model/bench/104", field="au_ok", cutoff=cutoff))["value"]
    assert cut == [v for v in kept if v >= cutoff]


def test_a_database_without_data_says_so() -> None:
    with temporary_database() as url:
        empty = connect_engine(url)
        with pytest.raises(Exception, match="make load-postgis"), reading(empty, 5):
            pass
        empty.dispose()


def test_the_dagster_asset_loads_the_project(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with temporary_database() as url:
        monkeypatch.setenv("MINETWIN_DATABASE_URL", url.render_as_string(hide_password=False))
        done = dg.materialize(
            [serving_database], resources={"paths": ProjectPaths(root=str(project))}
        )
        assert done.success
        opened = connect_engine(url)
        with reading(opened, 5) as connection:
            assert queries.drillholes(connection, 1, 0).total == 3
        opened.dispose()


@pytest.mark.anyio
async def test_the_grinding_page_reads_the_loaded_tables(client: httpx.AsyncClient) -> None:
    response = await client.get("/grinding/results")
    assert response.status_code == 200, response.text
    body = response.json()
    want = grinding_run().tradeoff.iloc[0]
    fine = next(t for t in body["targets"] if t["step"] == -10)
    assert fine["gold_full"] == pytest.approx(want["gold_change"])
    assert "no es un reporte conforme a JORC" in body["disclaimer"]


@pytest.mark.anyio
async def test_the_plant_replay_reads_the_loaded_table(client: httpx.AsyncClient) -> None:
    response = await client.get("/plant/stream", params={"hours": 2, "speed": 50})
    assert response.status_code == 200, response.text
    sent = [line for line in response.text.splitlines() if line.startswith("id: ")]
    want = plant_run().hours["hour"].iloc[:2]
    assert sent == [f"id: {hour.isoformat()}" for hour in want]
