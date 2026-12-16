# ADR-023: Modelos gold tabulares en dbt, con frontera explícita respecto de Python
Fecha: 2026-12-15   Estado: aceptado

## Contexto
La tarea 2.3 implementa ADR-004 (dbt-duckdb para silver → gold tabular). El ADR-004 dejó abierta
la frontera entre Python y dbt por tabla, dónde escribe dbt, cómo recibe las rutas del proyecto y
cómo se integra con Dagster (ADR-022) y con la CI (ADR-016) sin datos reales.

## Decisión
- **Frontera:** lo numérico o geométrico (desurvey, merge de intervalos, luego compósitos y
  kriging) queda en Python y escribe Parquet en `data/03_gold/`. Lo tabular (agregados, resúmenes,
  KPIs) va en dbt y escribe tablas en `data/03_gold/gold.duckdb`. dbt nunca escribe silver.
- **Fuentes:** `silver.duckdb` se adjunta en **solo lectura** (alias `silver`) y los Parquet de
  Python entran como fuentes externas (`external_location`). Modelos `stg_*` como vistas finas
  (renombre a nombres con unidad) y modelos gold como tablas: `drillhole_summary`,
  `domain_stats`, `campaign_stats`.
- **Rutas:** `dbt/profiles.yml` lee `MINETWIN_SILVER_DIR` y `MINETWIN_GOLD_DIR`, que arma
  `minetwin.io.dbt_runner.dbt_env` desde `configs/project.yaml`. `run_dbt` corre dbt en un
  **subproceso** (dbt-duckdb mantiene la base abierta en el proceso que lo invoca, lo que impedía
  leer `gold.duckdb` después). `make dbt` = `dbt build`.
- **Tests sin paquetes externos:** `unique`, `not_null`, `relationships`, una macro genérica
  propia `accepted_range` y tres tests singulares de conservación y coherencia de metros. Sin
  `dbt_utils`, para que `dbt build` no dependa de `dbt deps` ni de red (CI, contenedor).
- **Dagster:** `dagster-dbt` con `@dbt_assets`; las fuentes declaran `meta.dagster.asset_key` de
  los assets de Python que las producen, y el grafo queda conectado. El manifiesto se regenera al
  cargar las definiciones si falta o si cambió `dbt/`. En el contenedor, `dbt/` se monta en solo
  lectura y `DBT_TARGET_PATH` apunta al volumen de Dagster.
- **CI:** un fixture sintético que arma el propio test de pytest (3 sondajes con resultados
  calculados a mano) corre `dbt build` dentro de `make check`. Telemetría de dbt desactivada.

## Alternativas consideradas
- **dbt escribe dentro de `silver.duckdb`:** mezcla capas en un archivo y rompe el reemplazo
  atómico de silver (ADR-022).
- **Modelos en pandas:** sin tests declarativos ni linaje (contradice ADR-004).
- **`dbtRunner` en el mismo proceso:** más rápido, pero deja la conexión DuckDB abierta en estado
  de clase de dbt-duckdb.
- **`dbt_utils` para los tests de rango:** obliga a `dbt deps` con red en CI y en la imagen.
- **Fixture de CI versionado en `tests/fixtures/`:** archivos binarios (DuckDB, Parquet) difíciles
  de revisar; el test que los arma deja visibles los números esperados.

## Consecuencias (positivas / negativas)
- (+) Linaje silver → Python → dbt visible en Dagster; tests de datos en cada `dbt build`.
- (+) gold.duckdb se regenera entero sin tocar silver.
- (−) Dos lugares de transformación: cada tabla gold nueva debe decidir de qué lado va.
- (−) Arrancar dbt en subproceso cuesta ~2 s por llamada.
