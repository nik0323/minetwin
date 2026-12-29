"""Modelo de ley guardado en la base, para servirlo donde no hay MLflow (tarea 8.3, ADR-051).

El modelo se copia desde el registro de MLflow a `app.published_model` como un zip con los archivos
de `GradeModel.save` (textos y un JSON, sin pickle). Va en el esquema `app`, que la carga de datos
no reemplaza.

Uso: `python -m minetwin.serving.published_model --tracking-uri URI` (parte de `make publish-data`).
"""

import argparse
import io
import sys
import tempfile
import threading
import time
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final

from sqlalchemy import Engine, delete, insert, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.schema import CreateSchema

from minetwin.config import RegistryConfig, find_project_root, load_ml_config
from minetwin.ml.grade_model import GradeModel
from minetwin.ml.serving import (
    RETRY_S,
    ChampionModel,
    ModelUnavailableError,
    ServedModel,
    VersionInfo,
)
from minetwin.serving.database import (
    DataUnavailableError,
    connect_engine,
    database_url,
    reading,
)
from minetwin.serving.schema import APP, app, published_model

_MISSING: Final = "la base no tiene un modelo publicado: corre `make publish-data`"


def pack(model: GradeModel) -> bytes:
    """Archivos del modelo en un zip."""
    sink = io.BytesIO()
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        model.save(folder)
        with zipfile.ZipFile(sink, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(folder.iterdir()):
                archive.write(path, path.name)
    return sink.getvalue()


def unpack(content: bytes) -> GradeModel:
    """Modelo desde los bytes de `pack`."""
    with tempfile.TemporaryDirectory() as name:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            archive.extractall(name)
        return GradeModel.load(Path(name))


def publish(engine: Engine, served: ServedModel, info: VersionInfo) -> None:
    """Reemplaza el modelo publicado.

    Args:
        engine: motor de la base; su usuario debe poder crear esquemas.
        served: versión vigente en MLflow.
        info: datos de esa versión.
    """
    content = pack(served.model)
    with engine.begin() as connection:
        connection.execute(CreateSchema(APP, if_not_exists=True))
        app.create_all(connection)
        connection.execute(delete(published_model))
        connection.execute(
            insert(published_model).values(
                version=info.version,
                created=info.created,
                run_id=info.run_id,
                r2_block=info.r2_block,
                evaluation=info.evaluation,
                content=content,
            )
        )


class PublishedModel:
    """Entrega el modelo guardado en la base, con el mismo trato que `ChampionModel`."""

    def __init__(
        self,
        engine: Engine,
        registry: RegistryConfig,
        timeout_s: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Prepara el acceso, sin conectarse todavía.

        Args:
            engine: motor de la base.
            registry: nombre del modelo y cada cuánto revisar si cambió.
            timeout_s: tiempo máximo de cada consulta (s).
            clock: reloj monótono (s).
        """
        self.registry = registry
        self._engine = engine
        self._timeout_s = timeout_s
        self._clock = clock
        self._lock = threading.Lock()
        self._served: ServedModel | None = None
        self._info: VersionInfo | None = None
        self._next_check = -float("inf")

    def _refresh(self) -> None:
        """Lee la versión publicada y baja el modelo solo si es otra."""
        c = published_model.c
        with reading(self._engine, self._timeout_s) as connection:
            row = connection.execute(
                select(c.version, c.created, c.run_id, c.r2_block, c.evaluation)
            ).first()
            if row is None:
                self._served = self._info = None
                return
            info = VersionInfo(*row)
            if info != self._info or self._served is None:
                content = connection.execute(select(c.content)).scalar_one()
                self._served = ServedModel(info.version, unpack(bytes(content)))
                self._info = info

    def get(self) -> ServedModel:
        """Modelo publicado; revisa si cambió cada `refresh_s`.

        Raises:
            ModelUnavailableError: si no hay uno, o si la base no responde y no había otro en
                memoria.
        """
        with self._lock:
            if self._clock() >= self._next_check:
                wait = self.registry.refresh_s
                try:
                    self._refresh()
                except DataUnavailableError as exc:
                    if self._served is None:
                        raise ModelUnavailableError(str(exc)) from exc
                self._next_check = self._clock() + (wait if self._served else min(RETRY_S, wait))
            if self._served is None:
                raise ModelUnavailableError(_MISSING)
            return self._served

    def versions(self) -> list[VersionInfo]:
        """La versión publicada, o ninguna.

        Raises:
            ModelUnavailableError: si la base no responde y no hay un modelo en memoria.
        """
        try:
            self.get()
        except ModelUnavailableError as exc:
            if exc.__cause__ is not None:
                raise
        return [] if self._info is None else [self._info]


def main(argv: Sequence[str] | None = None) -> int:
    """Copia el modelo vigente de MLflow a la base.

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        0 si se publicó; 1 si no hay modelo o la base no responde.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.serving.published_model",
        description="Copia el modelo de ley vigente de MLflow a la base.",
    )
    parser.add_argument("--tracking-uri", required=True, help="servidor de MLflow")
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    url = database_url()
    if url is None:
        print("error: define MINETWIN_DATABASE_URL o POSTGRES_HOST", file=sys.stderr)
        return 1
    champion = ChampionModel(
        args.tracking_uri, load_ml_config(root / "configs" / "ml.yaml").registry
    )
    try:
        served = champion.get()
        info = next(v for v in champion.versions() if v.version == served.version)
    except ModelUnavailableError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    engine = connect_engine(url)
    try:
        publish(engine, served, info)
    except DBAPIError as exc:
        # Sin el detalle del cliente, que repite el usuario y el servidor.
        print(f"error: la base no guardó el modelo: {type(exc.orig).__name__}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(f"modelo publicado: versión {info.version}, R² {info.r2_block:.2f}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
