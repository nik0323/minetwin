"""Punto de entrada de la code location `minetwin` para Dagster.

Fase 1 (tarea 1.6): raw → bronze → silver → DuckDB + reporte de calidad. `make pipeline` los
materializa en local; en el stack docker se ven en http://127.0.0.1:3000.
"""

import dagster as dg

from orchestration.assets import phase1_assets
from orchestration.resources import ProjectPaths

phase1_job = dg.define_asset_job(
    "fase1_ingesta",
    selection=dg.AssetSelection.all(),
    description="Fase 1: verificación de crudos, bronze, silver, DuckDB y reporte de calidad.",
)

defs = dg.Definitions(
    assets=phase1_assets,
    jobs=[phase1_job],
    resources={"paths": ProjectPaths()},
)
