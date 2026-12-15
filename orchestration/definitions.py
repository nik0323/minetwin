"""Punto de entrada de la code location `minetwin` para Dagster.

Jobs: `fase1_ingesta` (raw → bronze → silver → DuckDB + reporte) y `pipeline` (todo, incluido
gold). `make pipeline` corre `pipeline` en local; en el stack docker: http://127.0.0.1:3000.
"""

import dagster as dg

from orchestration.assets import phase1_assets
from orchestration.resources import ProjectPaths

phase1_job = dg.define_asset_job(
    "fase1_ingesta",
    selection=dg.AssetSelection.groups("raw", "bronze", "silver", "reports"),
    description="Fase 1: verificación de crudos, bronze, silver, DuckDB y reporte de calidad.",
)
pipeline_job = dg.define_asset_job(
    "pipeline",
    selection=dg.AssetSelection.all(),
    description="Todos los assets: Fase 1 + gold (trazas desurveyadas).",
)

defs = dg.Definitions(
    assets=phase1_assets,
    jobs=[phase1_job, pipeline_job],
    resources={"paths": ProjectPaths()},
)
