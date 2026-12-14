"""Capa bronze: cada CSV crudo → un Parquet "tal cual llegó" + metadata de carga (PLAN §3.1).

Decisiones (ADR-019):

- Todas las columnas del archivo se guardan como texto (`string`), ya normalizadas por
  `minetwin.io.readers` (sin espacios de relleno; vacío o `-99` → nulo). El tipado es de silver.
- Se agregan las columnas `_load_id`, `_source_file` y `_source_row` (línea física en el CSV).
- `load_id = <tabla>-<primeros 12 hex del SHA-256 del CSV>`: determinista, de modo que el mismo
  archivo produce siempre el mismo bronze, byte a byte.
- Antes de leer, `data/00_raw/` se verifica contra `data/raw_manifest.json` (tarea 1.1).

Uso: `python -m minetwin.io.bronze` (o `make bronze`).
"""

import argparse
import os
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from minetwin.config import IngestConfig, find_project_root, load_ingest_config, load_project_config
from minetwin.io.manifest import RawDataIntegrityError, assert_raw_unchanged, read_manifest
from minetwin.io.readers import RawTable, read_raw_csv

META_COLUMNS: tuple[str, ...] = ("_load_id", "_source_file", "_source_row")
_META_PREFIX = "minetwin."
_SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class BronzeResult:
    """Resultado de cargar una tabla a bronze.

    Attributes:
        table_name: nombre de la tabla bronze.
        path: ruta del Parquet escrito.
        rows: filas escritas.
        load_id: identificador de la carga.
    """

    table_name: str
    path: Path
    rows: int
    load_id: str


def make_load_id(table_name: str, source_sha256: str) -> str:
    """Identificador determinista de una carga.

    Args:
        table_name: nombre de la tabla bronze.
        source_sha256: SHA-256 del CSV de origen (64 hex en minúscula).

    Returns:
        `<tabla>-<12 primeros caracteres del hash>`.

    Raises:
        ValueError: si el hash no es un SHA-256 hexadecimal.
    """
    if not _SHA256.fullmatch(source_sha256):
        msg = f"hash SHA-256 inválido: {source_sha256!r}"
        raise ValueError(msg)
    return f"{table_name}-{source_sha256[:12]}"


def to_arrow(raw: RawTable, *, table_name: str, source_file: str, source_sha256: str) -> pa.Table:
    """Convierte una tabla cruda en tabla Arrow bronze (función pura).

    Args:
        raw: tabla leída por `minetwin.io.readers`.
        table_name: nombre de la tabla bronze.
        source_file: ruta del CSV relativa a `data/00_raw/`.
        source_sha256: SHA-256 del CSV (del manifiesto).

    Returns:
        Columnas del archivo como `string`, más `_load_id`, `_source_file` (`string`) y
        `_source_row` (`int64`); con metadata de esquema `minetwin.*`.

    Raises:
        ValueError: si una columna del archivo choca con una columna de metadata.
    """
    clash = sorted(set(raw.columns) & set(META_COLUMNS))
    if clash:
        msg = f"columnas del archivo reservadas para metadata de carga: {', '.join(clash)}"
        raise ValueError(msg)
    load_id = make_load_id(table_name, source_sha256)
    n = raw.n_rows
    arrays: dict[str, pa.Array[pa.Scalar[pa.DataType]]] = {
        name: pa.array(raw.column(name), type=pa.string()) for name in raw.columns
    }
    arrays["_load_id"] = pa.array([load_id] * n, type=pa.string())
    arrays["_source_file"] = pa.array([source_file] * n, type=pa.string())
    arrays["_source_row"] = pa.array(raw.line_numbers, type=pa.int64())
    metadata = {
        "table": table_name,
        "load_id": load_id,
        "source_file": source_file,
        "source_sha256": source_sha256,
        "delimiter": raw.delimiter,
        "encoding": raw.encoding,
        "rows": str(n),
    }
    return pa.table(arrays).replace_schema_metadata(
        {f"{_META_PREFIX}{k}": v for k, v in metadata.items()}
    )


def bronze_metadata(table: pa.Table) -> dict[str, str]:
    """Metadata de carga de una tabla bronze (claves sin el prefijo `minetwin.`).

    Args:
        table: tabla bronze.

    Returns:
        Diccionario `table`, `load_id`, `source_file`, `source_sha256`, `delimiter`,
        `encoding`, `rows`.

    Raises:
        ValueError: si la tabla no tiene metadata `minetwin.*`.
    """
    raw = table.schema.metadata or {}
    prefix = _META_PREFIX.encode()
    meta = {k[len(prefix) :].decode(): v.decode() for k, v in raw.items() if k.startswith(prefix)}
    if not meta:
        msg = "la tabla no tiene metadata de carga minetwin.*"
        raise ValueError(msg)
    return meta


def write_bronze(table: pa.Table, path: Path) -> None:
    """Escribe una tabla bronze en Parquet de forma atómica (archivo temporal + reemplazo).

    Args:
        table: tabla bronze.
        path: ruta de destino; se crean los directorios faltantes.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    pq.write_table(table, tmp)
    os.replace(tmp, path)


def read_bronze(path: Path) -> pa.Table:
    """Lee una tabla bronze.

    Args:
        path: ruta al Parquet.

    Returns:
        Tabla con su metadata de esquema.
    """
    return pq.read_table(path)


def ingest_bronze(
    raw_dir: Path, manifest_path: Path, bronze_dir: Path, config: IngestConfig
) -> tuple[BronzeResult, ...]:
    """Carga cada CSV configurado a `bronze_dir/<tabla>.parquet`.

    Args:
        raw_dir: directorio de datos crudos (`data/00_raw/`).
        manifest_path: ruta a `data/raw_manifest.json`.
        bronze_dir: directorio de salida (`data/01_bronze/`).
        config: tablas a cargar y centinelas de "sin dato".

    Returns:
        Un resultado por tabla, ordenados por nombre de tabla.

    Raises:
        RawDataIntegrityError: si `raw_dir` no coincide con el manifiesto (no se escribe nada).
        ValueError: si un archivo configurado no está en el manifiesto (no se escribe nada).
    """
    assert_raw_unchanged(raw_dir, manifest_path)
    hashes = {entry.path: entry.sha256 for entry in read_manifest(manifest_path).files}
    missing = sorted(f for f in config.tables.values() if f not in hashes)
    if missing:
        msg = f"archivos configurados en ingest.yaml que no están en el manifiesto: {missing}"
        raise ValueError(msg)
    sentinels = frozenset(config.missing_sentinels)
    results: list[BronzeResult] = []
    for table_name, source_file in sorted(config.tables.items()):
        raw = read_raw_csv(raw_dir / source_file, missing_sentinels=sentinels)
        table = to_arrow(
            raw, table_name=table_name, source_file=source_file, source_sha256=hashes[source_file]
        )
        path = bronze_dir / f"{table_name}.parquet"
        write_bronze(table, path)
        results.append(
            BronzeResult(
                table_name=table_name,
                path=path,
                rows=table.num_rows,
                load_id=bronze_metadata(table)["load_id"],
            )
        )
    return tuple(results)


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos: carga todas las tablas de `configs/ingest.yaml`.

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si todo se cargó, 1 si hubo un error.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.io.bronze", description="Carga data/00_raw → data/01_bronze."
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    project = load_project_config(root / "configs" / "project.yaml")
    ingest = load_ingest_config(root / "configs" / "ingest.yaml")
    try:
        results = ingest_bronze(
            project.paths.resolve("raw", root),
            project.paths.resolve("raw_manifest", root),
            project.paths.resolve("bronze", root),
            ingest,
        )
    except (RawDataIntegrityError, FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for r in results:
        print(f"{r.table_name:<20} {r.rows:>7} filas  {r.load_id}  → {r.path}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
