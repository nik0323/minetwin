"""E/S de la capa silver: `data/01_bronze/*.parquet` → `data/02_silver/*.parquet`.

La lógica vive en `minetwin.silver.tables` (funciones puras); este módulo solo lee, escribe y
expone la línea de comandos: `python -m minetwin.silver.build` (o `make silver`).
"""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from minetwin.config import SilverConfig, find_project_root, load_project_config, load_silver_config
from minetwin.geology.domains import load_domain_mapping
from minetwin.io.bronze import bronze_metadata, read_bronze
from minetwin.silver.tables import TABLES, SilverTables, build_silver

SILVER_TABLES: tuple[str, ...] = (
    "collar",
    "survey",
    "assay",
    "lithology",
    "quarantine",
    "interval_gaps",
    "load_audit",
    "domain_mapping",
)


def read_bronze_tables(bronze_dir: Path) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """Lee las tablas bronze que usa silver y el SHA-256 de su CSV de origen.

    Args:
        bronze_dir: directorio `data/01_bronze/`.

    Returns:
        Tablas por nombre y SHA-256 por nombre.

    Raises:
        FileNotFoundError: si falta alguna tabla bronze.
    """
    frames: dict[str, pd.DataFrame] = {}
    hashes: dict[str, str] = {}
    for table in TABLES:
        path = bronze_dir / f"{table}.parquet"
        if not path.is_file():
            msg = f"no existe la tabla bronze {table}: {path} (corre `make bronze`)"
            raise FileNotFoundError(msg)
        arrow = read_bronze(path)
        frames[table] = arrow.to_pandas()
        hashes[table] = bronze_metadata(arrow)["source_sha256"]
    return frames, hashes


def write_silver(tables: SilverTables, silver_dir: Path) -> None:
    """Escribe cada tabla silver como Parquet (atómico: archivo temporal + reemplazo).

    Args:
        tables: tablas silver validadas.
        silver_dir: directorio de salida (`data/02_silver/`); se crea si falta.
    """
    silver_dir.mkdir(parents=True, exist_ok=True)
    for name, df in tables.as_dict().items():
        path = silver_dir / f"{name}.parquet"
        tmp = path.with_name(path.name + ".tmp")
        pq.write_table(pa.Table.from_pandas(df, preserve_index=False), tmp)
        os.replace(tmp, path)


def read_silver(silver_dir: Path, table: str) -> pd.DataFrame:
    """Lee una tabla silver.

    Args:
        silver_dir: directorio `data/02_silver/`.
        table: nombre de la tabla (uno de `SILVER_TABLES`).

    Returns:
        La tabla, con los mismos tipos con que se escribió.
    """
    return pd.read_parquet(silver_dir / f"{table}.parquet")


def build_silver_from_bronze(
    bronze_dir: Path, silver_dir: Path, config: SilverConfig, domain_mapping: pd.DataFrame
) -> SilverTables:
    """Lee bronze, construye y valida silver, y lo escribe.

    Args:
        bronze_dir: directorio `data/01_bronze/`.
        silver_dir: directorio `data/02_silver/`.
        config: parámetros de silver.
        domain_mapping: mapeo litología → dominio (`load_domain_mapping`).

    Returns:
        Las tablas escritas.
    """
    frames, hashes = read_bronze_tables(bronze_dir)
    tables = build_silver(frames, hashes, config, domain_mapping)
    write_silver(tables, silver_dir)
    return tables


def _summary(tables: SilverTables) -> str:
    lines = []
    quarantine = tables.quarantine
    for row in tables.load_audit.itertuples(index=False):
        rules = quarantine.loc[quarantine["table_name"] == row.table_name, "rule"]
        counts = rules.value_counts().sort_index()
        detail = ", ".join(f"{rule}: {n}" for rule, n in zip(counts.index, counts, strict=True))
        lines.append(
            f"{row.table_name:<10} {row.rows_in:>6} filas → {row.rows_ok:>6} silver, "
            f"{row.rows_quarantined:>4} en cuarentena{f' ({detail})' if detail else ''}"
        )
    lines.append(f"gaps entre intervalos (Q7): {len(tables.interval_gaps)}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos.

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si silver se escribió, 1 si falta bronze.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.silver.build", description="Construye data/02_silver."
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    project = load_project_config(root / "configs" / "project.yaml")
    config = load_silver_config(root / "configs" / "silver.yaml")
    try:
        tables = build_silver_from_bronze(
            project.paths.resolve("bronze", root),
            project.paths.resolve("silver", root),
            config,
            load_domain_mapping(config.domain_mapping_path(root)),
        )
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(_summary(tables))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
