# ADR-008: pandera para validar DataFrames
Fecha: 2026-12-13   Estado: aceptado

## Contexto
El dataset tiene problemas de calidad documentados (reglas Q1–Q15 de la auditoría) que deben
verificarse al pasar de bronze a silver, enviando a cuarentena lo que falle (PLAN §3.1, §9.3).

## Decisión
Esquemas pandera en `src/minetwin/schemas/` para bronze, silver y gold, usados en los assets con
validación `lazy` para reportar todos los errores y separar filas a `data/quarantine/`.
Se complementa con `dbt test` en la parte SQL (ADR-004).

## Alternativas consideradas
- **Great Expectations:** potente, pero verboso y con mucha configuración para este tamaño.
- **Validaciones manuales con asserts:** sin reporte estructurado ni reutilización.

## Consecuencias (positivas / negativas)
- (+) Esquemas tipados en Python, testeables y cercanos al código.
- (−) Las reglas que cruzan tablas (p. ej. traslapes de intervalos) se programan aparte.
