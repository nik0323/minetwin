# ADR-022: Orquestación de la Fase 1 con multi-assets, checks bloqueantes e imagen desde uv.lock
Fecha: 2026-12-14   Estado: aceptado

## Contexto
La tarea 1.6 cierra la Fase 1: el DoD pide silver cargado en DuckDB, cero violaciones fuera de
cuarentena y un reporte generado *por el pipeline* (PLAN §10). ADR-007 eligió Dagster con
assets; faltaba decidir la granularidad de los assets, cómo frenar el pipeline si los crudos
cambian, cómo testear sin el stack docker y cómo llega el paquete `minetwin` al contenedor.

## Decisión
- **Un asset por tabla, calculados en bloque:** `bronze_<tabla>` y `silver_<tabla>` son
  `multi_asset` que llaman una vez a `ingest_bronze` / `build_silver_from_bronze` (la lógica de
  silver necesita todas las tablas juntas: FK, Q9). El linaje se ve por tabla y la lógica no se
  duplica. Les siguen `silver_duckdb` (`data/02_silver/silver.duckdb`) y `data_quality_report`.
- **Check bloqueante** `raw_files.coincide_con_manifiesto`: si un crudo cambió, no corre nada
  aguas abajo. Checks `filas_cuadran` y `esquemas_pandera` sobre `silver_load_audit`.
- **`ProjectPaths`** (`ConfigurableResource`) resuelve la raíz del proyecto; los tests
  materializan todos los assets en proceso (`dagster.materialize`) sobre un proyecto temporal.
- **Dagster en el entorno local** (grupo `orchestration`, misma versión que la imagen) y
  `make pipeline` (`dagster job execute -j fase1_ingesta`), sin necesidad del stack.
- **La imagen instala el proyecto desde `uv.lock`** (`uv export` + `uv pip install`), con uv
  copiado de la imagen oficial; `orchestration/`, `configs/`, `pyproject.toml`, `data/` y
  `reports/` se montan como volúmenes. La prueba de humo exige que la code location cargue los
  assets.
- **mypy:** en `orchestration.*` se permiten genéricos sin parámetro, porque Dagster interpreta
  en ejecución las anotaciones de retorno y no acepta `MaterializeResult[None]`. `src/` sigue en
  modo estricto completo.

## Alternativas consideradas
- **Un asset por regla o por tabla con cálculo independiente:** obliga a partir `build_silver`,
  cuyo invariante (cada fila una vez en silver o en cuarentena) se verifica sobre todas las tablas.
- **I/O managers de Dagster:** los Parquet ya los escribe `minetwin` (atómicos, reproducibles);
  un I/O manager agregaría una segunda forma de persistir lo mismo.
- **Sensor sobre `data/00_raw/` (PLAN §9.1):** se pospone; con un dataset estático, el check
  bloqueante cubre el riesgo real (crudos modificados).
- **`pip install .` en la imagen:** resuelve versiones nuevas en cada build; el lock garantiza
  las mismas que en local y CI.

## Consecuencias (positivas / negativas)
- (+) `make pipeline` y el job en el stack producen los mismos artefactos; DoD de la Fase 1 cumplido.
- (+) Un cambio en los crudos se detecta antes de tocar bronze.
- (−) La imagen se reconstruye cuando cambia `src/` (`make up` usa `--build`).
- (−) Las claves de los assets bronze se fijan con `configs/ingest.yaml` al cargar las
  definiciones; agregar una tabla exige recargar la code location.
