"""Carga de gold a PostgreSQL + PostGIS en una sola transacción (tarea 8.1, ADR-036).

Las tablas se arman en un esquema aparte que al final reemplaza a `serving`. Si algo falla, no
cambia nada; mientras carga, la API sigue respondiendo con los datos anteriores.

Uso: `python -m minetwin.serving.load [--root RAIZ]` (`make load-postgis`).
"""

import argparse
import math
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import pandas as pd
import pyarrow as pa
import pyarrow.csv as pacsv
from sqlalchemy import Connection, Engine, Table, insert, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.schema import CreateIndex, CreateSchema, CreateTable, SetColumnComment

from minetwin.config import find_project_root
from minetwin.economics.plan import solve_case
from minetwin.economics.plan_io import SENSITIVITY_SCENARIO
from minetwin.serving.cases import CaseModel
from minetwin.serving.database import connect_engine, database_url
from minetwin.serving.frames import case_config, load_identity, serving_frames, sources
from minetwin.serving.schema import (
    APP,
    SERVING,
    app,
    load_info,
    serving,
    web_dataset,
    web_table,
)
from minetwin.serving.web_tables import Dataset, build_datasets

STAGING: Final = "serving_staging"
_LOCK: Final = 8_100_036
"""Candado de la carga: dos a la vez se pisarían."""
_CHUNK: Final = 1 << 20
_WITHOUT_FRAME: Final = (load_info, web_dataset, web_table)
"""Tablas de `serving` que no salen de `serving_frames`."""


class StalePlanError(RuntimeError):
    """El plan guardado no corresponde a la configuración vigente."""


def _csv(frame: pd.DataFrame, table: Table) -> pa.BufferReader:
    """Filas en CSV para `COPY`, con las columnas de la tabla en su orden."""
    names = [c.name for c in table.columns]
    missing = sorted(set(names) - set(frame.columns))
    if missing:
        raise ValueError(f"a la tabla {table.name} le faltan las columnas {missing}")
    # Sin índice y con NaN como nulo: Postgres distingue NaN de NULL y lo ordena al final.
    data = pa.Table.from_pandas(frame[names], preserve_index=False)
    sink = pa.BufferOutputStream()
    pacsv.write_csv(data, sink, pacsv.WriteOptions(include_header=False))
    return pa.BufferReader(sink.getvalue())


def _copy(connection: Connection, table: Table, frame: pd.DataFrame) -> None:
    """Copia las filas a la tabla de paso."""
    names = ", ".join(f'"{c.name}"' for c in table.columns)
    source = _csv(frame, table)
    driver = connection.connection.driver_connection
    assert driver is not None
    statement = f'COPY {STAGING}."{table.name}" ({names}) FROM STDIN (FORMAT csv)'
    with driver.cursor() as cursor, cursor.copy(statement) as copy:
        while chunk := source.read(_CHUNK):
            copy.write(chunk)


def _insert_datasets(connection: Connection, datasets: Sequence[Dataset]) -> None:
    """Guarda las tablas de la web."""
    for position, dataset in enumerate(datasets):
        connection.execute(
            insert(web_dataset).values(
                name=dataset.name, position=position, missing=dataset.missing
            )
        )
        for table in dataset.tables:
            connection.execute(
                insert(web_table).values(
                    dataset=dataset.name,
                    name=table.name,
                    version=table.version,
                    rows=table.rows,
                    bytes=len(table.content),
                    content=table.content,
                )
            )


def load_frames(
    engine: Engine,
    frames: dict[str, pd.DataFrame],
    load_id: str,
    config: dict[str, Any],
    datasets: Sequence[Dataset],
) -> dict[str, int]:
    """Reemplaza el esquema `serving` por las tablas dadas.

    Args:
        engine: motor de la base; su usuario debe poder crear esquemas y extensiones.
        frames: tabla → filas (`minetwin.serving.frames.serving_frames`).
        load_id: huella de los datos.
        config: configuración económica con que se calcularon.
        datasets: tablas de la web (`minetwin.serving.web_tables.build_datasets`).

    Returns:
        Filas cargadas por tabla, sin contar las de la web.

    Raises:
        ValueError: si falta una tabla o una columna; la carga anterior queda intacta.
    """
    tables = [t for t in serving.sorted_tables if t not in _WITHOUT_FRAME]
    missing = sorted({t.name for t in tables} - set(frames))
    if missing:
        raise ValueError(f"faltan las tablas {missing}")
    counts = {}
    with engine.begin() as plain:
        plain.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _LOCK})
        plain.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        plain.execute(CreateSchema(APP, if_not_exists=True))
        app.create_all(plain)
        plain.execute(text(f"DROP SCHEMA IF EXISTS {STAGING} CASCADE"))
        plain.execute(CreateSchema(STAGING))
        connection = plain.execution_options(schema_translate_map={SERVING: STAGING})
        for table in serving.sorted_tables:
            connection.execute(CreateTable(table))
            for column in table.columns:
                if column.comment:
                    connection.execute(SetColumnComment(column))
        for table in tables:
            _copy(connection, table, frames[table.name])
            counts[table.name] = len(frames[table.name])
            for index in sorted(table.indexes, key=lambda i: str(i.name)):
                connection.execute(CreateIndex(index))
            connection.execute(text(f'ANALYZE {STAGING}."{table.name}"'))
        _insert_datasets(connection, datasets)
        connection.execute(insert(load_info).values(load_id=load_id, config=config))
        # Primero la tabla que bloquean los lectores (`database.reading`): espera a que terminen, y
        # como todos la toman antes que las demás no hay bloqueo cruzado.
        if plain.execute(text("SELECT to_regclass(:t)"), {"t": load_info.fullname}).scalar():
            plain.execute(text(f"LOCK TABLE {load_info.fullname} IN ACCESS EXCLUSIVE MODE"))
        plain.execute(text(f"DROP SCHEMA IF EXISTS {SERVING} CASCADE"))
        plain.execute(text(f"ALTER SCHEMA {STAGING} RENAME TO {SERVING}"))
    return counts


def check_plan(frames: dict[str, pd.DataFrame], config: dict[str, Any]) -> None:
    """Comprueba que el plan se calculó con esta configuración: el caso vigente repite su VAN.

    Args:
        frames: salida de `serving_frames`.
        config: salida de `case_config`.

    Raises:
        StalePlanError: si no lo repite; los casos mezclarían dos configuraciones.
    """
    model = CaseModel.build("", frames["plan_case_block"], frames["plan_case_bench"], config)
    plan = solve_case(model.inputs, model.base, model.economics, model.geomet, model.config)
    known = frames["plan"].set_index("scenario")["npv_usd"].get(SENSITIVITY_SCENARIO)
    if plan is None and known is None:
        return
    if plan is None or known is None or not math.isclose(plan.npv_usd, known, rel_tol=1e-6):
        raise StalePlanError("el plan no se calculó con los `configs/` actuales: corre `make plan`")


@dataclass(frozen=True)
class Loaded:
    """Resultado de una carga.

    Attributes:
        load_id: huella de los datos.
        counts: filas por tabla, sin contar las de la web.
        missing: conjunto de la web sin calcular → qué comando falta.
    """

    load_id: str
    counts: dict[str, int]
    missing: dict[str, str]


def load_project(engine: Engine, root: Path) -> Loaded:
    """Carga las tablas del proyecto.

    Args:
        engine: motor de la base.
        root: raíz del repositorio.

    Returns:
        Huella, filas por tabla y lo que la web no podrá mostrar.

    Raises:
        FileNotFoundError: si falta alguna tabla gold.
        StalePlanError: si `configs/` cambió después de calcular el plan.
    """
    frames, config = serving_frames(root), case_config(root)
    check_plan(frames, config)
    load_id = load_identity(sources(root), config)
    datasets = build_datasets(root)
    counts = load_frames(engine, frames, load_id, config, datasets)
    return Loaded(load_id, counts, {d.name: d.missing for d in datasets if d.missing})


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos.

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        0 si se cargó; 1 si falta una entrada o la base no responde.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.serving.load", description="Carga gold en PostgreSQL + PostGIS."
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    url = database_url()
    if url is None:
        print("error: define MINETWIN_DATABASE_URL o POSTGRES_HOST", file=sys.stderr)
        return 1
    engine = connect_engine(url)
    try:
        loaded = load_project(engine, root)
    except (FileNotFoundError, StalePlanError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except DBAPIError as exc:
        # Sin el detalle del cliente, que repite el usuario y el servidor.
        if getattr(exc.orig, "sqlstate", None) is None:
            print(f"error: no hay conexión con la base en {url.host}: `make up`", file=sys.stderr)
        else:
            print(f"error: la base rechazó la carga: {type(exc.orig).__name__}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    counts = loaded.counts
    print(f"serving {loaded.load_id}: {len(counts)} tablas, {sum(counts.values())} filas")
    for name, reason in loaded.missing.items():
        print(f"aviso: la web no tendrá el conjunto {name}: {reason}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
