# ADR-043: La web no carga las librerías de cálculo ni el modelo de bloques para abrir
Fecha: 2026-12-25   Estado: aceptado

## Contexto
La web ocupaba unos 735 MB tras recorrer sus 15 páginas y la primera visita tardaba entre 9 y 10 s, justo para un plan gratuito
de 1 GB. Medido en su contenedor:

- Las figuras toman nombres de tablas y rótulos de los módulos que calculan, y con ellos venían scipy, scikit-learn, LightGBM,
  xarray y DuckDB: cerca de 100 MB y más de la mitad de la primera visita.
- El visor bajaba los 644 mil bloques (92 de los 119 MB en tablas) para saber qué capas ofrecer.
- Unos 300 MB eran memoria ya liberada que glibc y Arrow no devolvían al sistema.

## Decisión
- **Las librerías de cálculo se importan dentro de la función que las usa.** Un test abre los módulos de la web en un proceso
  aparte y falla si carga alguna. numba y pandera quedan: sus decoradores y esquemas se evalúan al importar.
- **El visor recibe las celdas ya agrupadas** (`estimation/cells`), que se calculan al cargar la base. Los bloques se bajan
  solo en Estimación, Geometalurgia y Rajo, con índices de 16 bits y textos como categorías (92 → 61 MB).
- **La imagen de la web limita lo que retiene el asignador**: `MALLOC_ARENA_MAX`, `MALLOC_TRIM_THRESHOLD_` y
  `ARROW_DEFAULT_MEMORY_POOL`.
- **`web/serve.py` importa las figuras antes de abrir el puerto**, para que ese tiempo no lo espere la primera visita.

## Actualización (2026-12-29)
La web de este ADR se eliminó (ADR-050). Los imports dentro de funciones se quedan.

## Alternativas consideradas
- **Separar los nombres y rótulos en módulos propios:** más limpio, pero son 19 módulos y sus etapas de DVC para el mismo efecto.
- **Pedir cada corte a la API:** ahorra otros 60 MB, pero cada movimiento del control esperaría a la red.
- **`MALLOC_MMAP_THRESHOLD_` bajo:** ahorra lo mismo que las variables elegidas y agrega una llamada al sistema por cada
  arreglo mediano.
- **Un plan con más memoria:** cuesta y no arregla la espera.

## Consecuencias (positivas / negativas)
- (+) 285 MB tras recorrer todo dos veces (memoria anónima del contenedor, `anon` en `memory.stat`). La primera visita toma 1.6 s en Resumen y 2.8 s en el Visor.
- (−) Los imports dentro de funciones se apartan de la costumbre; el test explica por qué.
- (−) Un import que falta aparece al llamar la función, no al cargar el módulo.
- (−) Los ajustes de memoria son de glibc: no actúan en Windows (`make web`) ni en una imagen Alpine.
- (−) Una base cargada antes de este cambio no tiene las celdas: el visor avisa y no ofrece los bloques hasta
  correr `make load-postgis`.
