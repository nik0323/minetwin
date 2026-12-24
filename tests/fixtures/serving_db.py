"""Base temporal en el PostGIS del stack (pruebas `docker`)."""

import os
import subprocess
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import URL, create_engine, text


def _compose(*args: str) -> str:
    done = subprocess.run(
        ["docker", "compose", *args], capture_output=True, text=True, check=True, timeout=60
    )
    return done.stdout.strip()


@contextmanager
def temporary_database() -> Iterator[URL]:
    """Crea una base con nombre único y la borra al salir; no toca la del usuario."""
    host, port = _compose("port", "db", "5432").rsplit(":", 1)
    admin = URL.create(
        "postgresql+psycopg",
        username=_compose("exec", "-T", "db", "printenv", "POSTGRES_USER"),
        password=_compose("exec", "-T", "db", "printenv", "POSTGRES_PASSWORD"),
        host=host,
        port=int(port),
        database="postgres",
    )
    name = f"minetwin_test_{os.getpid()}_{uuid.uuid4().hex[:8]}"
    engine = create_engine(admin, isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {name}"))
    try:
        yield admin.set(database=name)
    finally:
        with engine.connect() as connection:
            connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
        engine.dispose()
