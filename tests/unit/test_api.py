"""Tests de contrato de la API (tarea 7.2, PLAN §8)."""

import os
import subprocess
import sys
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pandas as pd
import pytest
import structlog
from api.app import MAX_BODY_BYTES, create_app, from_environment
from api.schemas import MAX_SAMPLES
from sqlalchemy import make_url

from minetwin.config import load_api_config, load_sources_config
from minetwin.ml.serving import ChampionModel, ModelUnavailableError
from minetwin.serving.database import connect_engine
from minetwin.serving.pages import load_pages_config
from tests.fixtures.ml_registry import empty_registry, register
from tests.unit.test_ml_io import ROOT, config, result

SAMPLE: dict[str, Any] = {
    "domain": "BX",
    "rock_type": "MXBX",
    "ag_ppm": 0.3,
    "as_ppm": 40.0,
    "cu_ppm": 10.0,
    "zn_ppm": 10.0,
}
URL = "/ml/predict/au"


@pytest.fixture(scope="module")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="module")
def champion(tmp_path_factory: pytest.TempPathFactory) -> ChampionModel:
    uri = empty_registry(tmp_path_factory.mktemp("api"))
    register(uri)
    return ChampionModel(uri, config().registry)


def _client(champion: ChampionModel) -> httpx.AsyncClient:
    # Sin base: las rutas de datos se prueban en `tests/integration/test_serving_db.py`.
    engine = connect_engine(make_url("postgresql+psycopg://u:secreta@127.0.0.1:1/nada"))
    sources = load_sources_config(ROOT / "configs" / "sources.yaml")
    pages = load_pages_config(ROOT / "configs")
    app = create_app(
        champion, engine, load_api_config(ROOT / "configs" / "api.yaml"), sources, pages
    )
    # Como un servidor real: el error llega como respuesta, no como excepción.
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


@pytest.fixture
async def client(champion: ChampionModel) -> AsyncIterator[httpx.AsyncClient]:
    async with _client(champion) as opened:
        yield opened


def _is_problem(response: httpx.Response, status: int) -> dict[str, Any]:
    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    body: dict[str, Any] = response.json()
    assert body["status"] == status
    assert {"type", "title", "detail", "instance"} <= set(body)
    assert len(response.content) < 10_000
    return body


@pytest.mark.anyio
async def test_health_does_not_need_a_model(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.anyio
async def test_a_prediction_is_the_one_of_the_model_in_grams_per_ton(
    client: httpx.AsyncClient, champion: ChampionModel
) -> None:
    two = [SAMPLE, SAMPLE | {"as_ppm": 1e6}]
    response = await client.post(URL, json={"samples": two})
    assert response.status_code == 200
    body = response.json()
    assert body["model"] == {"name": config().registry.model, "version": 1}
    assert "no es un reporte conforme a JORC" in body["disclaimer"]
    assert "con tope" in body["target"]
    direct = champion.get().model.predict(pd.DataFrame(two)).to_dict("records")
    for got, want in zip(body["predictions"], direct, strict=True):
        for name in ("au", "p10", "p50", "p90"):
            assert got[f"{name}_gpt"] == pytest.approx(want[f"{name}_ppb"] / 1000)
        for name in ("domain_bias", "domain_bias_uncapped", "domain_composites", "warnings"):
            assert got[name] == want[name]
    assert body["predictions"][0]["warnings"] == []
    assert "As" in body["predictions"][1]["warnings"][0]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("samples", "expected"),
    [
        ([], "samples"),
        ([SAMPLE | {"as_ppm": -1}], "as_ppm"),
        ([SAMPLE | {"as_ppm": "30"}], "as_ppm"),
        ([SAMPLE | {"as_ppm": True}], "as_ppm"),
        ([SAMPLE | {"as_ppm": None}], "as_ppm"),
        ([{k: v for k, v in SAMPLE.items() if k != "zn_ppm"}], "zn_ppm"),
        ([{k: v for k, v in SAMPLE.items() if k != "rock_type"}], "rock_type"),
        ([SAMPLE | {"au_ppb": 5}], "au_ppb"),
        ([SAMPLE | {"domain": "ZZ"}], "BX, MB, SK"),
        ([SAMPLE | {"rock_type": "SKN"}], "MXBX"),
        ([SAMPLE] * (MAX_SAMPLES + 1), "samples"),
        ([SAMPLE | {"domain": "Z" * 5000}], "domain"),
        ([SAMPLE | {f"clave{k}": k for k in range(5000)}], "clave0"),
        ([SAMPLE | {"c" * 50_000: 1}], "ccc"),
    ],
)
async def test_a_bad_request_says_what_is_wrong(
    client: httpx.AsyncClient, samples: list[dict[str, Any]], expected: str
) -> None:
    body = _is_problem(await client.post(URL, json={"samples": samples}), 422)
    assert expected in str(body)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "text",
    [
        '{"samples": [{"domain": "BX", "as_ppm": NaN}]}',
        '{"samples": [{"domain": "\\ud800", "rock_type": "MXBX"}]}',
        '{"samples": [{"domain": "BX", "\\ud800": 1}]}',
        "{roto",
    ],
)
async def test_text_that_is_not_valid_data_is_rejected(
    client: httpx.AsyncClient, text: str
) -> None:
    response = await client.post(URL, content=text, headers={"content-type": "application/json"})
    _is_problem(response, 422)


@pytest.mark.anyio
@pytest.mark.parametrize("declared", [True, False])
async def test_a_huge_body_is_rejected_before_reading_it_all(
    client: httpx.AsyncClient, declared: bool
) -> None:
    async def chunks() -> AsyncIterator[bytes]:
        for _ in range(3):
            yield b" " * (MAX_BODY_BYTES // 2)

    content = b" " * (MAX_BODY_BYTES + 1) if declared else chunks()
    _is_problem(await client.post(URL, content=content), 413)


@pytest.mark.anyio
async def test_an_unexpected_failure_is_a_problem_without_details(
    champion: ChampionModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(self: ChampionModel) -> None:
        raise KeyError("C:/ruta/secreta")

    monkeypatch.setattr(ChampionModel, "get", broken)
    async with _client(champion) as client:
        body = _is_problem(await client.post(URL, json={"samples": [SAMPLE]}), 500)
    assert "secreta" not in str(body)


@pytest.mark.anyio
async def test_models_lists_versions_and_what_the_served_one_knows(
    client: httpx.AsyncClient,
) -> None:
    body = (await client.get("/ml/models")).json()
    assert body["registry_available"] is True
    (version,) = body["versions"]
    assert (version["version"], version["served"]) == (1, True)
    assert 0 < version["r2_block"] < 1
    domains = body["serving"]["domains"]
    table = result().grade_intervals.set_index("domain")
    assert [d["domain"] for d in domains] == ["BX", "MB", "SK"]
    assert [d["rock_types"] for d in domains] == [["MXBX"], ["MRWH"], ["SKN"]]
    for d in domains:
        assert d["bias"] == pytest.approx(float(table["bias"].to_dict()[d["domain"]]))
        elements = [e["element"] for e in d["elements"]]
        assert elements == ["ag_ppm", "as_ppm", "cu_ppm", "zn_ppm"]
        assert all(e["min_ppm"] < e["typical_ppm"] < e["max_ppm"] for e in d["elements"])


@pytest.mark.anyio
async def test_the_list_marks_the_version_that_really_answers(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """El alias ya apunta a la 2, pero la API todavía responde con la 1."""
    uri = empty_registry(tmp_path_factory.mktemp("two"))
    register(uri)
    champion = ChampionModel(uri, config().registry)
    champion.get()
    register(uri)
    async with _client(champion) as client:
        body = (await client.get("/ml/models")).json()
    assert body["serving"]["version"] == 1
    assert {v["version"]: v["served"] for v in body["versions"]} == {2: False, 1: True}


@pytest.mark.anyio
async def test_without_a_model_the_api_stays_up_and_explains(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    empty = ChampionModel(empty_registry(tmp_path_factory.mktemp("e")), config().registry)
    async with _client(empty) as client:
        body = _is_problem(await client.post(URL, json={"samples": [SAMPLE]}), 503)
        assert "make ml-track" in body["detail"]
        models = (await client.get("/ml/models")).json()
        assert models == {"registry_available": True, "versions": [], "serving": None}
        assert (await client.get("/health")).status_code == 200


@pytest.mark.anyio
async def test_if_the_registry_is_down_the_loaded_model_is_still_described(
    champion: ChampionModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(self: ChampionModel) -> None:
        raise ModelUnavailableError("MLflow no responde")

    champion.get()
    monkeypatch.setattr(ChampionModel, "versions", down)
    async with _client(champion) as client:
        body = (await client.get("/ml/models")).json()
        assert body["registry_available"] is False
        assert body["versions"] == []
        assert body["serving"]["version"] == 1
        monkeypatch.setattr(ChampionModel, "get", down)
        _is_problem(await client.get("/ml/models"), 503)


@pytest.mark.anyio
async def test_unknown_routes_are_problems_too(client: httpx.AsyncClient) -> None:
    _is_problem(await client.get("/nada"), 404)
    _is_problem(await client.get(URL), 405)


@pytest.mark.anyio
async def test_the_contract_is_published_with_the_disclaimer(client: httpx.AsyncClient) -> None:
    body = (await client.get("/openapi.json")).json()
    assert set(body["paths"]) == {
        "/health",
        "/ml/models",
        URL,
        "/plant/stream",
        "/drillholes",
        "/drillholes/{hole_id}",
        "/drillholes/{hole_id}/trace",
        "/composites",
        "/variograms",
        "/variograms/{domain}/{variable}",
        "/block-model/summary",
        "/block-model/bench/{z}",
        "/block-model/section",
        "/resources",
        "/economics/npv-distribution",
        "/economics/assumptions",
        "/economics/run",
        "/economics/runs/{run_id}",
        "/variography",
        "/pages/rocks",
        "/pages/validation",
        "/pages/resources",
        "/pages/mine",
        "/pages/prices",
        "/ml/results",
        "/plant/results",
        "/grinding/results",
        "/scene",
        "/scene/{layer}",
    }
    names = set(body["components"]["schemas"]["CaseRequest"]["properties"])
    assert names == set(load_api_config(ROOT / "configs" / "api.yaml").economics.ranges)
    assert "no es un reporte conforme a JORC" in body["info"]["description"]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "path",
    [
        "/drillholes?limit=0",
        "/drillholes?limit=1001",
        "/drillholes?offset=-1",
        "/drillholes?bbox=1,2,3",
        "/drillholes?bbox=3,0,1,1",
        "/drillholes?bbox=nan,0,1,1",
        "/composites?min_au=nan",
        "/block-model/bench/nan",
        "/block-model/bench/2000?field=au_ppb",
        "/block-model/section?axis=z&value=1",
        "/block-model/section?axis=x",
        "/resources?cutoff=-1",
        "/economics/npv-distribution?scenario=otro",
        "/economics/runs/no-es-un-uuid",
        "/drillholes/%00",
        "/drillholes/a%00b/trace",
        "/drillholes?domain=%00",
        "/composites?domain=a%00b",
        "/variograms/%00/x",
        "/variograms/BX/%00",
        "/resources?class=%00",
    ],
)
async def test_a_bad_filter_is_rejected_without_the_database(
    client: httpx.AsyncClient, path: str
) -> None:
    _is_problem(await client.get(path), 422)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "body",
    [
        {"price_usd_oz": 1},
        {"max_benches_y": 1.5},
        {"plant_mt_y": "mucho"},
        {"precio": 3000},
        {"discount_rate": None, "cost_factor": 5},
    ],
)
async def test_a_case_out_of_range_is_rejected(
    client: httpx.AsyncClient, body: dict[str, Any]
) -> None:
    _is_problem(await client.post("/economics/run", json=body), 422)


@pytest.mark.anyio
async def test_without_a_database_the_data_routes_say_so(client: httpx.AsyncClient) -> None:
    for response in (
        await client.get("/drillholes"),
        await client.post("/economics/run", json={}),
        await client.get("/economics/runs/00000000-0000-0000-0000-000000000000"),
    ):
        body = _is_problem(response, 503)
        assert body["detail"] == "la base de datos no responde"


@pytest.mark.anyio
async def test_the_deployed_app_reads_its_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MINETWIN_ROOT", str(ROOT))
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:9")
    # Se fijan y se borran para que `monkeypatch` las restaure al terminar.
    for name in ("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "MLFLOW_HTTP_REQUEST_TIMEOUT"):
        monkeypatch.setenv(name, "9")
        monkeypatch.delenv(name)
    structlog.reset_defaults()
    transport = httpx.ASGITransport(app=from_environment())
    # Sin configurar, structlog escribe las variables de cada error, con sus contraseñas.
    assert structlog.is_configured()
    structlog.reset_defaults()
    # MLflow reintenta por minutos con sus valores de fábrica.
    assert os.environ["MLFLOW_HTTP_REQUEST_MAX_RETRIES"] == "0"
    assert float(os.environ["MLFLOW_HTTP_REQUEST_TIMEOUT"]) <= 5
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.get("/health")).status_code == 200
        body = _is_problem(await client.post(URL, json={"samples": [SAMPLE]}), 503)
        assert "MLflow no responde" in body["detail"]


@pytest.mark.anyio
async def test_the_model_can_come_from_the_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MINETWIN_ROOT", str(ROOT))
    monkeypatch.setenv("MINETWIN_MODEL_SOURCE", "otra")
    with pytest.raises(ValueError, match="MINETWIN_MODEL_SOURCE"):
        from_environment()
    monkeypatch.setenv("MINETWIN_MODEL_SOURCE", "database")
    monkeypatch.setenv("MINETWIN_DATABASE_URL", "postgresql://u:secreta@127.0.0.1:1/nada")
    monkeypatch.setattr("minetwin.ml.serving.ChampionModel.get", _never)
    transport = httpx.ASGITransport(app=from_environment())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        body = _is_problem(await client.post(URL, json={"samples": [SAMPLE]}), 503)
    assert "la base de datos no responde" in body["detail"]
    structlog.reset_defaults()


def _never(*_: object) -> None:
    raise AssertionError("no debe consultar MLflow")


def test_the_api_loads_only_what_it_uses() -> None:
    """Su imagen no trae Plotly, y publicada no usa MLflow, que demora el arranque en frío."""
    code = (
        "import sys; sys.modules['plotly'] = None; import api.app; "
        "assert 'mlflow' not in sys.modules"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr[-500:]
