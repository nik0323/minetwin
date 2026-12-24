"""Carga de las tablas silver (Parquet) a una base DuckDB (DoD de la Fase 1; ADR-003).

La base se arma en un archivo temporal y reemplaza a la anterior solo si todo salió bien: nunca
queda una base a medio cargar. Los Parquet siguen siendo la fuente; DuckDB es una vista SQL
cómoda (`data/02_silver/silver.duckdb`).
"""

import argparse
import os
import re
import sys
from collections.abc import Sequence
from pathlib import Path

import duckdb

from minetwin.config import find_project_root, load_project_config
from minetwin.silver.build import SILVER_TABLES

DUCKDB_NAME = "silver.duckdb"
_IDENTIFIER = re.compile(r"[a-z][a-z0-9_]*")


def load_silver_duckdb(silver_dir: Path, db_path: Path, tables: Sequence[str]) -> dict[str, int]:
    """Crea una base DuckDB con una tabla por cada Parquet de silver.

    Args:
        silver_dir: directorio con `<tabla>.parquet`.
        db_path: ruta de la base a crear o reemplazar.
        tables: nombres de las tablas (snake_case).

    Returns:
        Filas cargadas por tabla.

    Raises:
        ValueError: si un nombre de tabla no es snake_case.
        FileNotFoundError: si falta algún Parquet (la base anterior queda intacta).
    """
    bad = [t for t in tables if not _IDENTIFIER.fullmatch(t)]
    if bad:
        msg = f"nombre de tabla inválido: {bad}"
        raise ValueError(msg)
    missing = [t for t in tables if not (silver_dir / f"{t}.parquet").is_file()]
    if missing:
        msg = f"faltan Parquet de silver en {silver_dir}: {missing} (corre `make silver`)"
        raise FileNotFoundError(msg)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = db_path.with_name(db_path.name + ".tmp")
    tmp.unlink(missing_ok=True)
    counts: dict[str, int] = {}
    try:
        with duckdb.connect(str(tmp)) as con:
            for table in tables:
                source = (silver_dir / f"{table}.parquet").as_posix()
                con.execute(f'CREATE TABLE "{table}" AS SELECT * FROM read_parquet(?)', [source])
                row = con.execute(f'SELECT count(*) FROM "{table}"').fetchone()
                counts[table] = int(row[0]) if row else 0
        os.replace(tmp, db_path)
    finally:
        tmp.unlink(missing_ok=True)
    return counts


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos.

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una entrada.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.silver.duckdb_load", description="Carga data/02_silver en DuckDB."
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    silver = load_project_config(root / "configs" / "project.yaml").paths.resolve("silver", root)
    try:
        counts = load_silver_duckdb(silver, silver / DUCKDB_NAME, SILVER_TABLES)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"{DUCKDB_NAME}: {len(counts)} tablas, {sum(counts.values())} filas")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
