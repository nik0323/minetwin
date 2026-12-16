"""Ejecuta el proyecto dbt (`dbt/`) con las rutas de silver y gold (tarea 2.3, ADR-023).

dbt corre en un subproceso con el directorio del proyecto dbt como cwd (como en `dagster-dbt`):
así no queda ninguna conexión DuckDB abierta en el proceso que llama. `dbt/profiles.yml` lee las
rutas de dos variables de entorno, que arma `dbt_env`:

- `MINETWIN_SILVER_DIR`: carpeta de `silver.duckdb` (se adjunta en solo lectura).
- `MINETWIN_GOLD_DIR`: carpeta de `gold.duckdb` (base que escribe dbt) y de los Parquet gold
  de Python.

Uso: `python -m minetwin.io.dbt_runner [--root RAIZ] <comando dbt…>` (`make dbt` = `build`).
"""

import argparse
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from minetwin.config import find_project_root, load_project_config

DBT_PROJECT_DIR_NAME: Final = "dbt"
GOLD_DUCKDB_NAME: Final = "gold.duckdb"
# CLI de dbt con el mismo intérprete (y entorno virtual) que el proceso actual.
DBT_COMMAND: Final = (sys.executable, "-c", "from dbt.cli.main import cli; cli()")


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


# Archivos del proyecto dbt que cambian el manifiesto (el resto, p. ej. `target/`, no).
_PROJECT_FILE_SUFFIXES: Final = (".sql", ".yml", ".yaml", ".csv", ".md")
_PROJECT_SUBDIRS: Final = ("models", "tests", "macros", "seeds", "snapshots", "analyses")


def manifest_is_stale(project_dir: Path, manifest_path: Path) -> bool:
    """Indica si hay que regenerar `manifest.json` (`dbt parse`).

    Args:
        project_dir: carpeta del proyecto dbt.
        manifest_path: ruta de `manifest.json`.

    Returns:
        `True` si el manifiesto no existe o si `dbt_project.yml` o algún archivo de modelos,
        tests, macros, seeds, snapshots o analyses es más nuevo que él.
    """
    if not manifest_path.is_file():
        return True
    built = manifest_path.stat().st_mtime
    sources = [project_dir / "dbt_project.yml"]
    for sub in _PROJECT_SUBDIRS:
        sources += [p for p in (project_dir / sub).rglob("*") if p.suffix in _PROJECT_FILE_SUFFIXES]
    return any(p.is_file() and p.stat().st_mtime > built for p in sources)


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
        gold_dir: carpeta de la capa gold; no se crea aquí (`dbt parse` no la necesita y corre
            donde `data/` puede no admitir escritura); `build` la necesita existente.
        target_path: carpeta de artefactos de dbt; `None` = `<project_dir>/target`.

    Returns:
        `True` si dbt terminó sin errores (modelos y tests).
    """
    # dbt corre con cwd = project_dir: las rutas relativas se resuelven antes, contra el cwd actual.
    project_dir = project_dir.resolve()
    cli_args = [*args, "--project-dir", str(project_dir), "--profiles-dir", str(project_dir)]
    if target_path is not None:
        cli_args += ["--target-path", str(target_path.resolve())]
    env = {**os.environ, **dbt_env(silver_dir, gold_dir)}
    result = subprocess.run([*DBT_COMMAND, *cli_args], cwd=project_dir, env=env, check=False)
    return result.returncode == 0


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
    gold_dir = paths.resolve("gold", root)
    gold_dir.mkdir(parents=True, exist_ok=True)
    ok = run_dbt(
        dbt_args,
        project_dir=root / DBT_PROJECT_DIR_NAME,
        silver_dir=paths.resolve("silver", root),
        gold_dir=gold_dir,
    )
    return 0 if ok else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
