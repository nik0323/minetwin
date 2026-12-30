"""Conexión a la capa de servicio (tarea 8.1)."""

import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Final

from sqlalchemy import URL, Connection, Engine, create_engine, make_url, select, text
from sqlalchemy.exc import DBAPIError, OperationalError, ProgrammingError
from sqlalchemy.exc import TimeoutError as PoolTimeout

from minetwin.serving.schema import load_info

_NO_TABLE: Final = ("42P01", "3F000")  # tabla o esquema que no existe
_CANCELED: Final = "57014"


class DataUnavailableError(RuntimeError):
    """La base no responde, tarda demasiado o no tiene datos cargados."""


def database_url(env: Mapping[str, str] = os.environ) -> URL | None:
    """Dirección de la base desde las variables de entorno.

    Args:
        env: `MINETWIN_DATABASE_URL` (completa, p. ej. la de un servicio gestionado) o las
            `POSTGRES_*` del stack.

    Returns:
        URL para SQLAlchemy con el cliente psycopg 3, o `None` si no hay ninguna.
    """
    if given := env.get("MINETWIN_DATABASE_URL"):
        return make_url(given).set(drivername="postgresql+psycopg")
    if not env.get("POSTGRES_HOST"):
        return None
    return URL.create(
        "postgresql+psycopg",
        username=env.get("POSTGRES_USER"),
        password=env.get("POSTGRES_PASSWORD"),
        host=env["POSTGRES_HOST"],
        port=int(env.get("POSTGRES_PORT") or 5432),
        database=env.get("POSTGRES_DB", "minetwin"),
    )


def connect_engine(url: URL) -> Engine:
    """Motor que no se conecta hasta la primera consulta y descarta conexiones muertas."""
    # `prepare_threshold=None`: los servicios gestionados suelen poner un pgbouncer delante, que no
    # conserva las consultas preparadas entre transacciones.
    return create_engine(
        url,
        pool_pre_ping=True,
        # Las máquinas se suspenden tras un par de minutos sin visitas (ADR-051): al despertar, toda
        # conexión guardada pasó el minuto y se abre otra, sin esperar por una que ya no existe.
        pool_recycle=60,
        pool_size=5,
        max_overflow=5,
        pool_timeout=5,
        connect_args={
            "connect_timeout": 5,
            "prepare_threshold": None,
            # Al despertar de una suspensión (ADR-051), la base puede haber cerrado la conexión sin
            # que aquí se sepa: se abandona a los 5 s y no a los minutos. Solo actúa en Linux.
            "tcp_user_timeout": 5000,
        },
    )


@contextmanager
def translated_errors() -> Iterator[None]:
    """Convierte los fallos de la base en `DataUnavailableError`, sin exponer el SQL ni el host."""
    try:
        yield
    except PoolTimeout as exc:
        raise DataUnavailableError("hay demasiadas consultas a la vez") from exc
    except DBAPIError as exc:
        code = getattr(exc.orig, "sqlstate", None)
        if isinstance(exc, ProgrammingError) and code in _NO_TABLE:
            raise DataUnavailableError("no hay datos cargados: corre `make load-postgis`") from exc
        if code == _CANCELED:
            raise DataUnavailableError("la consulta tardó demasiado: pide menos datos") from exc
        if isinstance(exc, OperationalError) or exc.connection_invalidated:
            raise DataUnavailableError("la base de datos no responde") from exc
        raise


@contextmanager
def reading(engine: Engine, timeout_s: int) -> Iterator[Connection]:
    """Transacción de solo lectura con tiempo máximo por consulta.

    Args:
        engine: motor de la base.
        timeout_s: tiempo máximo de cada consulta (s).

    Yields:
        Conexión lista para consultar; todas ven la misma carga.

    Raises:
        DataUnavailableError: si la base no responde o no tiene datos.
    """
    with translated_errors(), engine.connect() as connection:
        options = {"isolation_level": "REPEATABLE READ", "postgresql_readonly": True}
        connection = connection.execution_options(**options)
        connection.execute(text(f"SET LOCAL statement_timeout = {int(timeout_s) * 1000}"))
        # Mientras se lee, la carga no puede reemplazar las tablas. Va antes de la primera consulta,
        # que fija lo que ve la transacción: si no, tras una carga vería vacías las tablas nuevas.
        connection.execute(text(f"LOCK TABLE {load_info.fullname} IN ACCESS SHARE MODE"))
        yield connection


def current_load(connection: Connection) -> str:
    """Identificador de los datos cargados.

    Raises:
        DataUnavailableError: si no hay ninguna carga.
    """
    found = connection.execute(select(load_info.c.load_id)).scalar()
    if found is None:
        raise DataUnavailableError("no hay datos cargados: corre `make load-postgis`")
    return str(found)
