"""Registro de corridas y del modelo de ley en MLflow (tarea 7.2, ADR-010 y ADR-034).

`make ml-track` corre los tres casos de la 7.1 y registra en una sola corrida los parámetros
(`configs/ml.yaml` aplanado), las métricas, el reporte y el modelo final. Nada de lo que se sube
nombra sondajes: las tablas son agregadas y el reporte va sin sus listas.
"""

import argparse
import hashlib
import os
import sys
import tempfile
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import lightgbm as lgb
import mlflow
import numpy as np
import pandas as pd
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException
from mlflow.models import ModelSignature
from mlflow.types.schema import ColSpec, Schema

from minetwin.config import find_project_root
from minetwin.ml.grade import ALL_DOMAINS, EVERYWHERE
from minetwin.ml.grade_model import EVALUATION_TAG, R2_TAG, train_grade_model
from minetwin.ml.ml_io import (
    MlInputs,
    MlResult,
    build_ml_report,
    read_inputs,
    usable_composites,
    write_result,
)
from minetwin.ml.spatial_cv import OFFICIAL_SCHEME
from minetwin.utils.seeds import derive_seed
from minetwin.viz.ml import scheme_figure

OFFICIAL_METRIC: Final = f"grade_all/{OFFICIAL_SCHEME}/geochem/r2"
"""R² del modelo que se sirve, en bloques que no vio y sobre todos los compósitos."""
_NEUTRAL_TAGS: Final = {
    "mlflow.user": "minetwin",
    "mlflow.source.name": "minetwin.ml.tracking",
}
"""MLflow anota por defecto el usuario del equipo y la ruta local del programa."""
_PLACES: Final = {ALL_DOMAINS: "grade_common", EVERYWHERE: "grade_all"}


@dataclass(frozen=True)
class TrackedRun:
    """Lo que quedó registrado.

    Attributes:
        run_id: corrida de MLflow.
        version: versión del modelo; `None` si no hubo validación con que respaldarlo.
        champion: si la API pasa a servir esa versión.
    """

    run_id: str
    version: int | None
    champion: bool


def flatten(values: Mapping[str, object], prefix: str = "") -> dict[str, object]:
    """Aplana una configuración: `{"a": {"b": 1}}` → `{"a.b": 1}`; las listas quedan como texto."""
    out: dict[str, object] = {}
    for key, value in values.items():
        if isinstance(value, Mapping):
            out |= flatten(value, f"{prefix}{key}.")
        else:
            out[f"{prefix}{key}"] = str(value) if isinstance(value, list | tuple) else value
    return out


def run_metrics(result: MlResult) -> dict[str, float]:
    """Métricas de los tres casos, con nombres `caso/esquema/modelo/métrica`.

    Args:
        result: tablas de los tres casos.

    Returns:
        Media de los repartos de cada métrica; sin las que no se pueden calcular.
    """
    out: dict[str, float] = {}
    grade = result.grade_metrics
    names = [c for c in grade.columns if c not in ("repeat", "scheme", "model", "domain")]
    for row in (
        grade.groupby(["domain", "scheme", "model"])[names].mean().reset_index().to_dict("records")
    ):
        place, scheme, model = (str(row[k]) for k in ("domain", "scheme", "model"))
        if place in _PLACES:
            prefix = f"{_PLACES[place]}/{scheme}/{model}"
        elif scheme == OFFICIAL_SCHEME and model == "geochem":
            prefix = f"grade_domain/{place}"
        else:
            continue
        out |= {f"{prefix}/{name}": float(row[name]) for name in names}
    for row in result.grade_intervals.to_dict("records"):
        out[f"range_coverage/{row['domain']}"] = float(row["coverage"])
    far = result.grade_buffer
    far = far[(far["model"] == "geochem") & (far["domain"] == EVERYWHERE) & (far["buffer_m"] > 0)]
    checked = [*names, "coverage"]
    for row in far.groupby("buffer_m")[checked].mean().reset_index().to_dict("records"):
        prefix = f"buffer_{float(row['buffer_m']):g}m"
        out |= {f"{prefix}/{name}": float(row[name]) for name in checked}
    for row in result.domain_metrics.to_dict("records"):
        out |= {f"domain/{row['scheme']}/{k}": float(v) for k, v in row.items() if k != "scheme"}
    for row in result.anomaly_detection.to_dict("records"):
        out[f"anomaly/{row['error']}/{row['method']}/recall"] = float(row["recall"])
    return {name: value for name, value in out.items() if np.isfinite(value)}


def evaluation_key(inputs: MlInputs) -> str:
    """Huella de los datos y de la forma de validar.

    Dos corridas con la misma huella midieron lo mismo y sus métricas se pueden comparar.
    """
    digest = hashlib.sha256(inputs.config.cv.model_dump_json().encode())
    digest.update(inputs.config.grade.target.encode())
    digest.update(str(inputs.seed).encode())
    for frame in (inputs.composites, inputs.intervals):
        digest.update(",".join(map(str, frame.columns)).encode())
        digest.update(pd.util.hash_pandas_object(frame, index=False).to_numpy().tobytes())
    return digest.hexdigest()[:16]


def takes_alias(new: Mapping[str, str], current: Mapping[str, str] | None) -> bool:
    """Si una versión nueva pasa a ser la que sirve la API.

    Args:
        new: etiquetas de la versión nueva (`evaluation` y `r2_block`).
        current: etiquetas de la que se sirve; `None` si no hay.

    Returns:
        Verdadero si no hay otra, si la otra se midió con otros datos u otra validación (sus
        métricas no se comparan) o si el R² nuevo no es menor.
    """
    if current is None or current.get(EVALUATION_TAG) != new[EVALUATION_TAG]:
        return True
    return float(new[R2_TAG]) >= float(current[R2_TAG])


def _signature(elements: Sequence[str]) -> ModelSignature:
    texts = [ColSpec("string", name) for name in ("domain", "rock_type")]
    return ModelSignature(inputs=Schema([*texts, *(ColSpec("double", e) for e in elements)]))


def _log_model(inputs: MlInputs, result: MlResult) -> str:
    """Entrena el modelo final, lo sube a la corrida activa y devuelve su URI."""
    model = train_grade_model(
        usable_composites(inputs.composites, inputs.config.grade.target),
        inputs.intervals,
        result.grade_intervals,
        inputs.config,
        derive_seed(inputs.seed, "ml"),
    )
    with tempfile.TemporaryDirectory() as folder:
        data = Path(folder) / "grade_model"
        model.save(data)
        info = mlflow.pyfunc.log_model(
            name="grade_model",
            loader_module="minetwin.ml.grade_model",
            data_path=str(data),
            signature=_signature(model.elements),
            pip_requirements=[
                f"lightgbm=={lgb.__version__}",
                f"numpy=={np.__version__}",
                f"pandas=={pd.__version__}",
            ],
        )
    return str(info.model_uri)


def track_run(inputs: MlInputs, result: MlResult, uri: str) -> TrackedRun:
    """Registra una corrida y, si hubo validación, el modelo final.

    Args:
        inputs: entradas con que se calculó `result`.
        result: tablas de los tres casos.
        uri: servidor de MLflow.

    Returns:
        Corrida, versión del modelo y si quedó como la que sirve la API.
    """
    registry = inputs.config.registry
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment(registry.experiment)
    metrics = run_metrics(result)
    key = evaluation_key(inputs)
    model_uri = None
    with mlflow.start_run(tags=_NEUTRAL_TAGS) as run:
        run_id = str(run.info.run_id)
        mlflow.set_tag(EVALUATION_TAG, key)
        mlflow.log_params(
            flatten(inputs.config.model_dump(mode="json", exclude={"registry"}))
            | {"seed": inputs.seed, "cutoff_ppb": inputs.cutoff}
        )
        mlflow.log_metrics(metrics)
        report = build_ml_report(result, inputs.config, inputs.cutoff, with_holes=False)
        mlflow.log_text(report, "ml.md")
        for name in (
            "grade_metrics",
            "grade_intervals",
            "grade_buffer",
            "grade_bias",
            "domain_metrics",
            "anomaly_detection",
        ):
            mlflow.log_text(getattr(result, name).to_csv(index=False), f"ml_{name}.csv")
        if OFFICIAL_METRIC in metrics:
            figure = scheme_figure(result.grade_metrics).to_html(include_plotlyjs="cdn")
            mlflow.log_text(figure, "validacion.html")
            model_uri = _log_model(inputs, result)
    if model_uri is None:
        return TrackedRun(run_id, None, champion=False)

    client = MlflowClient()
    tags = {EVALUATION_TAG: key, R2_TAG: f"{metrics[OFFICIAL_METRIC]:.6f}"}
    version = int(mlflow.register_model(model_uri, registry.model, tags=tags).version)
    served = client.get_registered_model(registry.model).aliases.get(registry.alias)
    current = client.get_model_version(registry.model, str(served)).tags if served else None
    champion = takes_alias(tags, current)
    if champion:
        client.set_registered_model_alias(registry.model, registry.alias, str(version))
    return TrackedRun(run_id, version, champion)


def check_server(uri: str) -> None:
    """Comprueba que el servidor responde, sin los reintentos largos de MLflow.

    Raises:
        ConnectionError: si `uri` es HTTP y no responde en 5 s.
    """
    if not uri.startswith("http"):
        return
    try:
        with urllib.request.urlopen(f"{uri.rstrip('/')}/health", timeout=5):
            pass
    except OSError as exc:
        raise ConnectionError(f"MLflow no responde en {uri}: corre antes `make up`") from exc


def track_ml(root: Path, uri: str) -> tuple[MlResult, TrackedRun]:
    """Corre los tres casos, escribe tablas y reporte, y registra la corrida.

    Args:
        root: raíz del repositorio.
        uri: servidor de MLflow.

    Returns:
        Tablas de los tres casos y lo que quedó registrado.

    Raises:
        ConnectionError: si el servidor no responde (antes de calcular).
        FileNotFoundError: si falta alguna tabla de entrada.
    """
    check_server(uri)
    inputs = read_inputs(root)
    result = write_result(root, inputs)
    return result, track_run(inputs, result, uri)


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make ml-track`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se registró, 1 si falta una entrada o MLflow no responde.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.ml.tracking",
        description="Casos de machine learning → ml_* + reports/ml.md + corrida en MLflow.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    parser.add_argument(
        "--tracking-uri",
        default=os.environ.get("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"),
        help="servidor de MLflow",
    )
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        _, run = track_ml(root, args.tracking_uri)
    except (FileNotFoundError, ConnectionError, MlflowException) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if run.version is None:
        print(f"mlflow: corrida {run.run_id}; sin validación no se registra un modelo")
        return 0
    state = "la sirve la API" if run.champion else "no supera a la que sirve la API"
    print(f"mlflow: corrida {run.run_id}; modelo versión {run.version} ({state})")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
