# ADR-020: Silver con reglas puras en cadena y cuarentena contable
Fecha: 2026-12-14   Estado: aceptado

## Contexto
La auditoría (§2.3) lista 15 problemas de calidad (Q1–Q15) que silver debe resolver, y el DoD de
la Fase 1 exige "0 filas con violaciones fuera de cuarentena" (PLAN §10). Hay que decidir dónde
viven las reglas, qué pasa con una fila que viola varias, cómo se rastrea lo descartado y qué
hacer con los problemas que no son errores (coordenadas sospechosas, dips positivos, datos
censurados, gaps).

## Decisión
- **Reglas puras** en `minetwin.silver.rules`: cada regla de rechazo devuelve, por fila, `None` o
  el motivo en texto; las de marcado devuelven un booleano. `minetwin.silver.tables` las encadena
  y `minetwin.silver.build` solo hace E/S.
- **La primera regla que falla gana.** La fila va a `quarantine` con ese código y sale de las
  reglas siguientes. Así **cada fila de bronze termina exactamente una vez en silver o en
  cuarentena**; `load_audit` (`rows_in = rows_ok + rows_quarantined`) lo comprueba en cada
  corrida.
- **Orden por tabla:** forma (TYPE, RANGE, Q5, LENGTH, Q15) → integridad (PK, Q6) → FK contra
  collar. Collar: TYPE → Q8 (se conserva la primera copia idéntica) → PK → Q9.
- **Claves repetidas que no son copias idénticas (PK) y traslapes (Q6):** van a cuarentena *todas*
  las filas involucradas; elegir una exige información que no hay. El detalle distingue el mismo
  intervalo repetido (probable duplicado de campo de QA/QC) del traslape parcial.
- **Se marcan, no se descartan:** Q4 (`au_below_dl`, `au_dl`; el valor de laboratorio se conserva),
  Q11 (`upward`), Q12 (`coord_quality = 'suspect'`). Q7 se registra en `interval_gaps`, calculado
  sobre los intervalos con forma válida (antes de PK/Q6) para que una cuarentena no invente gaps.
- **Esquemas pandera** (`minetwin.schemas.silver`) como validación final: si fallan, es un error
  de programación, no de datos.
- `quarantine` guarda `table_name, record_key, rule, detail, load_id, source_row`; con `source_row`
  cada registro se rastrea hasta su línea en el CSV. Sin marca de tiempo, como bronze (ADR-019):
  el mismo bronze produce el mismo silver, byte a byte.

## Alternativas consideradas
- **Validar solo con pandera y filtrar con sus `failure_cases`:** no da un motivo legible por fila
  ni un orden de reglas, y mezcla "dato malo" con "error de código".
- **Registrar todas las reglas que viola cada fila:** más información, pero rompe la contabilidad
  1 fila ↔ 1 registro y complica el reporte; el primer motivo basta para corregir el origen.
- **Conservar una de las filas duplicadas o traslapadas** (p. ej. la de menor número de muestra):
  sesga las leyes sin saber cuál es la original; queda pendiente con el profesor (QA/QC).
- **dbt para silver:** dbt queda para silver → gold (ADR-004); las reglas de esta capa necesitan
  lógica de intervalos y series que es más clara y testeable en Python.

## Consecuencias (positivas / negativas)
- (+) Cada fila descartada tiene motivo, regla y línea de origen; el reporte de calidad (tarea
  1.5) sale directo de `quarantine`, `interval_gaps` y `load_audit`.
- (+) Reglas testeadas de forma aislada; agregar una es agregar un paso a la cadena.
- (−) Q6 manda a cuarentena 493 ensayos (1.4 %), casi todos pares de probables duplicados de
  campo; hasta resolverlo con el profesor no se usan en la estimación.
- (−) Una fila que viola dos reglas solo muestra la primera.
