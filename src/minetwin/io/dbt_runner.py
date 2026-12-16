"""Ejecuta el proyecto dbt (`dbt/`) con las rutas de silver y gold (tarea 2.3, ADR-023).

dbt corre con el directorio del proyecto dbt como cwd. `dbt/profiles.yml` lee las rutas de dos
variables de entorno, que arma `dbt_env`:

- `MINETWIN_SILVER_DIR`: carpeta de `silver.duckdb` (se adjunta en solo lectura).
- `MINETWIN_GOLD_DIR`: carpeta de `gold.duckdb` (base que escribe dbt) y de los Parquet gold
  de Python.

Uso: `python -m minetwin.io.dbt_runner [--root RAIZ] <comando dbt…>` (`make dbt` = `build`).
"""

import argparse
import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from dbt.cli.main import dbtRunner

from minetwin.config import find_project_root, load_project_config

DBT_PROJECT_DIR_NAME: Final = "dbt"
GOLD_DUCKDB_NAME: Final = "gold.duckdb"


def dbt_env(silver_dir: Path, gold_dir: Path) -> dict[str, str]:
    """Variables de entorno que lee `dbt/profiles.yml`.

    Args:
        silver_dir: carpeta de la capa silver (contiene `silver.duckdb`).
        gold_dir: carpeta de la capa gold (Parquet de Python y `gold.duckdb`).

    Returns:
        Rutas absolutas con separador `/` (válidas en Windows y en Linux para DuckDB).
    """
    return {
        "MINETWIN_SILVER_DIR": silver_dir.resolve().as_posix(),
        "MINETWIN_GOLD_DIR": gold_dir.resolve().as_posix(),
    }


@contextmanager
def _patched_environ(values: dict[str, str]) -> Iterator[None]:
    """Fija variables de entorno y restaura las anteriores al salir."""
    previous = {key: os.environ.get(key) for key in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for key, old in previous.items():
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old


def run_dbt(
    args: Sequence[str],
    *,
    project_dir: Path,
    silver_dir: Path,
    gold_dir: Path,
    target_path: Path | None = None,
) -> bool:
    """Corre un comando dbt sobre el proyecto, con las rutas de silver y gold.

    Args:
        args: comando y opciones de dbt (p. ej. `["build"]`).
        project_dir: carpeta del proyecto dbt (también la de `profiles.yml`).
        silver_dir: carpeta de la capa silver.
        gold_dir: carpeta de la capa gold; se crea si no existe.
        target_path: carpeta de artefactos de dbt; `None` = `<project_dir>/target`.

    Returns:
        `True` si dbt terminó sin errores (modelos y tests).
    """
    gold_dir.mkdir(parents=True, exist_ok=True)
    cli_args = [*args, "--project-dir", str(project_dir), "--profiles-dir", str(project_dir)]
    if target_path is not None:
        cli_args += ["--target-path", str(target_path)]
    with _patched_environ(dbt_env(silver_dir, gold_dir)):
        result = dbtRunner().invoke(cli_args)
    return bool(result.success)


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos.

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`. Lo que no es
            `--root` se pasa tal cual a dbt.

    Returns:
        Código de salida: 0 si dbt terminó bien, 1 si falló.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.io.dbt_runner", description="Corre dbt sobre silver → gold."
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args, dbt_args = parser.parse_known_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    paths = load_project_config(root / "configs" / "project.yaml").paths
    ok = run_dbt(
        dbt_args,
        project_dir=root / DBT_PROJECT_DIR_NAME,
        silver_dir=paths.resolve("silver", root),
        gold_dir=paths.resolve("gold", root),
    )
    return 0 if ok else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
