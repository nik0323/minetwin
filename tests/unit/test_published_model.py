"""Modelo de ley guardado en la base (tarea 8.3)."""

import io
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from sqlalchemy import make_url

from minetwin.ml.serving import (
    RETRY_S,
    ChampionModel,
    ModelUnavailableError,
    ServedModel,
    VersionInfo,
)
from minetwin.serving import published_model
from minetwin.serving.database import DataUnavailableError, connect_engine
from minetwin.serving.published_model import PublishedModel, main, pack, unpack
from tests.fixtures.ml_registry import empty_registry, register
from tests.unit.test_grade_model import samples
from tests.unit.test_ml_io import ROOT, config
from tests.unit.test_ml_serving import Clock

DEAD = "postgresql://u:secreta@127.0.0.1:1/nada"
REGISTRY = config().registry


@pytest.fixture(scope="module")
def registered(tmp_path_factory: pytest.TempPathFactory) -> str:
    uri = empty_registry(tmp_path_factory.mktemp("publicado"))
    register(uri)
    return uri


@pytest.fixture(scope="module")
def served(registered: str) -> ServedModel:
    return ChampionModel(registered, REGISTRY).get()


class Table:
    """La tabla `published_model`, en memoria: responde las dos consultas de `PublishedModel`."""

    def __init__(self) -> None:
        self.row: tuple[VersionInfo, bytes] | None = None
        self.down = False
        self.downloads = 0

    @contextmanager
    def reading(self, *_: object) -> Iterator["Table"]:
        if self.down:
            raise DataUnavailableError("la base de datos no responde")
        yield self

    def execute(self, query: Any) -> "Table":
        self._whole = [c.name for c in query.selected_columns] != ["content"]
        return self

    def first(self) -> tuple[object, ...] | None:
        assert self._whole
        return None if self.row is None else tuple(vars(self.row[0]).values())

    def scalar_one(self) -> bytes:
        assert not self._whole
        assert self.row is not None
        self.downloads += 1
        return self.row[1]


@pytest.fixture
def table(monkeypatch: pytest.MonkeyPatch) -> Table:
    fake = Table()
    monkeypatch.setattr(published_model, "reading", fake.reading)
    return fake


def _info(version: int) -> VersionInfo:
    return VersionInfo(version, datetime(2026, 12, 29, tzinfo=UTC), "corrida", 0.6, "huella")


def _published(clock: Clock) -> PublishedModel:
    return PublishedModel(connect_engine(make_url(DEAD)), REGISTRY, 5, clock)


def test_the_model_predicts_the_same_after_the_trip(served: ServedModel) -> None:
    content = pack(served.model)
    pd.testing.assert_frame_equal(
        unpack(content).predict(samples()), served.model.predict(samples())
    )
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        assert {Path(n).suffix for n in archive.namelist()} == {".txt", ".json"}  # sin pickle


def test_it_downloads_the_model_only_when_it_changes(served: ServedModel, table: Table) -> None:
    clock = Clock()
    source = _published(clock)
    table.row = (_info(3), pack(served.model))
    assert source.get().version == 3
    assert source.versions() == [_info(3)]
    clock.now = REGISTRY.refresh_s + 1
    assert source.get().version == 3
    assert table.downloads == 1
    table.row = (_info(4), table.row[1])
    assert source.get().version == 3  # todavía no toca revisar
    clock.now *= 2
    assert source.get().version == 4
    assert table.downloads == 2


def test_without_a_model_it_says_how_to_publish_one(served: ServedModel, table: Table) -> None:
    clock = Clock()
    source = _published(clock)
    assert source.versions() == []
    with pytest.raises(ModelUnavailableError, match="make publish-data"):
        source.get()
    table.row = (_info(1), pack(served.model))
    clock.now = RETRY_S + 1  # no espera el plazo completo de revisión
    assert source.get().version == 1


def test_if_the_database_goes_down_the_loaded_model_keeps_answering(
    served: ServedModel, table: Table
) -> None:
    clock = Clock()
    source = _published(clock)
    table.down = True
    with pytest.raises(ModelUnavailableError, match="no responde"):
        source.versions()
    table.down, table.row, clock.now = False, (_info(1), pack(served.model)), RETRY_S + 1
    first = source.get()
    table.down, clock.now = True, clock.now + REGISTRY.refresh_s + 1
    assert source.get() is first
    assert source.versions() == [_info(1)]


def test_the_command_explains_what_is_missing(
    registered: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def run(uri: str) -> str:
        assert main(["--root", str(ROOT), "--tracking-uri", uri]) == 1
        shown = capsys.readouterr().err
        assert "secreta" not in shown
        return shown

    for name in ("MINETWIN_DATABASE_URL", "POSTGRES_HOST"):
        monkeypatch.delenv(name, raising=False)
    assert "MINETWIN_DATABASE_URL" in run(registered)
    monkeypatch.setenv("MINETWIN_DATABASE_URL", DEAD)
    assert "make ml-track" in run(empty_registry(tmp_path))
    assert "la base no guardó el modelo" in run(registered)
