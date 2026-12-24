# Diseño corto: tarea 7.3, DVC

Fecha: 2026-12-23. PLAN §3.4, §9.2 y §10 (Fase 7). Sin ronda de preguntas. Arquitectura en el ADR-009 y el
ADR-035.

## Intención
Que `dvc repro` reproduzca gold desde los datos crudos, rehaga solo lo que cambió y permita volver a
una versión anterior de los datos.

**No-objetivos:** reemplazar a Dagster, correr etapas en paralelo, versionar el modelo servido (eso es
MLflow) y elegir el remoto por el usuario. **Anti-objetivo:** una etapa que no se repite cuando debería.

## Decisiones
- Etapas, parámetros, generación de `dvc.yaml` e instalación: ADR-035.
- Comandos nuevos para los tres pasos que solo existían en Dagster: `make silver-duckdb` y
  `make intervals` (trazas e intervalos).
- `make repro`, `make dvc ARGS="…"`, `make dvc-yaml` y `make dvc-smoke`.
- Las tablas de dbt se guardan ordenadas: sin eso cambiaban de orden en cada corrida.

## Verificación
- Con los datos reales, cada etapa sola en una carpeta con lo que declara, comparada byte a byte.
- Un clon limpio que recibe solo las entradas y corre `dvc repro`: mismas huellas en `dvc.lock`.
- En CI, `make dvc-smoke`: DVC de verdad sobre un proyecto sintético (rehace todo, no repite nada sin
  cambios, repite solo ML al cambiar un parámetro de ML y recupera gold de la caché).
