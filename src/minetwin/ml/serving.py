"""Modelo de ley vigente, leído del registro de MLflow para servirlo por la API (tarea 7.2).

MLflow se importa al usarlo: donde el modelo sale de la base (ADR-051) no se carga, y la API arranca
un par de segundos antes.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final, Protocol

from minetwin.config import RegistryConfig
from minetwin.ml.grade_model import EVALUATION_TAG, R2_TAG, GradeModel
from minetwin.utils.logging import get_logger

RETRY_S: Final = 5.0
"""Sin un modelo cargado, cada cuánto se vuelve a buscar (s)."""
_NOT_FOUND: Final = "RESOURCE_DOES_NOT_EXIST"
_DOWN: Final = "MLflow no responde: revisa `make up`"
_LOG = get_logger(__name__)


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
        created: fecha de registro (UTC).
        run_id: corrida de MLflow que la produjo.
        r2_block: R² en bloques que el modelo no vio.
        evaluation: huella de datos y validación; solo se comparan versiones con la misma.
    """

    version: int
    created: datetime
    run_id: str
    r2_block: float
    evaluation: str


class ModelSource(Protocol):
    """De dónde saca la API el modelo de ley.

    Attributes:
        registry: nombres del modelo y del alias, y cada cuánto revisarlo.
    """

    registry: RegistryConfig

    def get(self) -> ServedModel:
        """Modelo vigente; lanza `ModelUnavailableError` si no hay."""
        ...

    def versions(self) -> list[VersionInfo]:
        """Versiones conocidas; lanza `ModelUnavailableError` si no se pueden consultar."""
        ...


class ChampionModel:
    """Entrega la versión con el alias vigente y la cambia sola cuando el alias se mueve.

    Un solo hilo a la vez consulta MLflow. Los demás responden con el modelo cargado, aunque el
    servidor esté colgado.
    """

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
        self._refreshing = threading.Lock()
        self._served: ServedModel | None = None
        self._reason = ""
        self._next_check = -float("inf")

    def _aliases(self) -> dict[str, str]:
        from mlflow import MlflowClient
        from mlflow.exceptions import MlflowException

        try:
            found = MlflowClient(self._uri).get_registered_model(self.registry.model)
        except MlflowException as exc:
            if exc.error_code == _NOT_FOUND:
                return {}
            raise
        return dict(found.aliases)

    def _load(self, version: int) -> ServedModel:
        import mlflow

        mlflow.set_tracking_uri(self._uri)
        loaded = mlflow.pyfunc.load_model(f"models:/{self.registry.model}/{version}")
        return ServedModel(version, loaded.get_raw_model())

    def _refresh(self) -> None:
        """Busca el alias y carga su versión; ante un fallo conserva el modelo que había."""
        from mlflow.exceptions import MlflowException

        try:
            alias = self._aliases().get(self.registry.alias)
        except (MlflowException, OSError) as exc:
            _LOG.warning("mlflow_no_responde", error=type(exc).__name__)
            self._reason = _DOWN
            return
        if alias is None:
            self._served = None
            self._reason = "todavía no hay un modelo registrado para servir: corre `make ml-track`"
        elif self._served is None or self._served.version != int(alias):
            try:
                self._served = self._load(int(alias))
            except Exception as exc:  # cualquier fallo al leer un modelo ajeno a este código
                _LOG.error("modelo_no_cargado", version=int(alias), error=repr(exc))
                self._reason = (
                    f"no se pudo cargar la versión {alias} del modelo: revisa que la API y "
                    "`make ml-track` usen el mismo código"
                )

    def get(self) -> ServedModel:
        """Modelo vigente; revisa el alias cada `refresh_s`.

        Raises:
            ModelUnavailableError: si ninguna versión tiene el alias, o si no se pudo cargar una y
                no había otra en memoria.
        """
        served = self._served
        if served is not None and self._clock() < self._next_check:
            return served
        # Con un modelo en memoria no se espera a quien ya está consultando.
        if not self._refreshing.acquire(blocking=served is None):
            assert served is not None
            return served
        try:
            if self._clock() >= self._next_check:
                self._refresh()
                wait = self.registry.refresh_s
                self._next_check = self._clock() + (wait if self._served else min(RETRY_S, wait))
            if self._served is None:
                raise ModelUnavailableError(self._reason)
            return self._served
        finally:
            self._refreshing.release()

    def versions(self) -> list[VersionInfo]:
        """Versiones registradas, de la más nueva a la más vieja.

        Raises:
            ModelUnavailableError: si MLflow no responde.
        """
        from mlflow import MlflowClient
        from mlflow.exceptions import MlflowException

        try:
            found = MlflowClient(self._uri).search_model_versions(f"name='{self.registry.model}'")
        except (MlflowException, OSError) as exc:
            raise ModelUnavailableError(_DOWN) from exc
        rows = [
            VersionInfo(
                version=int(v.version),
                created=datetime.fromtimestamp(v.creation_timestamp / 1000, tz=UTC),
                run_id=str(v.run_id),
                r2_block=float(v.tags.get(R2_TAG, "nan")),
                evaluation=str(v.tags.get(EVALUATION_TAG, "")),
            )
            for v in found
        ]
        return sorted(rows, key=lambda v: v.version, reverse=True)
