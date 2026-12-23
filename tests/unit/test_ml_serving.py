"""Tests del modelo vigente que sirve la API (tarea 7.2)."""

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException

from minetwin.ml.grade_model import GradeModel
from minetwin.ml.serving import RETRY_S, ChampionModel, ModelUnavailableError
from tests.fixtures.ml_registry import empty_registry, register
from tests.unit.test_grade_model import samples
from tests.unit.test_ml_io import config

REGISTRY = config().registry


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture(scope="module")
def registered(tmp_path_factory: pytest.TempPathFactory) -> str:
    uri = empty_registry(tmp_path_factory.mktemp("serving"))
    register(uri)
    return uri


def _failing(error: Exception, calls: list[int]) -> Callable[..., None]:
    def fail(*_: object, **__: object) -> None:
        calls.append(1)
        raise error

    return fail


def test_without_a_registered_model_it_says_how_to_get_one(tmp_path: Path) -> None:
    uri, clock = empty_registry(tmp_path), Clock()
    champion = ChampionModel(uri, REGISTRY, clock)
    assert champion.versions() == []
    with pytest.raises(ModelUnavailableError, match="make ml-track"):
        champion.get()
    register(uri)
    clock.now = RETRY_S + 1  # no espera el plazo completo de revisión
    assert champion.get().version == 1


def test_the_served_version_follows_the_alias_after_the_refresh(tmp_path: Path) -> None:
    uri, clock = empty_registry(tmp_path), Clock()
    register(uri)
    champion = ChampionModel(uri, REGISTRY, clock)
    first = champion.get()
    assert first.version == 1
    assert len(first.model.predict(samples())) == 3
    register(uri)
    assert champion.get() is first
    clock.now = REGISTRY.refresh_s + 1
    assert champion.get().version == 2
    versions = champion.versions()
    assert [v.version for v in versions] == [2, 1]
    assert versions[0].r2_block == pytest.approx(versions[1].r2_block)
    assert versions[0].evaluation == versions[1].evaluation
    assert versions[0].created.tzinfo is not None

    # Retirar el alias retira el modelo: no se sigue sirviendo el que estaba en memoria.
    MlflowClient(uri).delete_registered_model_alias(REGISTRY.model, REGISTRY.alias)
    clock.now *= 3
    with pytest.raises(ModelUnavailableError, match="make ml-track"):
        champion.get()


@pytest.mark.parametrize("error", [MlflowException("sin conexión"), ConnectionError("caído")])
def test_if_mlflow_goes_down_the_loaded_model_keeps_answering(
    registered: str, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    clock, calls = Clock(), list[int]()
    champion = ChampionModel(registered, REGISTRY, clock)
    first = champion.get()
    monkeypatch.setattr(MlflowClient, "get_registered_model", _failing(error, calls))
    monkeypatch.setattr(MlflowClient, "search_model_versions", _failing(error, calls))
    clock.now = REGISTRY.refresh_s + 1
    assert champion.get() is first
    assert champion.get() is first
    assert len(calls) == 1  # no insiste en cada predicción
    with pytest.raises(ModelUnavailableError, match="MLflow no responde"):
        champion.versions()

    calls.clear()
    fresh = ChampionModel(registered, REGISTRY, clock)
    for _ in range(2):
        with pytest.raises(ModelUnavailableError, match="MLflow no responde"):
            fresh.get()
    assert len(calls) == 1  # sin modelo tampoco: contesta de inmediato por unos segundos


def test_the_wait_counts_from_the_end_of_the_attempt(
    registered: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock, calls = Clock(), list[int]()
    champion = ChampionModel(registered, REGISTRY, clock)
    champion.get()

    def slow(*_: object) -> None:
        calls.append(1)
        clock.now += 20.0
        raise MlflowException("tarde")

    monkeypatch.setattr(MlflowClient, "get_registered_model", slow)
    clock.now = REGISTRY.refresh_s + 1
    champion.get()
    clock.now += REGISTRY.refresh_s - 1
    champion.get()
    assert len(calls) == 1


def test_a_hung_server_does_not_hold_the_other_predictions(
    registered: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = Clock()
    champion = ChampionModel(registered, REGISTRY, clock)
    first = champion.get()
    asking, release = threading.Event(), threading.Event()

    def hang(*_: object) -> None:
        asking.set()
        release.wait(30)
        raise MlflowException("al fin")

    monkeypatch.setattr(MlflowClient, "get_registered_model", hang)
    clock.now = REGISTRY.refresh_s + 1
    with ThreadPoolExecutor(2) as pool:
        stuck = pool.submit(champion.get)
        assert asking.wait(10)
        try:
            assert pool.submit(champion.get).result(timeout=5) is first
        finally:
            release.set()
        assert stuck.result(timeout=10) is first


def test_simultaneous_first_calls_load_the_model_once(
    registered: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    loads: list[int] = []
    load = GradeModel.load

    def counted(folder: Path) -> GradeModel:
        loads.append(1)
        return load(folder)

    monkeypatch.setattr(GradeModel, "load", counted)
    champion = ChampionModel(registered, REGISTRY)
    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(lambda _: champion.get(), range(4)))
    assert len(loads) == 1
    assert all(f is found[0] for f in found)


def test_a_version_that_cannot_be_read_does_not_replace_the_loaded_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pasa si se registra con código más nuevo que el de la API."""
    uri, clock = empty_registry(tmp_path), Clock()
    register(uri)
    champion = ChampionModel(uri, REGISTRY, clock)
    first = champion.get()
    register(uri)
    monkeypatch.setattr(GradeModel, "load", _failing(TypeError("campo nuevo"), []))
    clock.now = REGISTRY.refresh_s + 1
    assert champion.get() is first
    with pytest.raises(ModelUnavailableError, match="versión 2"):
        ChampionModel(uri, REGISTRY, clock).get()
