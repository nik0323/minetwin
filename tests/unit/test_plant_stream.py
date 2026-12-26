"""Contrato del replay de la planta (`GET /plant/stream`)."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pandas as pd
import pytest
from api import plant
from api.app import create_app
from sqlalchemy import Engine, make_url

from minetwin.config import load_api_config, load_sources_config, load_variography_config
from minetwin.ml.serving import ChampionModel
from minetwin.plant.plant_io import OK
from minetwin.serving.database import connect_engine
from minetwin.serving.queries import InvalidFilterError
from minetwin.serving.replay import replay_rows
from tests.unit.test_ml_io import ROOT
from tests.unit.test_ml_io import config as ml_config
from tests.unit.test_plant_io import result

URL = "/plant/stream"


@pytest.fixture(scope="module")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[httpx.AsyncClient]:
    def hours(engine: Engine, timeout_s: int) -> pd.DataFrame:
        return result().hours

    monkeypatch.setattr(plant, "load_hours", hours)
    async with _client() as opened:
        yield opened


def _client(max_open: int = 2) -> httpx.AsyncClient:
    config = load_api_config(ROOT / "configs" / "api.yaml")
    limits = config.stream.model_copy(update={"max_open": max_open})
    engine = connect_engine(make_url("postgresql+psycopg://u:secreta@127.0.0.1:1/nada"))
    champion = ChampionModel("http://127.0.0.1:9", ml_config().registry)
    sources = load_sources_config(ROOT / "configs" / "sources.yaml")
    variography = load_variography_config(ROOT / "configs" / "variography.yaml")
    app = create_app(
        champion, engine, config.model_copy(update={"stream": limits}), sources, 0.5, variography
    )
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


def _events(text: str) -> list[dict[str, Any]]:
    out = []
    for block in text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "data" in fields:
            out.append({**fields, "data": json.loads(fields["data"])})
    return out


def test_an_unusable_assay_is_not_sent_as_a_value() -> None:
    hours = result().hours
    rows = replay_rows(hours, len(hours))
    assert [r["silica"] is not None for r in rows] == (hours["status"] == OK).tolist()
    assert len(rows[0]["sensors"]) == 19
    with pytest.raises(InvalidFilterError, match="van de 2017"):
        replay_rows(hours, 5, pd.Timestamp("2030-01-01").to_pydatetime())


@pytest.mark.anyio
async def test_the_stream_sends_consecutive_hours_and_an_end(client: httpx.AsyncClient) -> None:
    response = await client.get(URL, params={"hours": 3, "speed": 50})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    *sent, end = _events(response.text)
    assert [e["event"] for e in sent] == ["hour"] * 3
    assert (end["event"], end["data"]) == ("end", {"hours": 3})
    want = result().hours.iloc[:3]
    assert [pd.Timestamp(e["data"]["hour"]) for e in sent] == want["hour"].tolist()
    assert [e["data"]["forecast"] for e in sent] == pytest.approx(want["lab"].tolist())


@pytest.mark.anyio
async def test_a_cut_stream_continues_after_the_last_hour(client: httpx.AsyncClient) -> None:
    first = _events((await client.get(URL, params={"hours": 2, "speed": 50})).text)
    headers = {"Last-Event-ID": first[1]["id"]}
    again = _events((await client.get(URL, params={"hours": 1}, headers=headers)).text)
    assert pd.Timestamp(again[0]["data"]["hour"]) == result().hours["hour"].iloc[2]
    headers = {"Last-Event-ID": result().hours["hour"].iloc[-1].isoformat()}
    (end,) = _events((await client.get(URL, headers=headers)).text)
    assert end["data"] == {"hours": 0}


@pytest.mark.anyio
@pytest.mark.parametrize(
    "params",
    [
        {"speed": 0},
        {"speed": "nan"},
        {"speed": 1000},
        {"hours": 0},
        {"hours": 100_000},
        {"hours": 1000, "speed": 0.1},
        {"start": "2030-01-01T00:00:00"},
        {"start": "2017-06-01T00:00:00Z"},
    ],
)
async def test_errors_arrive_before_the_stream(
    client: httpx.AsyncClient, params: dict[str, Any]
) -> None:
    response = await client.get(URL, params=params)
    assert response.status_code == 422, response.text
    assert response.headers["content-type"] == "application/problem+json"


@pytest.mark.anyio
async def test_open_streams_are_limited_and_their_place_is_returned(
    client: httpx.AsyncClient,
) -> None:
    slow = {"hours": 5, "speed": 10}
    answers = await asyncio.gather(*(client.get(URL, params=slow) for _ in range(3)))
    assert sorted(a.status_code for a in answers) == [200, 200, 429]
    for _ in range(3):  # un error también devuelve su lugar
        assert (await client.get(URL, params={"start": "2030-01-01"})).status_code == 422
    answers = await asyncio.gather(*(client.get(URL, params=slow) for _ in range(2)))
    assert [a.status_code for a in answers] == [200, 200]


@pytest.mark.anyio
async def test_without_a_database_it_answers_503() -> None:
    async with _client() as opened:
        assert (await opened.get(URL)).status_code == 503
