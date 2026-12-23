"""Tests de contrato de la API (tarea 7.2, PLAN §8)."""

import subprocess
import sys
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pandas as pd
import pytest
from api.app import create_app, from_environment
from api.schemas import MAX_SAMPLES

from minetwin.ml.serving import ChampionModel, ModelUnavailableError
from tests.fixtures.ml_registry import empty_registry, register
from tests.unit.test_ml_io import ROOT, config, result

SAMPLE: dict[str, Any] = {
    "domain": "BX",
    "rock_type": "MXBX",
    "ag_ppm": 0.3,
    "as_ppm": 30.0,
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
    transport = httpx.ASGITransport(app=create_app(champion))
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
    return body


@pytest.mark.anyio
async def test_health_does_not_need_a_model(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.anyio
async def test_a_prediction_carries_range_bias_version_and_disclaimer(
    client: httpx.AsyncClient, champion: ChampionModel
) -> None:
    response = await client.post(URL, json={"samples": [SAMPLE, SAMPLE | {"as_ppm": 300.0}]})
    assert response.status_code == 200
    body = response.json()
    assert body["model"] == {"name": config().registry.model, "version": 1}
    assert "no es un reporte conforme a JORC" in body["disclaimer"]
    low, high = body["predictions"]
    assert 0 < low["p10_gpt"] <= low["p50_gpt"] <= low["p90_gpt"]
    assert high["au_gpt"] > low["au_gpt"]
    assert low["warnings"] == []
    table = result().grade_intervals.set_index("domain")
    assert low["domain_bias"] == pytest.approx(float(table["bias"].to_dict()["BX"]))
    # g/t en la API, ppb en el modelo.
    direct = champion.get().model.predict(pd.DataFrame([SAMPLE]))
    assert low["au_gpt"] == pytest.approx(float(direct["au_ppb"].iloc[0]) / 1000)


@pytest.mark.anyio
async def test_only_the_domain_and_one_element_are_required(client: httpx.AsyncClient) -> None:
    response = await client.post(URL, json={"samples": [{"domain": "BX", "as_ppm": 1e5}]})
    assert response.status_code == 200
    warnings = " ".join(response.json()["predictions"][0]["warnings"])
    for text in ("fuera del rango", "sin Ag", "sin Cu", "sin Zn", "sin roca"):
        assert text in warnings


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("samples", "expected"),
    [
        ([], "samples"),
        ([SAMPLE | {"as_ppm": -1}], "as_ppm"),
        ([SAMPLE | {"as_ppm": "mucho"}], "as_ppm"),
        ([SAMPLE | {"au_ppb": 5}], "au_ppb"),
        ([{"domain": "BX"}], "al menos un elemento"),
        ([SAMPLE | {"domain": "ZZ"}], "BX, MB, SK"),
        ([SAMPLE] * (MAX_SAMPLES + 1), "samples"),
    ],
)
async def test_a_bad_request_says_what_is_wrong(
    client: httpx.AsyncClient, samples: list[dict[str, Any]], expected: str
) -> None:
    body = _is_problem(await client.post(URL, json={"samples": samples}), 422)
    assert expected in str(body)


@pytest.mark.anyio
async def test_not_a_number_is_rejected(client: httpx.AsyncClient) -> None:
    text = '{"samples": [{"domain": "BX", "as_ppm": NaN}]}'
    response = await client.post(URL, content=text, headers={"content-type": "application/json"})
    _is_problem(response, 422)


@pytest.mark.anyio
async def test_models_lists_versions_and_what_the_served_one_knows(
    client: httpx.AsyncClient,
) -> None:
    body = (await client.get("/ml/models")).json()
    (version,) = body["versions"]
    assert (version["version"], version["served"]) == (1, True)
    assert 0 < version["r2_block"] < 1
    serving = body["serving"]
    assert [d["domain"] for d in serving["domains"]] == ["BX", "MB", "SK"]
    assert serving["rock_types"] == ["MRWH", "MXBX", "SKN"]
    assert [e["element"] for e in serving["elements"]] == ["ag_ppm", "as_ppm", "cu_ppm", "zn_ppm"]
    assert all(e["min_ppm"] < e["max_ppm"] for e in serving["elements"])


@pytest.mark.anyio
async def test_without_a_model_the_api_stays_up_and_explains(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    empty = ChampionModel(empty_registry(tmp_path_factory.mktemp("e")), config().registry)
    async with _client(empty) as client:
        body = _is_problem(await client.post(URL, json={"samples": [SAMPLE]}), 503)
        assert "make ml-track" in body["detail"]
        assert (await client.get("/ml/models")).json() == {"versions": [], "serving": None}
        assert (await client.get("/health")).status_code == 200


@pytest.mark.anyio
async def test_if_the_registry_is_down_models_says_so(
    champion: ChampionModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(self: ChampionModel) -> None:
        raise ModelUnavailableError("MLflow no responde")

    monkeypatch.setattr(ChampionModel, "versions", down)
    async with _client(champion) as client:
        _is_problem(await client.get("/ml/models"), 503)


@pytest.mark.anyio
async def test_unknown_routes_are_problems_too(client: httpx.AsyncClient) -> None:
    _is_problem(await client.get("/nada"), 404)
    _is_problem(await client.get(URL), 405)


@pytest.mark.anyio
async def test_the_contract_is_published_with_the_disclaimer(client: httpx.AsyncClient) -> None:
    body = (await client.get("/openapi.json")).json()
    assert set(body["paths"]) == {"/health", "/ml/models", URL}
    assert "no es un reporte conforme a JORC" in body["info"]["description"]


@pytest.mark.anyio
async def test_the_deployed_app_reads_its_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MINETWIN_ROOT", str(ROOT))
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:9")
    monkeypatch.setenv("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "0")
    monkeypatch.setenv("MLFLOW_HTTP_REQUEST_TIMEOUT", "2")
    transport = httpx.ASGITransport(app=from_environment())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.get("/health")).status_code == 200
        body = _is_problem(await client.post(URL, json={"samples": [SAMPLE]}), 503)
        assert "MLflow no responde" in body["detail"]


@pytest.mark.parametrize(
    ("absent", "module"), [("plotly", "api.app"), ("mlflow", "minetwin.viz.ml")]
)
def test_each_image_imports_only_what_it_installs(absent: str, module: str) -> None:
    """La imagen de la API no trae Plotly y la de la web no trae MLflow."""
    code = f"import sys; sys.modules[{absent!r}] = None; import {module}"
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr[-500:]
