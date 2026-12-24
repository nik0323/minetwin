# ADR-036: Capa de servicio en PostGIS y casos económicos en la API
Fecha: 2026-12-23   Estado: aceptado

## Contexto
El PLAN (§5.3, §8) pide una API sobre PostgreSQL + PostGIS con sondajes, bloques, recursos y un caso
económico a pedido. Los resultados viven en Parquet, los produce el pipeline y cambian juntos. Falta
decidir cómo llegan a la base y dónde se calculan los casos.

## Decisión
- **Se carga todo o nada.** `make load-postgis` y el asset `serving_database` de Dagster arman las tablas
  en un esquema aparte, con `COPY`, y al final reemplazan `serving` en la misma transacción.
- **Lectores y carga toman primero el mismo candado** (`load_info`). Quien lee termina con los datos
  que empezó a leer, y no hay bloqueo cruzado.
- **`load_info` guarda la huella de los datos y la configuración económica.** La API resuelve los casos con
  esa, no con la de su imagen. Al cargar se resuelve el caso vigente: si no repite el VAN del plan, los
  `configs/` cambiaron después de calcularlo y la carga se niega.
- **El esquema `app` sobrevive a las cargas.** Tiene los casos económicos, cada uno con la huella de los
  datos que usó.
- **Los casos corren en la API, de a uno, en un hilo.** Rehacen el plan del escenario `sgs` entre los
  mismos rajos anidados, con la función de la sensibilidad del pipeline. Un caso repetido no se recalcula.
- **SQLAlchemy Core y SRID 0.** Las coordenadas son una grilla local (`crs: null`); el tipo `geometry` se
  declara en el repositorio.
- **Bancos y secciones van por columnas** (`x`, `y`, `value`), del plano de bloques más cercano, y con gzip.

## Alternativas consideradas
- **Actualizar filas (`upsert`):** los bloques que desaparecen quedarían, y un lector vería mezclas.
- **Una cola externa (Celery, Redis):** otro servicio que desplegar para cálculos de un segundo.
- **Volver a optimizar los rajos en cada caso:** tarda minutos y pide el modelo de bloques completo.
- **GeoAlchemy:** una dependencia para dos tipos de columna.
- **`?price` en `/economics/npv-distribution` (PLAN §8):** otro precio cambia el plan, no solo el
  histograma. Para eso está `POST /economics/run`.

## Consecuencias (positivas / negativas)
- (+) Cargar los datos reales toma unos 20 s, con la comprobación del plan, y ocupa 143 MB: cabe en un plan gratuito de 500 MB.
- (+) El caso con los supuestos vigentes repite el VAN del pipeline.
- (−) Durante la carga conviven dos copias: hace falta el doble de espacio.
- (−) La cola vive en la memoria de la API. Un caso interrumpido (reinicio, corte de la base) queda
  pendiente 2 min; después se marca como fallido y se puede volver a pedir.
- (−) Los rajos anidados llegan a 1.30 veces el precio vigente. Con un precio mayor, el VAN de un caso
  puede quedar corto; la respuesta lo avisa (`largest_pit`).
- (−) El primer caso tras reiniciar tarda unos 10 s, por la compilación de numba.
- (−) Los casos no simulan el riesgo: dan un VAN, no su distribución.
- (−) `app` no tiene migraciones. Si cambian sus columnas hay que borrarla; solo guarda resultados que se
  pueden recalcular.
- (−) `/plant/stream` queda para la Fase 10.
