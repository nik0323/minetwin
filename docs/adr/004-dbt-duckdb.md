# ADR-004: dbt-duckdb para las transformaciones tabulares silver → gold
Fecha: 2026-12-13   Estado: aceptado

## Contexto
Parte de las transformaciones silver → gold son SQL tabular (uniones de intervalos, agregados, KPIs).
Se quiere linaje, tests de datos y modelado SQL demostrable (PLAN §3.2, §9.3).

## Decisión
Proyecto `dbt/` con el adaptador `dbt-duckdb` para los modelos tabulares silver → gold, con
`schema.yml` que documenta la unidad de cada columna y tests (`unique`, `not_null`,
`relationships`, rangos). Las transformaciones numéricas (desurvey, compósitos, kriging) quedan en
Python dentro de `src/minetwin/`.

## Alternativas consideradas
- **SQL suelto en scripts:** sin tests, sin linaje ni documentación generada.
- **Todo en pandas:** pierde la demostración de modelado SQL y los tests declarativos.

## Consecuencias (positivas / negativas)
- (+) Linaje y documentación de tablas; `dbt test` en CI sobre el fixture.
- (−) Dos lugares de transformación (dbt y Python): la frontera debe quedar clara por tabla.
- (−) Dagster debe orquestar dbt (integración `dagster-dbt`).
