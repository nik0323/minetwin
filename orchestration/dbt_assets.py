"""Assets Dagster de los modelos dbt gold (tarea 2.3, ADR-023).

Solo orquesta: `dagster-dbt` lee el manifiesto del proyecto `dbt/` y corre `dbt build` (modelos y
tests). Las fuentes dbt declaran en `meta.dagster.asset_key` los assets de Python que las producen
(`silver_duckdb`, `intervals_merged`, `drillhole_traces`), así el grafo queda conectado.

- El manifiesto se regenera al cargar las definiciones si falta o si cambió el proyecto dbt.
- `DBT_TARGET_PATH` (variable de dbt) cambia la carpeta de artefactos; en el contenedor apunta a
  un volumen con escritura porque `dbt/` se monta en solo lectura.
- Las rutas de silver y gold llegan a dbt por variables de entorno (`dbt_env`), que se fijan solo
  mientras corre el asset.
"""

import os
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any
from unittest import mock

import dagster as dg
from dagster_dbt import DagsterDbtTranslator, DbtCliResource, DbtProject, dbt_assets

from minetwin.config import find_project_root, load_project_config
from minetwin.io.dbt_runner import DBT_PROJECT_DIR_NAME, dbt_env, manifest_is_stale, run_dbt
from orchestration.resources import ProjectPaths

_ROOT = find_project_root(Path(__file__).parent)
_DBT_DIR = _ROOT / DBT_PROJECT_DIR_NAME

DBT_PROJECT = DbtProject(
    project_dir=_DBT_DIR,
    profiles_dir=_DBT_DIR,
    target_path=Path(os.environ.get("DBT_TARGET_PATH", "target")),
)

if manifest_is_stale(_DBT_DIR, DBT_PROJECT.manifest_path):
    _paths = load_project_config(_ROOT / "configs" / "project.yaml").paths
    if not run_dbt(
        ["parse", "--quiet"],
        project_dir=_DBT_DIR,
        silver_dir=_paths.resolve("silver", _ROOT),
        gold_dir=_paths.resolve("gold", _ROOT),
        target_path=DBT_PROJECT.manifest_path.parent,
    ):
        raise RuntimeError(f"dbt parse falló en {_DBT_DIR}")


class GoldTranslator(DagsterDbtTranslator):
    """Pone los modelos dbt en el grupo `gold` de Dagster."""

    def get_group_name(self, dbt_resource_props: Mapping[str, Any]) -> str | None:
        """Grupo Dagster de un nodo dbt."""
        return "gold"


@dbt_assets(
    manifest=DBT_PROJECT.manifest_path,
    project=DBT_PROJECT,
    dagster_dbt_translator=GoldTranslator(),
)
def minetwin_dbt_assets(
    context: dg.AssetExecutionContext, dbt: DbtCliResource, paths: ProjectPaths
) -> Iterator[Any]:
    """`dbt build`: staging, drillhole_summary, domain_stats y campaign_stats, con sus tests."""
    with mock.patch.dict(os.environ, dbt_env(paths.layer("silver"), paths.layer("gold"))):
        paths.layer("gold").mkdir(parents=True, exist_ok=True)
        yield from dbt.cli(["build"], context=context).stream()
