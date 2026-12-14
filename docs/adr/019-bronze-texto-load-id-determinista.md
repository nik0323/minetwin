# ADR-019: Bronze como texto normalizado con load_id determinista
Fecha: 2026-12-14   Estado: aceptado

## Contexto
La capa bronze debe guardar los datos "tal cual llegaron + metadata de carga" (ADR-003, PLAN §3.1),
pero los CSV del curso traen ruido de formato que no es información: `HOLE_NUMBER` con relleno a
ancho fijo (Q1), separador `;` solo en ensayos (Q2), `-99` como "sin dato" (Q3), columnas sin nombre
(Q15) y encabezados repetidos en la tabla de codificación. Además, el pipeline debe ser
reproducible (PLAN §9.2): el mismo archivo crudo tiene que producir el mismo bronze.

## Decisión
- Cada CSV de `configs/ingest.yaml` se guarda como `data/01_bronze/<tabla>.parquet` con **todas
  sus columnas como `string`**. Inferir tipos es tarea de silver (pandera, tarea 1.3).
- Los lectores (`minetwin.io.readers`) solo aplican normalizaciones que no cambian el dato:
  detectan la codificación y el separador, quitan espacios de relleno, convierten en nulo las
  celdas vacías y los centinelas numéricos (`-99`), y dan nombre a los encabezados vacíos
  (`unnamed_<i>`) o repetidos (`<nombre>_<k>`). Una fila con otro número de campos es un error.
- Se agregan `_load_id`, `_source_file` y `_source_row` (la línea física en el CSV, para
  rastrear cualquier registro en cuarentena hasta su origen).
- `load_id = <tabla>-<12 primeros hex del SHA-256 del CSV>`: no lleva fecha de carga, así que dos
  cargas del mismo archivo producen Parquet idénticos byte a byte.
- Antes de leer, `data/00_raw/` se verifica contra `data/raw_manifest.json` (tarea 1.1).

## Alternativas consideradas
- **Bronze tipado (inferencia de pandas/pyarrow):** convierte en silencio `05QD-202` o códigos
  con ceros a la izquierda y oculta errores de formato; mejor tipar con un esquema explícito en
  silver.
- **Bronze byte a byte (sin normalizar):** obliga a que cada consumidor repita el `strip`, la
  detección de separador y los `-99`; esas reglas pertenecen a la ingesta.
- **`load_id` con fecha y hora o UUID:** rompe la reproducibilidad; la fecha de cada carga se
  registrará en `load_audit` (silver), no en los datos.

## Consecuencias (positivas / negativas)
- (+) Bronze es reproducible y cada fila se rastrea hasta su archivo y su línea.
- (+) Silver parte de texto limpio y aplica los tipos y las reglas Q4–Q14 en un solo lugar.
- (−) Convertir `-99` en nulo en bronze impide distinguir "-99" de "vacío"; en el dataset actual
  no hay celdas vacías en las columnas con `-99`, y el flag `is_missing` de silver se deriva del
  nulo.
- (−) Las columnas vacías (Q15) ocupan espacio en bronze hasta que silver las descarta.
