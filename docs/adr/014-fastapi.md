# ADR-014: FastAPI + Pydantic v2 + SQLAlchemy 2 para la API
Fecha: 2026-12-13   Estado: aceptado

## Contexto
El frontend y terceros consumen datos y resultados de la capa de servicio (PLAN §8).

## Decisión
API REST en `api/` con FastAPI, modelos Pydantic v2 (mismo stack que `minetwin.config`) y
SQLAlchemy 2 contra PostGIS. El contrato OpenAPI se genera y se testea.

## Alternativas consideradas
- **Flask:** sin tipado ni OpenAPI automático.

## Consecuencias (positivas / negativas)
- (+) Contrato tipado y documentación interactiva sin esfuerzo extra.
- (−) Un servicio más que desplegar y mantener compatible con el frontend.
