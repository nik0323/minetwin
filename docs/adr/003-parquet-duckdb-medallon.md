# ADR-003: Parquet + DuckDB para las capas bronze, silver y gold
Fecha: 2026-12-13   Estado: aceptado

## Contexto
Los datos (sondajes, ensayes, compósitos, modelo de bloques tabular) caben en una máquina, pero se
consultan muchas veces con SQL y pandas a lo largo del pipeline (PLAN §3.1, §5).

## Decisión
Arquitectura medallón en archivos Parquet bajo `data/01_bronze`, `02_silver` y `03_gold`,
consultados con DuckDB embebido. Bronze es inmutable (tal cual llegó + metadata de carga).

## Alternativas consideradas
- **Spark:** sobredimensionado para el volumen; agrega un clúster sin beneficio.
- **PostgreSQL como almacén analítico:** posible, pero exige servidor para cada análisis local;
  queda solo como capa de servicio (ADR-005).
- **CSV:** sin tipos ni compresión columnar.

## Consecuencias (positivas / negativas)
- (+) Cero servidores para el análisis; SQL rápido sobre Parquet; fácil de versionar con DVC.
- (+) Formato abierto leído por pandas, polars, DuckDB y dbt.
- (−) Concurrencia de escritura limitada (un escritor por archivo DuckDB).
- (−) Hay que mantener la sincronía entre gold (Parquet) y la capa de servicio (PostGIS).
