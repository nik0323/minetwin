# Referencia del código

Generada con mkdocstrings desde los docstrings de `src/minetwin/`. Se amplía a medida que cada fase
agrega módulos.

## Configuración

::: minetwin.config

## Semillas reproducibles

::: minetwin.utils.seeds

## Logging estructurado

::: minetwin.utils.logging

## Manifiesto de datos crudos

::: minetwin.io.manifest

## Lectores de CSV crudos

::: minetwin.io.readers

## Capa bronze

::: minetwin.io.bronze

## Intervalos de sondaje

::: minetwin.drillholes.intervals

## Desurvey (curvatura mínima)

::: minetwin.drillholes.desurvey

## Trazas de sondaje (gold)

::: minetwin.drillholes.traces

## Intervalos combinados (gold)

::: minetwin.drillholes.merged

## Modelos dbt (gold)

`make dbt` corre `dbt build` sobre el proyecto `dbt/` y escribe `data/03_gold/gold.duckdb`
(ADR-023). Leyes ponderadas por largo sobre los segmentos con ensayo; la unidad de cada columna
está en `dbt/models/gold/schema.yml`.

| Tabla | Granularidad | Contenido |
|---|---|---|
| `drillhole_summary` | sondaje (todos los collars) | collar, largo, cota de fondo, metros ensayados, Au/Ag/As ponderados, Au máx., % censurado, dominio principal |
| `domain_stats` | dominio | metros, muestras, sondajes, Au/Ag/As/Cu/Zn ponderados, % censurado |
| `campaign_stats` | campaña | sondajes, sondajes con ensayo, metros, muestras, Au ponderado, % censurado |

::: minetwin.io.dbt_runner

## EDA, desagrupamiento y topes (gold)

`make eda` escribe `data/03_gold/eda_stats.parquet`, `data/03_gold/grade_caps.parquet` y
`reports/eda.md` desde `intervals_merged`, con los parámetros de `configs/eda.yaml`. El notebook
`notebooks/01_eda.ipynb` grafica lo mismo (requiere `uv sync --group notebooks`).

::: minetwin.geostats.stats

::: minetwin.geostats.declustering

::: minetwin.geostats.capping

::: minetwin.geostats.eda

::: minetwin.geostats.eda_io

## Escritura de Parquet

::: minetwin.io.parquet

## Esquemas gold

::: minetwin.schemas.gold

## Dominios geológicos

::: minetwin.geology.domains

## Reglas de calidad (silver)

::: minetwin.silver.rules

## Armado de silver

::: minetwin.silver.tables

## E/S de silver

::: minetwin.silver.build

## Carga a DuckDB

::: minetwin.silver.duckdb_load

## Reporte de calidad

::: minetwin.silver.report

## Esquemas silver

::: minetwin.schemas.silver
