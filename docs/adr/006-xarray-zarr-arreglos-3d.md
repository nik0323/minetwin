# ADR-006: xarray + Zarr para modelos de bloques y realizaciones
Fecha: 2026-12-13   Estado: aceptado

## Contexto
La simulación produce N realizaciones × ~10⁶ bloques. En tablas eso son decenas de millones de filas
difíciles de manejar; a la vez, SQL y la API necesitan una vista tabular (PLAN §3.2, M5).

## Decisión
Arreglos en `xarray.Dataset` con dimensiones `x, y, z, realization`, persistidos en Zarr.
En paralelo, una tabla Parquet indexada por `(i, j, k)` con los estadísticos por bloque para SQL.

## Alternativas consideradas
- **NetCDF:** formato estándar, pero peor en escritura paralela por bloques (chunks).
- **Solo tablas Parquet:** inmanejable con muchas realizaciones.

## Consecuencias (positivas / negativas)
- (+) Escritura por chunks y en paralelo por realización o dominio; acceso perezoso.
- (−) Dos representaciones del mismo modelo que mantener consistentes.
