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

from minetwin.ml.grade_model import train_grade_model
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
from minetwin.utils.seeds import derive_seed
from tests.fixtures.ml_data import ml_composites, ml_intervals
from tests.fixtures.ml_registry import SEED, empty_registry, inputs, register
from tests.unit.test_grade_model import samples
from tests.unit.test_ml_io import SEARCH, config, result, swapped


@pytest.fixture(scope="module")
def tracked(tmp_path_factory: pytest.TempPathFactory) -> tuple[str, TrackedRun]:
    uri = empty_registry(tmp_path_factory.mktemp("mlflow"))
    return uri, register(uri)


def _with_r2(delta: float, elsewhere: float = 0.0) -> MlResult:
    """Cambia el R² con bloques sobre todos los compósitos, y aparte el resto de los R²."""
    metrics = result().grade_metrics.copy()
    official = (metrics["scheme"] == "block") & (metrics["domain"] == "TODOS")
    metrics["r2"] += np.where(official, delta, elsewhere)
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
    b = result().grade_buffer
    far = b[(b["model"] == "geochem") & (b["buffer_m"] == 400) & (b["domain"] == "TODOS")]
    assert data.metrics["buffer_400m/r2"] == pytest.approx(far["r2"].mean())
    assert data.metrics["buffer_400m/coverage"] == pytest.approx(far["coverage"].dropna().iloc[0])
    assert "grade_common/random/kriging/r2" in data.metrics
    files = {f.path for f in client.list_artifacts(run.run_id)}
    assert {"ml.md", "validacion.html", "ml_grade_metrics.csv", "ml_grade_buffer.csv"} <= files


def test_nothing_uploaded_names_a_drillhole_or_a_person(tracked: tuple[str, TrackedRun]) -> None:
    uri, run = tracked
    mlflow.set_tracking_uri(uri)
    holes = {h.encode() for h in inputs().composites["hole_id"]}
    folders = [
        mlflow.artifacts.download_artifacts(f"runs:/{run.run_id}/"),
        mlflow.artifacts.download_artifacts(f"models:/{config().registry.model}/1"),
    ]
    files = [f for folder in folders for f in Path(folder).rglob("*") if f.is_file()]
    assert len(files) > 8
    for file in files:
        content = file.read_bytes()
        assert not [h for h in holes if h in content], file.name
    assert not {"pyproject.toml", "uv.lock"} & {f.name for f in files}
    tags = MlflowClient(uri).get_run(run.run_id).data.tags
    assert tags["mlflow.user"] == "minetwin"
    assert tags["mlflow.source.name"] == "minetwin.ml.tracking"


def test_the_first_model_is_served_and_is_the_one_of_the_case(
    tracked: tuple[str, TrackedRun],
) -> None:
    uri, run = tracked
    assert run.version == 1
    assert run.champion
    mlflow.set_tracking_uri(uri)
    loaded = mlflow.pyfunc.load_model(f"models:/{config().registry.model}@champion")
    out = loaded.predict(samples())
    # Mismas semillas que `build_ml` y sin los compósitos que no se usan.
    data = swapped()
    direct = train_grade_model(
        data, ml_intervals(data), result().grade_intervals, config(), derive_seed(SEED, "ml")
    )
    pd.testing.assert_frame_equal(out, direct.predict(samples()))
    assert list(loaded.get_raw_model().domains) == ["BX", "MB", "SK"]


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
    for changes in (
        {"seed": 2},
        {"intervals": base.intervals.iloc[1:]},
        {
            "config": config().model_copy(
                update={"grade": config().grade.model_copy(update={"target": "au_ppb"})}
            )
        },
    ):
        assert evaluation_key(dataclasses.replace(base, **changes)) != key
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
    worse = track_run(inputs(), _with_r2(-0.1, elsewhere=0.5), uri)
    assert (worse.version, worse.champion) == (2, False)
    registered = MlflowClient(uri).get_registered_model(config().registry.model)
    assert int(registered.aliases["champion"]) == 1
    better = track_run(inputs(), _with_r2(0.1, elsewhere=-0.5), uri)
    assert (better.version, better.champion) == (3, True)


def test_without_validation_the_run_is_kept_and_no_model_is_registered(tmp_path: Path) -> None:
    data = ml_composites(pads=1)
    few = dataclasses.replace(inputs(), composites=data, intervals=ml_intervals(data))
    out = build_ml(data, few.intervals, {}, config(), SEARCH, 500.0, 1)
    run = track_run(few, out, empty_registry(tmp_path))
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
    assert main(["--root", str(tmp_path), "--tracking-uri", uri]) == 0
    assert "versión 1" in capsys.readouterr().out
