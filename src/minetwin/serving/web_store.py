"""Resultados armados desde las tablas de la web, en memoria mientras no cambien (9.2 y 9.3)."""

import io
import threading
from collections.abc import Callable, Mapping, Sequence

import pandas as pd
from sqlalchemy import Connection

from minetwin.serving.queries import NotFoundError, web_content, web_versions

type TableKey = tuple[str, str]
"""Conjunto y tabla, como en `minetwin.serving.web_tables`."""


class WebStore[T]:
    """Guarda un resultado y lo rehace solo si cambia la versión de alguna de sus tablas."""

    def __init__(
        self,
        what: str,
        tables: Sequence[TableKey],
        build: Callable[[Mapping[TableKey, pd.DataFrame]], T],
    ) -> None:
        """Prepara el almacén, vacío.

        Args:
            what: qué se arma, para el mensaje de lo que falta.
            tables: tablas que usa.
            build: arma el resultado desde esas tablas.
        """
        self._what = what
        self._tables = tuple(tables)
        self._build = build
        self._lock = threading.Lock()
        self._known: tuple[Mapping[TableKey, str], T] | None = None

    def get(self, connection: Connection) -> T:
        """Resultado con las tablas vigentes.

        Args:
            connection: conexión de lectura.

        Returns:
            El resultado.

        Raises:
            NotFoundError: si falta alguna tabla; dice de qué conjuntos.
        """
        found = web_versions(connection)
        missing = sorted({key[0] for key in self._tables if key not in found})
        if missing:
            raise NotFoundError(f"faltan datos para {self._what}: {', '.join(missing)}")
        versions = {key: found[key] for key in self._tables}
        with self._lock:
            if self._known is None or self._known[0] != versions:
                tables = {
                    key: pd.read_parquet(io.BytesIO(web_content(connection, *key).content))
                    for key in self._tables
                }
                self._known = versions, self._build(tables)
            return self._known[1]
