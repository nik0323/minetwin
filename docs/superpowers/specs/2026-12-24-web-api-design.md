# 8.2 — La web consume la API (diseño)
Fecha: 2026-12-24. Decisiones y alternativas: ADR-037.

## Objetivo
Que la web no abra ningún archivo de `data/`: todo lo que muestra llega por HTTP. Así se puede desplegar
separada de los datos (8.3) y todas las páginas muestran una misma carga. De paso, la web usa los casos
económicos de la 8.1: se puede probar otro precio u otros costos y ver el VAN.

No cambia lo que muestran las páginas ni sus figuras. `configs/` sigue dentro de la imagen de la web.

## Piezas
| Módulo | Qué hace |
|---|---|
| `minetwin.viz.datasets` | Arma los conjuntos de tablas de cada página desde gold y los pasa a Parquet y de vuelta |
| `minetwin.serving.schema` | Tablas `web_dataset` y `web_table` |
| `minetwin.serving.load` | Las carga en la misma transacción que el resto |
| `api.data` | `GET /datasets` y `GET /datasets/{dataset}/{table}` (Parquet) |
| `minetwin.io.api_client` | `request_bytes`: contenido y `ETag` |
| `web/ui.py` | Catálogo (15 s en caché), tablas en caché por versión, mensajes de lo que falta |
| `web/views/plan.py` | Sección "Prueba otros supuestos" |

## Comportamiento
- Cada tabla tiene por versión la huella de su contenido. Si no cambió entre dos cargas, no se vuelve a bajar.
- Un conjunto que no se ha calculado no impide cargar los demás: queda registrado con el comando que falta y
  su página lo dice.
- Sin API o sin datos cargados, la página explica cómo levantarlos.
- Si los datos cambian entre el catálogo y la descarga, la página pide recargar en vez de mezclar.

## Pruebas
- `make check`: ida y vuelta de cada conjunto; las páginas contra la API real por HTTP, con las consultas a la
  base reemplazadas por los datos sintéticos; web sin API y sin datos.
- `make smoke`: carga y descarga contra PostGIS; la web del stack no monta `data/`.
