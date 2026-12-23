# ADR-029: Pseudoflow propio en numba para el límite del rajo
Fecha: 2026-12-22   Estado: aceptado

## Contexto
Precisa ADR-013, que dejaba la solución en manos de `networkx` u OR-Tools. El modelo real en bloques
de 20 × 20 × 10 m tiene unos 250 mil bloques dentro de los conos del mineral, con 177 precedencias
cada uno a 45° (más de mil a 40°), y hay que resolverlo muchas veces (escenarios, sensibilidad y, en la 6.3, rajos anidados).

## Decisión
Se implementa el pseudoflow de etiqueta más alta de Hochbaum (2008) en
`src/minetwin/economics/pit_optimization.py` con numba, especializado a precedencias sin capacidad
máxima: basta guardar un flujo por bloque. Los valores son enteros, así que el resultado es exacto.
Se valida contra fuerza bruta y contra `scipy.sparse.csgraph.maximum_flow`.

## Alternativas consideradas
- **`networkx`:** Python puro; no llega a este tamaño en tiempo razonable.
- **OR-Tools:** rápido, pero suma una dependencia pesada para una sola función.
- **`scipy.maximum_flow` directo:** ya es dependencia y es rápido, pero sus capacidades son enteros
  de 32 bits: en USD el valor total no cabe y habría que redondear. Se usa como referencia.

## Consecuencias (positivas / negativas)
- (+) Exacto, sin dependencias nuevas y del orden de un segundo por rajo (cinco a 40°).
- (+) Entre rajos de igual valor entrega el más chico, que es lo que piden los rajos anidados.
- (−) Es un algoritmo delicado que hay que mantener; los tests contra dos referencias lo cubren.
