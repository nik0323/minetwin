# ADR-007: Dagster (software-defined assets) para la orquestación
Fecha: 2026-12-13   Estado: aceptado

## Contexto
El pipeline es una cadena de artefactos de datos (PLAN §9.1) que se rematerializa cuando cambian los
datos crudos o los YAML de `configs/`, con metadata y checks por paso.

## Decisión
Dagster con software-defined assets en `orchestration/`, asset checks, particiones por dominio en
estimación y simulación, y sensores sobre `data/00_raw/` y `configs/`. Los assets solo llaman
funciones de `src/minetwin/`. El despliegue local se describe en ADR-001.

## Alternativas consideradas
- **Airflow:** orientado a tareas, más pesado de operar localmente.
- **Prefect:** menos orientado a assets y linaje de datos.
- **Makefile / DVC solo:** sin UI, sin checks ni sensores.

## Consecuencias (positivas / negativas)
- (+) Encaja con el medallón; linaje visual demostrable en la UI.
- (−) Curva de aprendizaje y una dependencia pesada en la imagen de orquestación.
