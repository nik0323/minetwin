"""Punto de entrada de la code location `minetwin` para Dagster.

Jobs: `fase1_ingesta` (raw → bronze → silver → DuckDB + reporte) y `pipeline` (todo, incluido
gold de Python y los modelos dbt). `make pipeline` corre `pipeline` en local; en el stack docker: http://127.0.0.1:3000.
"""

import dagster as dg
from dagster_dbt import DbtCliResource

from orchestration.assets import phase1_assets
from orchestration.dbt_assets import DBT_PROJECT, minetwin_dbt_assets
from orchestration.resources import ProjectPaths

all_assets: list[dg.AssetsDefinition] = [*phase1_assets, minetwin_dbt_assets]

phase1_job = dg.define_asset_job(
    "fase1_ingesta",
    selection=dg.AssetSelection.groups("raw", "bronze", "silver")
    | dg.AssetSelection.assets("data_quality_report"),
    description="Fase 1: verificación de crudos, bronze, silver, DuckDB y reporte de calidad.",
)
pipeline_job = dg.define_asset_job(
    "pipeline",
    selection=dg.AssetSelection.all(),
    description="Todos los assets: Fase 1 + gold (trazas, intervalos y modelos dbt).",
    # Kriging, IK y SGS usan todos los hilos (numba) y hasta ~2.5 GB cada uno: más pasos a la vez
    # no aceleran y dejan sin memoria un equipo de 16 GB.
    executor_def=dg.multiprocess_executor.configured({"max_concurrent": 2}),
)

defs = dg.Definitions(
    assets=all_assets,
    jobs=[phase1_job, pipeline_job],
    resources={"paths": ProjectPaths(), "dbt": DbtCliResource(project_dir=DBT_PROJECT)},
)
