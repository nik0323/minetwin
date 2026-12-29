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

## Modelo de ley: registro y API

`make ml-track` corre los casos de ML y registra la corrida y el modelo en MLflow. La API queda en
`http://127.0.0.1:8080/docs` con `make up`; `make api` la levanta sin Docker, en el puerto 8081:

- `GET /health`: el servicio responde.
- `GET /ml/models`: versiones registradas y lo que conoce la vigente.
- `POST /ml/predict/au`: ley de Au con tope (g/t) y su rango, desde Ag, As, Cu y Zn (ppm), dominio y
  roca. Todos los datos son obligatorios.

::: minetwin.ml.grade_model

::: minetwin.ml.tracking

::: minetwin.ml.serving

::: minetwin.io.api_client

## Datos y economía por la API

`make load-postgis` copia gold a PostgreSQL + PostGIS; la API lee de ahí. El contrato completo está en
`http://127.0.0.1:8080/docs`. Coordenadas en la grilla local (m) y leyes de Au en g/t.

- `GET /drillholes?bbox&campaign&domain`, `/drillholes/{id}`, `/drillholes/{id}/trace`: sondajes, con sus
  ensayos y su traza.
- `GET /composites?domain&min_au` y `/variograms/{domain}/{variable}`.
- `GET /block-model/summary`, `/block-model/bench/{z}?field&cutoff`,
  `/block-model/section?axis&value&field&cutoff`: el banco o la sección más cercanos.
- `GET /resources?cutoff&class&domain`: tonelaje, ley y onzas.
- `GET /economics/npv-distribution?scenario`: plan y distribución del VAN.
- `POST /economics/run`: plan con otros supuestos (precio, costos, tasa, capacidades). Responde 202 y el
  resultado queda en `GET /economics/runs/{id}`. Los rangos están en `configs/api.yaml`.

- `GET /datasets` y `/datasets/{dataset}/{table}`: las tablas de cada página de la web, en Parquet (ADR-037).
  Cambian con la web; para otro uso, las rutas de arriba.

::: minetwin.serving.web_tables

::: minetwin.block_model.cells

::: minetwin.serving.schema
    options:
      members: false

::: minetwin.serving.frames

::: minetwin.serving.load

::: minetwin.serving.database

::: minetwin.serving.queries

::: minetwin.serving.cases

## Pipeline de DVC

::: minetwin.io.dvc_pipeline

## Documentación e informe

::: minetwin.reporting.key_figures

::: minetwin.reporting.embed

::: minetwin.reporting.figures
