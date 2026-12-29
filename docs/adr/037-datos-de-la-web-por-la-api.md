# ADR-037: Los datos de la web viajan por la API en Parquet
Fecha: 2026-12-24   Estado: aceptado

## Contexto
La web leía unas 45 tablas de `data/03_gold/`. Para desplegarla (8.3) y cumplir el PLAN (§10, 8.2) debe
pedirlas a la API. Las rutas de la 8.1 entregan consultas acotadas en JSON; las figuras necesitan tablas
completas, y el modelo de bloques tiene 644 mil filas.

## Decisión
- **Cada página tiene un conjunto de tablas** (`minetwin.viz.datasets`), que se arma al cargar la base con las
  mismas funciones que antes usaba la web.
- **Las tablas se guardan como Parquet en la base** (`serving.web_table`), en la transacción de la carga: la web
  y las demás rutas muestran siempre la misma carga.
- **La API las entrega sin abrirlas**: `GET /datasets` es el catálogo y `GET /datasets/{dataset}/{table}` el
  archivo, con la huella del contenido como `ETag`. La web guarda solo la última versión de
  cada tabla y la baja de nuevo cuando cambia su huella.
- **Del modelo de bloques viaja solo lo que se dibuja**, con leyes en precisión simple. Las
  probabilidades simuladas quedan en doble: el visor las compara con umbrales exactos.
- **`configs/` sigue en la imagen de la web.** Son parámetros versionados con el código, no datos.
- **`kpi_snapshot` (PLAN §5.3) no se crea.** El panel se arma con los mismos conjuntos que el resto; una tabla
  aparte repetiría cifras.

## Actualización (2026-12-29)
Las tablas siguen en la base, pero las abre la API y solo van las que usa alguna vista (`minetwin.serving.web_tables`, ADR-050). La
web actual pide resultados armados, no tablas, y las rutas `/datasets` se eliminaron.

## Alternativas consideradas
- **Una ruta JSON por tabla:** unas 40 rutas y esquemas que solo usaría esta web, y cientos de MB para los bloques.
- **Que las figuras se dibujen en la API:** mezcla presentación con datos y cada filtro sería una petición.
- **Archivos en un almacenamiento de objetos:** otro servicio, y sus datos podrían no calzar con la base.
- **Dejar la lectura directa como respaldo:** dos caminos que probar, y el error de uno taparía al otro.

## Consecuencias (positivas / negativas)
- (+) La web no necesita `data/` ni unir tablas: su única dependencia es la API.
- (+) Una página nueva agrega un conjunto, no una ruta.
- (−) `make web` necesita la API con datos (`make up` y `make load-postgis`), también en desarrollo.
- (−) Las tablas repiten en la base parte de lo que ya está por filas: con los datos reales son 40 MB más
  (170 en total, de los 500 de un plan gratuito).
- (−) La web ocupa unos 0.8 GB con todas las páginas abiertas: 350 MB son librerías y 90 el modelo de bloques.
  Es justo para un plan gratuito de 1 GB (se ve en la 8.3). *Resuelto en el ADR-043: 285 MB.*
- (−) `/datasets` es un contrato entre la web y su propia API: terceros deben usar las rutas tipadas.
- (−) La configuración de la web puede no ser la de los datos cargados si se despliegan por separado.
