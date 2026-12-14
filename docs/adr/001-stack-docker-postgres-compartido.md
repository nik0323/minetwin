# ADR-001: Stack docker local con un PostgreSQL+PostGIS compartido
Fecha: 2026-12-13   Estado: aceptado

## Contexto
La tarea 0.3 pide levantar con `make up` la capa de servicio (PostgreSQL 16 + PostGIS, PLAN §5.3),
el tracking de MLflow y Dagster (PLAN §3.2). MLflow y Dagster necesitan cada uno un almacén de
metadatos; ambos aceptan PostgreSQL o SQLite. La máquina de desarrollo tiene 8 GB de RAM asignados
a Docker.

## Decisión
- Un solo contenedor `postgis/postgis:16-3.7` con tres bases: la de servicio (`POSTGRES_DB`, con
  PostGIS), `mlflow` (backend store) y `dagster` (runs, event log, schedules). Las dos últimas se
  crean con `docker/postgres/initdb/20-service-databases.sql`.
- MLflow 3.18.1 en imagen propia (`python:3.12-slim` + `psycopg[binary]`), URI
  `postgresql+psycopg://…/mlflow`, artefactos en el volumen `mlflow-artifacts` servidos por el
  propio servidor (`--serve-artifacts`).
- Dagster 1.13.33: `dagster-webserver` y `dagster-daemon` comparten imagen; `QueuedRunCoordinator`
  y `DefaultRunLauncher` (los runs corren dentro del daemon). La code location `minetwin` se carga
  in-process desde `orchestration/definitions.py`, montado como volumen.
- Puertos publicados solo en `127.0.0.1`; credenciales en `.env` (plantilla `.env.example`).
- Todos los servicios tienen healthcheck; `make up` usa `docker compose up --wait`.

## Alternativas consideradas
- **Un PostgreSQL por servicio:** aislamiento total, pero triplica memoria y volúmenes sin
  beneficio a esta escala.
- **SQLite para MLflow y Dagster:** sin dependencias, pero el daemon y el webserver de Dagster
  comparten instancia entre contenedores y SQLite en volumen compartido no soporta bien
  escrituras concurrentes.
- **Contenedor gRPC de código separado + `DockerRunLauncher`** (despliegue de referencia de
  Dagster): aísla dependencias por run, pero requiere montar el socket de Docker y no aporta nada
  mientras haya una sola code location.
- **Imagen oficial `ghcr.io/mlflow/mlflow`:** no incluye driver de PostgreSQL.

## Consecuencias (positivas / negativas)
- (+) Un solo `make up` levanta todo con ~1 GB de RAM; un volumen de base de datos que respaldar.
- (+) La capa de servicio ya es PostgreSQL real desde la Fase 0 (paridad con despliegue).
- (−) Un fallo del contenedor `db` tumba MLflow y Dagster a la vez.
- (−) Las bases `mlflow` y `dagster` usan el mismo usuario que la de servicio; aceptable en local,
  a separar si el stack se despliega.
- (−) El script de init solo corre con el volumen `pgdata` vacío: cambios en él exigen
  `docker compose down -v` (borra los datos de las tres bases).
- (−) Cuando los assets importen `minetwin`, la imagen de Dagster deberá instalar el paquete.
