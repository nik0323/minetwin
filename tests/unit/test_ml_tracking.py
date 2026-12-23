"""Tests del registro de corridas y modelos en MLflow (tarea 7.2)."""

import dataclasses
import io
import os
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd
import pytest
from mlflow import MlflowClient

from minetwin.ml.ml_io import MlResult, build_ml
from minetwin.ml.tracking import (
    TrackedRun,
    evaluation_key,
    flatten,
    main,
    run_metrics,
    takes_alias,
    track_run,
)
from tests.fixtures.ml_data import ml_composites, ml_intervals
from tests.fixtures.ml_registry import empty_registry, inputs, register
from tests.unit.test_grade_model import samples
from tests.unit.test_ml_io import SEARCH, config, result


@pytest.fixture(scope="module")
def tracked(tmp_path_factory: pytest.TempPathFactory) -> tuple[str, TrackedRun]:
    uri = empty_registry(tmp_path_factory.mktemp("mlflow"))
    return uri, register(uri)


def _with_r2(delta: float) -> MlResult:
    metrics = result().grade_metrics.copy()
    metrics["r2"] += delta
    return dataclasses.replace(result(), grade_metrics=metrics)


def test_mlflow_does_not_report_usage() -> None:
    assert os.environ["MLFLOW_DISABLE_TELEMETRY"] == "true"


def test_a_console_without_emojis_does_not_break_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MLflow anuncia cada corrida con un emoji, que cp1252 (Windows) no puede escribir."""
    uri = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    client = MlflowClient(uri)
    run = client.create_run("0")
    # La dirección solo se anuncia con un servidor HTTP: se imita uno.
    module = "mlflow.tracking._tracking_service.client"
    monkeypatch.setattr(f"{module}.RestStore", object)
    monkeypatch.setattr(f"{module}.get_workspace_url", lambda: "http://mlflow")
    monkeypatch.setattr("sys.stdout", io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))
    client.set_terminated(run.info.run_id)


def test_the_configuration_is_flattened() -> None:
    assert flatten({"a": {"b": 1, "c": {"d": [1, 2]}}, "e": "x"}) == {
        "a.b": 1,
        "a.c.d": "[1, 2]",
        "e": "x",
    }


def test_the_run_keeps_parameters_metrics_and_artifacts(tracked: tuple[str, TrackedRun]) -> None:
    uri, run = tracked
    client = MlflowClient(uri)
    data = client.get_run(run.run_id).data
    assert data.params["model.trees"] == "40"
    assert data.params["cv.block_m"] == "200.0"
    m = result().grade_metrics
    row = m[(m["model"] == "geochem") & (m["scheme"] == "block") & (m["domain"] == "TODOS")]
    assert data.metrics["grade_all/block/geochem/r2"] == pytest.approx(row["r2"].mean())
    assert "grade_common/hole/kriging/r2" in data.metrics
    assert "grade_common/random/kriging/r2" in data.metrics
    files = {f.path for f in client.list_artifacts(run.run_id)}
    assert {"ml.md", "validacion.html", "ml_grade_metrics.csv"} <= files


def test_no_artifact_names_a_drillhole(tracked: tuple[str, TrackedRun]) -> None:
    uri, run = tracked
    client = MlflowClient(uri)
    tables = [f.path for f in client.list_artifacts(run.run_id) if f.path.endswith(".csv")]
    assert tables
    for path in tables:
        text = Path(client.download_artifacts(run.run_id, path)).read_text(encoding="utf-8")
        assert "hole_id" not in text


def test_the_first_model_is_served_and_answers_like_the_trained_one(
    tracked: tuple[str, TrackedRun],
) -> None:
    uri, run = tracked
    assert run.version == 1
    assert run.champion
    mlflow.set_tracking_uri(uri)
    name = config().registry.model
    loaded = mlflow.pyfunc.load_model(f"models:/{name}@champion")
    folder = Path(mlflow.artifacts.download_artifacts(f"models:/{name}@champion"))
    assert not {"pyproject.toml", "uv.lock"} & {f.name for f in folder.rglob("*")}
    out = loaded.predict(samples())
    assert (out["p10_ppb"] < out["p90_ppb"]).all()
    pd.testing.assert_frame_equal(out, loaded.get_raw_model().predict(samples()))


def test_metrics_are_finite_and_cover_the_three_cases() -> None:
    metrics = run_metrics(result())
    assert all(np.isfinite(v) for v in metrics.values())
    for prefix in ("grade_all/", "grade_common/", "grade_domain/BX/", "domain/", "anomaly/"):
        assert any(name.startswith(prefix) for name in metrics)


@pytest.mark.parametrize(
    ("current", "expected"),
    [
        (None, True),
        ({"evaluation": "k", "r2_block": "0.5"}, True),
        ({"evaluation": "k", "r2_block": "0.7"}, False),
        ({"evaluation": "otra", "r2_block": "0.9"}, True),
        ({}, True),
    ],
)
def test_a_version_is_served_only_if_it_is_not_worse(
    current: dict[str, str] | None, expected: bool
) -> None:
    assert takes_alias({"evaluation": "k", "r2_block": "0.5"}, current) is expected


def test_the_key_changes_with_the_data_and_the_validation_but_not_with_the_model() -> None:
    base = inputs()
    key = evaluation_key(base)
    assert evaluation_key(inputs()) == key
    other = base.composites.copy()
    other["as_ppm_cap"] = other["as_ppm_cap"].where(other.index > 0, 1.0)
    assert evaluation_key(dataclasses.replace(base, composites=other)) != key
    cv = config().cv.model_copy(update={"block_m": 400.0})
    changed = config().model_copy(update={"cv": cv})
    assert evaluation_key(dataclasses.replace(base, config=changed)) != key
    trees = config().model.model_copy(update={"trees": 41})
    changed = config().model_copy(update={"model": trees})
    assert evaluation_key(dataclasses.replace(base, config=changed)) == key


def test_a_worse_version_is_kept_without_replacing_the_served_one(tmp_path: Path) -> None:
    uri = empty_registry(tmp_path)
    register(uri)
    worse = track_run(inputs(), _with_r2(-0.1), "r", uri)
    assert (worse.version, worse.champion) == (2, False)
    registered = MlflowClient(uri).get_registered_model(config().registry.model)
    assert int(registered.aliases["champion"]) == 1
    better = track_run(inputs(), _with_r2(0.1), "r", uri)
    assert (better.version, better.champion) == (3, True)


def test_without_validation_the_run_is_kept_and_no_model_is_registered(tmp_path: Path) -> None:
    data = ml_composites(pads=1)
    few = dataclasses.replace(inputs(), composites=data, intervals=ml_intervals(data))
    out = build_ml(data, few.intervals, {}, config(), SEARCH, 500.0, 1)
    run = track_run(few, out, "r", empty_registry(tmp_path))
    assert (run.version, run.champion) == (None, False)


def test_main_says_what_is_missing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pyproject.toml").touch()
    assert main(["--root", str(tmp_path), "--tracking-uri", "http://127.0.0.1:9"]) == 1
    assert "make up" in capsys.readouterr().err


def test_main_calculates_and_registers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    uri = empty_registry(tmp_path)
    monkeypatch.setattr("minetwin.ml.tracking.read_inputs", lambda root: inputs())
    monkeypatch.setattr("minetwin.ml.tracking.write_result", lambda root, given: result())
    (tmp_path / "pyproject.toml").touch()
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "ml.md").write_text("x", encoding="utf-8")
    monkeypatch.setattr("minetwin.ml.tracking.report_path", lambda root: tmp_path / "reports/ml.md")
    assert main(["--root", str(tmp_path), "--tracking-uri", uri]) == 0
    assert "versión 1" in capsys.readouterr().out
