-- Se ejecuta una sola vez, al crear el volumen `pgdata` (entrypoint oficial de postgres).
-- La imagen postgis/postgis ya habilita la extensión postgis en POSTGRES_DB.
-- Bases separadas para el backend de MLflow y la instancia de Dagster (ADR-001).
CREATE DATABASE mlflow;
CREATE DATABASE dagster;
