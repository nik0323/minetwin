# ADR-028: Realizaciones SGS en Zarr con dimensiones (bloque, realización)
Fecha: 2026-12-21   Estado: aceptado (precisa ADR-006)

## Contexto
ADR-006 decidió guardar las realizaciones en un `xarray.Dataset` con dimensiones
`x, y, z, realization` en Zarr. El modelo de bloques real es ralo: 767 mil bloques en una grilla
de 216 × 618 × 224 (30 millones de celdas, 2.5 % ocupado); los dominios llenan entre el 1 % y el
3 % de su caja. Un cubo denso con 100 realizaciones serían 3 000 millones de celdas casi vacías.

## Decisión
El Dataset (`data/03_gold/block_model_sgs.zarr`) tiene dimensiones **`block`** (una fila de
`block_model`) y **`realization`**; los índices `i, j, k`, el centro `x, y, z` y el dominio son
coordenadas de `block`. Se escribe por lotes de realizaciones con chunks `(65 536, 10)`. Los
estadísticos por bloque (media, desviación, P10/P50/P90, probabilidad sobre la ley de corte) van
además en Parquet (`block_model_sgs_summary`) para SQL, como decía ADR-006.

## Alternativas consideradas
- **Cubo denso `x, y, z, realization`:** el de ADR-006; inviable por tamaño en esta grilla rala.
- **Solo Parquet en formato largo:** 77 millones de filas por variable, lento de leer por
  realización.

## Consecuencias (positivas / negativas)
- (+) Tamaño proporcional a los bloques reales; leer una realización o un bloque es un corte.
- (−) Para una vista 3D densa hay que reconstruir la grilla desde `i, j, k` (lo hace la web).
