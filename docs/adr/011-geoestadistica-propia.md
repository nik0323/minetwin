# ADR-011: Geoestadística implementada en el proyecto y validada contra librerías
Fecha: 2026-12-13   Estado: aceptado

## Contexto
El objetivo es demostrar dominio de la geoestadística (variografía, kriging, simulación), no solo
usar librerías (PLAN §1.2, M4–M5).

## Decisión
Implementación propia en `src/minetwin/geostats/` de variograma experimental, OK, SK, IK y SGS,
acelerada con numba. Cada algoritmo se valida contra **scikit-gstat**, **gstools** o **pykrige**
en el mismo caso, con tests de propiedades (p. ej. varianza de kriging ≥ 0, kriging exacto en un dato).

## Alternativas consideradas
- **Usar solo librerías:** menos código y riesgo, pero no demuestra dominio ni permite controlar
  detalles (vecindarios por octantes, back-transform de colas).

## Consecuencias (positivas / negativas)
- (+) Control total del algoritmo y material para el informe técnico.
- (−) Más código crítico; la validación cruzada contra librerías es obligatoria, no opcional.
