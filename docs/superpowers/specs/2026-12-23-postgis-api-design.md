# 8.1 — Gold en PostGIS y API de datos (diseño)
Fecha: 2026-12-23. Decisiones y alternativas: ADR-036.

## Objetivo
Que la web (8.2) y terceros lean los resultados por HTTP, sin abrir archivos, y puedan pedir un plan con
otros supuestos.

## Piezas
| Módulo | Qué hace |
|---|---|
| `minetwin.serving.schema` | Tablas de `serving` (datos) y `app` (casos), con unidades en los comentarios |
| `minetwin.serving.frames` | Arma cada tabla desde silver y gold; leyes en g/t |
| `minetwin.serving.load` | Carga en una transacción (`make load-postgis`, asset `serving_database`) |
| `minetwin.serving.database` | Conexión, transacción de solo lectura con tiempo máximo, errores sin SQL ni host |
| `minetwin.serving.queries` | Una función por consulta |
| `minetwin.serving.cases` | Cola de casos económicos |
| `api.data`, `api.schemas_data` | Rutas y contrato |

## Rutas
`/drillholes`, `/drillholes/{id}`, `/drillholes/{id}/trace`, `/composites`, `/variograms`,
`/variograms/{domain}/{variable}`, `/block-model/summary`, `/block-model/bench/{z}`,
`/block-model/section`, `/resources`, `/economics/npv-distribution`, `POST /economics/run`,
`/economics/runs/{id}`.

- Listas largas: `{total, limit, offset, items}`; 100 filas por página, 1 000 como máximo.
- Errores RFC 7807: 404 si no existe, 422 si el filtro es inválido (sin tocar la base), 429 si la cola está
  llena, 503 si la base no responde o no tiene datos.
- Límites y rangos en `configs/api.yaml`.

## Pruebas
- `make check`: tablas contra el esquema con datos sintéticos y con el pipeline completo, filtros
  inválidos, base caída.
- `make smoke` (marcador `docker`, también en la CI): carga y contrato completo en una base temporal,
  carga fallida, plan de otra configuración, lectura durante una carga, cola llena y casos interrumpidos.
