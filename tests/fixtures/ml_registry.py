"""Registro de MLflow en SQLite, en una carpeta temporal: mismo cliente que contra el servidor."""

from pathlib import Path

import pandas as pd
from mlflow import MlflowClient

from minetwin.ml.ml_io import MlInputs
from minetwin.ml.tracking import TrackedRun, track_run
from tests.fixtures.ml_data import ml_intervals
from tests.unit.test_ml_io import config, result, swapped

SEED = 1


def empty_registry(folder: Path) -> str:
    """Crea la base y el experimento con sus artefactos en `folder`; devuelve la URI."""
    uri = f"sqlite:///{(folder / 'mlflow.db').as_posix()}"
    client = MlflowClient(uri)
    client.create_experiment(
        config().registry.experiment, artifact_location=(folder / "artifacts").as_uri()
    )
    return uri


def inputs() -> MlInputs:
    """Compósitos sintéticos más 30 que no se deben usar: sin clasificar y con Au absurdo."""
    data = swapped()
    extra = data.head(30).assign(hole_id="SONDAJE-NR", domain="NR", au_ppb_cap=1e9)
    both = pd.concat([data, extra], ignore_index=True)
    return MlInputs(both, ml_intervals(data), {}, config(), 500.0, SEED)


def register(uri: str) -> TrackedRun:
    """Registra la corrida sintética de `test_ml_io`."""
    return track_run(inputs(), result(), uri)
