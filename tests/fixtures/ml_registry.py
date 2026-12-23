"""Registro de MLflow en SQLite, en una carpeta temporal: mismo cliente que contra el servidor."""

from pathlib import Path

from mlflow import MlflowClient

from minetwin.ml.ml_io import MlInputs
from minetwin.ml.tracking import TrackedRun, track_run
from tests.fixtures.ml_data import ml_intervals
from tests.unit.test_ml_io import config, result, swapped


def empty_registry(folder: Path) -> str:
    """Crea la base y el experimento con sus artefactos en `folder`; devuelve la URI."""
    uri = f"sqlite:///{(folder / 'mlflow.db').as_posix()}"
    client = MlflowClient(uri)
    client.create_experiment(
        config().registry.experiment, artifact_location=(folder / "artifacts").as_uri()
    )
    return uri


def inputs() -> MlInputs:
    data = swapped()
    return MlInputs(data, ml_intervals(data), {}, config(), 500.0, 1)


def register(uri: str) -> TrackedRun:
    """Registra la corrida sintética de `test_ml_io`."""
    return track_run(inputs(), result(), "# Reporte\n", uri)
