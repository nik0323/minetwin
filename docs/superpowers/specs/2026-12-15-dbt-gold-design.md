# Diseño — Tarea 2.3: dbt-duckdb, modelos gold tabulares con tests

Fecha: 2026-12-15 · Aprobado en conversación.

## Intención
Dejar tablas resumen gold en SQL, con linaje y tests declarativos (ADR-004), listas para la EDA (2.4),
el contraste público (2.5) y los filtros del visor 3D (2.6). Además, demostrar modelado SQL con dbt.

## Objetivos
- Proyecto `dbt/` (adaptador `dbt-duckdb`) con fuentes sobre `data/02_silver/silver.duckdb` y sobre los
  Parquet gold de Python (`drillhole_traces`, `intervals_merged`).
- Staging `stg_*` (vistas finas, solo selección/renombre) por fuente.
- Tres modelos gold materializados como tablas en `data/03_gold/gold.duckdb`:
  - `drillhole_summary`: 1 fila por sondaje. Collar (x, y, z, campaña, tipo), largo (`max_depth`),
    metros ensayados, Au/Ag/As ponderados por largo, Au máximo, % de metros con Au censurado y dominio
    con más metros.
  - `domain_stats`: por dominio. Metros, n.º de muestras distintas y leyes ponderadas por largo
    (reproduce la auditoría §2.2).
  - `campaign_stats`: por campaña. N.º de sondajes, metros ensayados y % de Au censurado.
- `schema.yml` con la descripción y la unidad de cada columna, y tests: `unique`, `not_null`,
  `relationships` contra collar, rangos (`dbt_utils.accepted_range` o equivalente) y un test singular
  de conservación (metros por dominio = metros en `intervals_merged`).
- Asset Dagster vía `dagster-dbt` dentro del job `pipeline`, aguas abajo de `intervals_merged`.
- `make dbt` (`dbt build`), y `dbt build` en CI sobre un fixture sintético pequeño.
- ADR-023: frontera Python/dbt y ubicación de `gold.duckdb`.

## No-objetivos
- Mover a SQL lo que ya está en Python (desurvey, merge de intervalos).
- Modelos de fases futuras (compósitos, `grade_tonnage`, `kpi_snapshot`).
- Carga a PostGIS (Fase 8).

## Restricciones
- Leyes ponderadas por **largo** (`sum(ley·length)/sum(length)`), sobre los segmentos con ensayo; los
  nulos de una ley se excluyen de esa ley (numerador y denominador).
- Au censurado: se usa el valor tal como queda en silver (sin imputar DL/2: eso es de la 2.4).
- Nada de `data/` en git; el fixture de CI es sintético y vive en `tests/fixtures/` (o lo genera un script).
- `make check` verde; los tests Python que toquen dbt siguen la regla TDD.

## Enfoques considerados
1. **dbt lee silver.duckdb y los Parquet; escribe en un `gold.duckdb` aparte** (elegido). Silver queda de
   solo lectura para dbt y gold se puede regenerar por completo.
2. dbt escribe dentro de `silver.duckdb`: mezcla capas en un mismo archivo y rompe el reemplazo atómico
   de silver (1.6).
3. Modelos en pandas: no cumple ADR-004 (sin tests declarativos ni linaje).

## Queda a criterio del constructor
- Versiones exactas de `dbt-core`/`dbt-duckdb`/`dagster-dbt` compatibles con Dagster 1.13.33.
- Cómo se genera el fixture de CI (archivos chicos versionados o un script que los arma).
- Nombres finales de columnas, en inglés y con sufijo de unidad (`_ppb`, `_ppm`, `_m`, `_pct`).
