# Diseño corto: tarea 5.1, normal score + SGS multi-realización en Zarr

Fecha: 2026-12-21. Tarea 5.1 del PLAN §10 (Fase 5) y §6 M5 (SGS: ≥ 50 realizaciones, 100 si el
cómputo lo permite, cambio de soporte por promedio a bloque); ADR-006, ADR-011 y ADR-028. Sin ronda
de preguntas: las decisiones son mías y van marcadas `[SUPUESTO]` donde corresponde.

## Intención
El OK da la mejor ley por bloque, suavizada. La SGS genera realizaciones equiprobables que
reproducen la variabilidad de los datos (histograma y variograma): de ellas salen la
incertidumbre por bloque (P10/P50/P90, probabilidad sobre la ley de corte) y, en la 5.3, las
curvas tonelaje-ley con bandas.

**No-objetivos:** validación de las realizaciones (5.2), clasificación y tonelaje-ley (5.3).
**Anti-objetivo:** realizaciones que no honran los datos (los nodos con dato quedan fijos).

## Decisiones
- **Por dominio, bordes duros**, en los dominios con modelo de variograma (como el OK).
- **Normal scores desagrupados** (pesos por celdas como en la IK) con desempate al azar; tabla
  inversa con colas lineales hasta 0 ppb abajo y 1.2 × el máximo arriba `[SUPUESTO]`. Variograma:
  el de normal scores de la 4.1 (`au_ppb_cap_ns`), **reescalado a meseta 1**: la transformación
  inversa supone varianza 1 y el ajuste de la 4.1 deja la meseta entre 0.8 y 1.2 (corrección hecha
  en la 5.3 tras la revisión independiente).
- **Nodos:** 2 × 2 × 1 por bloque de 10 × 10 × 5 m (nodos de 5 × 5 × 5 m) `[SUPUESTO]`; el valor del
  bloque es el promedio de sus 4 nodos ya transformados a ley (cambio de soporte del PLAN).
- **Reubicación de datos** en el nodo que los contiene (como `sgsim`): los nodos con dato quedan
  fijos y la búsqueda de vecinos es una sola, sobre la grilla. Si dos datos caen en un nodo, gana
  el más cercano al centro. Los compósitos del dominio fuera de sus bloques (celdas que el sólido
  asignó a otro dominio) agregan un nodo que condiciona pero no se simula ni se promedia
  (corrección hecha en la 5.3; el kriging ya los usaba).
- **Búsqueda:** plantilla de desplazamientos dentro del elipsoide del variograma (radios a lo sumo
  200 m, `configs/kriging.yaml`), ordenada por distancia anisótropa y recortada a 20 000
  desplazamientos; hasta 16 nodos conocidos `[SUPUESTO]`. Kriging simple con media 0.
- **100 realizaciones** `[SUPUESTO: el PLAN pide 100 si el cómputo lo permite]`: el núcleo numba
  corre una realización por hilo (~3 min en MB, el dominio más grande, con 16 hilos). Se simula por
  lotes de 16 realizaciones para acotar la memoria.
- **Semillas** derivadas de la del proyecto por dominio (`derive_seed`).
- **Validación** (tests): la normal score ida y vuelta (PLAN §9.3); los nodos con dato conservan
  su valor; sin datos, media ~0 y varianza ~1 sobre muchas realizaciones; el núcleo compilado
  coincide con el de Python (subproceso, como en la 4.2).
- Corrección de paso: el `try` del `solve` dentro del `prange` impedía a numba paralelizar (también
  en el kriging de la 4.2); se movió a una función auxiliar (`_solve`). `make kriging` bajó de
  ~65 s a ~21 s.

## Salidas
- `data/03_gold/block_model_sgs.zarr` (ADR-028): `au_ppb_sgs[block, realization]`.
- Gold `block_model_sgs_summary` (por bloque: media, desviación, P10, P50, P90, P(Au > corte)),
  `sgs_realizations` (dominio × realización: media y varianza) y `sgs_summary` (por dominio).
- `reports/sgs.md`; capas "SGS P50", "SGS P90 − P10" y "SGS P(Au > corte)" en la página
  Estimación; `make sgs` y assets Dagster.
