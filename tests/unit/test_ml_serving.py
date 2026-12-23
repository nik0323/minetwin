"""Tests del modelo vigente que sirve la API (tarea 7.2)."""

from pathlib import Path

import pytest
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException

from minetwin.ml.serving import ChampionModel, ModelUnavailableError
from tests.fixtures.ml_registry import empty_registry, register
from tests.unit.test_grade_model import samples
from tests.unit.test_ml_io import config

REGISTRY = config().registry


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_without_a_registered_model_it_says_how_to_get_one(tmp_path: Path) -> None:
    champion = ChampionModel(empty_registry(tmp_path), REGISTRY)
    assert champion.versions() == []
    with pytest.raises(ModelUnavailableError, match="make ml-track"):
        champion.get()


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
    assert [(v.version, v.served) for v in versions] == [(2, True), (1, False)]
    assert versions[0].r2_block == pytest.approx(versions[1].r2_block)
    assert versions[0].evaluation == versions[1].evaluation
    assert versions[0].created.tzinfo is not None

    # Retirar el alias retira el modelo: no se sigue sirviendo el que estaba en memoria.
    MlflowClient(uri).delete_registered_model_alias(REGISTRY.model, REGISTRY.alias)
    clock.now *= 3
    with pytest.raises(ModelUnavailableError, match="make ml-track"):
        champion.get()


def test_if_mlflow_goes_down_the_loaded_model_keeps_answering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    uri, clock = empty_registry(tmp_path), Clock()
    register(uri)
    champion = ChampionModel(uri, REGISTRY, clock)
    first = champion.get()
    calls = []

    def down(*_: object) -> None:
        calls.append(1)
        raise MlflowException("sin conexión")

    monkeypatch.setattr(MlflowClient, "get_registered_model", down)
    clock.now = REGISTRY.refresh_s + 1
    assert champion.get() is first
    assert champion.get() is first
    assert len(calls) == 1  # no insiste en cada predicción
    with pytest.raises(ModelUnavailableError, match="MLflow no responde"):
        ChampionModel(uri, REGISTRY).get()
    with pytest.raises(ModelUnavailableError, match="MLflow no responde"):
        champion.versions()
