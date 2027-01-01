"""Punto de entrada de la code location `minetwin` para Dagster.

Jobs: `fase1_ingesta` (raw → bronze → silver → DuckDB + reporte) y `pipeline` (todo, incluido
gold de Python y los modelos dbt, salvo las descargas) y `precios` (descarga, tablas de
precios y carga de la base, programado cada mes; ADR-031 y 037). `make pipeline` corre
`pipeline` en local; en el stack docker: http://127.0.0.1:3000.
"""

from pathlib import Path

import dagster as dg
from dagster_dbt import DbtCliResource

from minetwin.config import find_project_root, load_prices_config
from orchestration.assets import phase1_assets
from orchestration.dbt_assets import DBT_PROJECT, minetwin_dbt_assets
from orchestration.resources import HttpClient, ProjectPaths

all_assets: list[dg.AssetsDefinition] = [*phase1_assets, minetwin_dbt_assets]

phase1_job = dg.define_asset_job(
    "fase1_ingesta",
    selection=dg.AssetSelection.groups("raw", "bronze", "silver")
    | dg.AssetSelection.assets("data_quality_report"),
    description="Fase 1: verificación de crudos, bronze, silver, DuckDB y reporte de calidad.",
)
pipeline_job = dg.define_asset_job(
    "pipeline",
    selection=dg.AssetSelection.all()
    - dg.AssetSelection.assets("price_files", "plant_files", "grinding_files"),
    description="Todos los assets que no usan la red: Fase 1 + gold y reportes.",
    # Kriging, IK y SGS usan todos los hilos (numba) y hasta ~2.5 GB cada uno: más pasos a la vez
    # no aceleran y dejan sin memoria un equipo de 16 GB.
    executor_def=dg.multiprocess_executor.configured({"max_concurrent": 2}),
)

prices_job = dg.define_asset_job(
    "precios",
    selection=dg.AssetSelection.assets("price_files").downstream(depth=1)
    | dg.AssetSelection.assets("serving_database"),
    description="Descarga los precios de metales, rehace sus tablas y las carga en la base para la "
    "web; no toca el plan minero.",
    op_retry_policy=dg.RetryPolicy(max_retries=3, delay=300),
)
_schedule = load_prices_config(
    find_project_root(Path(__file__).parent) / "configs" / "prices.yaml"
).schedule
prices_schedule = dg.ScheduleDefinition(
    name="precios_mensual",
    job=prices_job,
    cron_schedule=_schedule.cron,
    execution_timezone=_schedule.timezone,
    default_status=dg.DefaultScheduleStatus.RUNNING,
)

defs = dg.Definitions(
    assets=all_assets,
    jobs=[phase1_job, pipeline_job, prices_job],
    schedules=[prices_schedule],
    resources={
        "paths": ProjectPaths(),
        "dbt": DbtCliResource(project_dir=DBT_PROJECT),
        "http": HttpClient(),
    },
)
