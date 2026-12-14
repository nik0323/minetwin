# ADR-013: Optimización de pit con pseudoflow / max-flow
Fecha: 2026-12-13   Estado: aceptado

## Contexto
Se necesita la envolvente económica del pit a partir del modelo de bloques valorizado
(PLAN §6 M8).

## Decisión
Formular el problema de Lerchs-Grossmann como cierre de máximo peso y resolverlo con max-flow /
pseudoflow (`networkx` u OR-Tools) en `src/minetwin/economics/pit_optimization.py`, validado en
casos chicos con solución conocida.

## Alternativas consideradas
- **Software comercial (Whittle, etc.):** cerrado y con licencia.
- **Heurísticas de cono flotante:** no garantizan el óptimo.

## Consecuencias (positivas / negativas)
- (+) Óptimo garantizado y demuestra investigación operativa.
- (−) El grafo de precedencias crece rápido con el número de bloques: puede requerir reblocking.
