# ADR-009: DVC para versionar datos y modelos
Fecha: 2026-12-13   Estado: aceptado

## Contexto
`data/` no se versiona en git y el dataset es confidencial (PLAN §3.4), pero los resultados gold
deben ser reproducibles (PLAN §9.2).

## Decisión
DVC rastrea `data/` hacia un remoto **privado** (local o Google Drive). `dvc.yaml` refleja las
etapas pesadas y `dvc repro` reproduce los resultados gold.

## Alternativas consideradas
- **git-lfs:** los datos quedarían en el hosting del repo (problema de confidencialidad) y sin
  noción de pipeline.

## Consecuencias (positivas / negativas)
- (+) Versionado de datos sin exponerlos; reproducibilidad por hash.
- (−) Solapamiento parcial con Dagster en la definición de etapas: Dagster orquesta, DVC versiona.
