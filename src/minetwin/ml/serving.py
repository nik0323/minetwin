"""Modelo de ley vigente, leído del registro de MLflow para servirlo por la API (tarea 7.2)."""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

import mlflow
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException

from minetwin.config import RegistryConfig
from minetwin.ml.grade_model import EVALUATION_TAG, R2_TAG, GradeModel

_NOT_FOUND: Final = "RESOURCE_DOES_NOT_EXIST"


class ModelUnavailableError(RuntimeError):
    """No hay un modelo que servir; el mensaje dice qué hacer."""


@dataclass(frozen=True)
class ServedModel:
    """Una versión cargada en memoria."""

    version: int
    model: GradeModel


@dataclass(frozen=True)
class VersionInfo:
    """Una versión del registro.

    Attributes:
        version: número de versión.
        served: si es la que sirve la API.
        created: fecha de registro (UTC).
        run_id: corrida de MLflow que la produjo.
        r2_block: R² en bloques que el modelo no vio.
        evaluation: huella de datos y validación; solo se comparan versiones con la misma.
    """

    version: int
    served: bool
    created: datetime
    run_id: str
    r2_block: float
    evaluation: str


class ChampionModel:
    """Entrega la versión con el alias vigente y la cambia sola cuando el alias se mueve."""

    def __init__(
        self, uri: str, registry: RegistryConfig, clock: Callable[[], float] = time.monotonic
    ) -> None:
        """Prepara el acceso, sin conectarse todavía.

        Args:
            uri: servidor de MLflow.
            registry: nombres del modelo y del alias, y cada cuánto revisarlo.
            clock: reloj monótono (s).
        """
        self._uri = uri
        self.registry = registry
        self._clock = clock
        self._lock = threading.Lock()
        self._served: ServedModel | None = None
        self._checked = -float("inf")

    def _aliases(self) -> dict[str, str]:
        try:
            found = MlflowClient(self._uri).get_registered_model(self.registry.model)
        except MlflowException as exc:
            if exc.error_code == _NOT_FOUND:
                return {}
            raise
        return dict(found.aliases)

    def _load(self, version: int) -> ServedModel:
        mlflow.set_tracking_uri(self._uri)
        loaded = mlflow.pyfunc.load_model(f"models:/{self.registry.model}/{version}")
        return ServedModel(version, loaded.get_raw_model())

    def get(self) -> ServedModel:
        """Modelo vigente; revisa el alias cada `refresh_s`.

        Si MLflow no responde, sigue con el que ya está cargado.

        Raises:
            ModelUnavailableError: si ninguna versión tiene el alias, o si MLflow no responde y no
                hay un modelo cargado.
        """
        with self._lock:
            now = self._clock()
            if self._served is not None and now - self._checked < self.registry.refresh_s:
                return self._served
            try:
                alias = self._aliases().get(self.registry.alias)
                if alias is None:
                    self._served = None
                elif self._served is None or self._served.version != int(alias):
                    self._served = self._load(int(alias))
            except (MlflowException, OSError) as exc:
                if self._served is None:
                    raise ModelUnavailableError("MLflow no responde: revisa `make up`") from exc
            self._checked = now
            if self._served is None:
                raise ModelUnavailableError(
                    "todavía no hay un modelo registrado para servir: corre `make ml-track`"
                )
            return self._served

    def versions(self) -> list[VersionInfo]:
        """Versiones registradas, de la más nueva a la más vieja.

        Raises:
            ModelUnavailableError: si MLflow no responde.
        """
        try:
            alias = self._aliases().get(self.registry.alias)
            found = MlflowClient(self._uri).search_model_versions(f"name='{self.registry.model}'")
        except (MlflowException, OSError) as exc:
            raise ModelUnavailableError("MLflow no responde: revisa `make up`") from exc
        rows = [
            VersionInfo(
                version=int(v.version),
                served=alias is not None and int(v.version) == int(alias),
                created=datetime.fromtimestamp(v.creation_timestamp / 1000, tz=UTC),
                run_id=str(v.run_id),
                r2_block=float(v.tags.get(R2_TAG, "nan")),
                evaluation=str(v.tags.get(EVALUATION_TAG, "")),
            )
            for v in found
        ]
        return sorted(rows, key=lambda v: v.version, reverse=True)
