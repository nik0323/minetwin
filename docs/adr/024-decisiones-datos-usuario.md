# ADR-024: Convención de dip, duplicados Q6 al azar y excepción Q14 por decisión del usuario
Fecha: 2026-12-16   Estado: aceptado

## Contexto
La auditoría y las tareas 1.3–2.4 dejaron preguntas abiertas sobre los datos (`docs/estado.md`). El
usuario las respondió el 2026-12-16: el dip positivo significa hacia abajo, no se sabe cuál muestra
de cada duplicado de campo es la original, y 08QD-565 54.44–82.29 m es brecha de mármol. ADR-020
mandaba a cuarentena las dos filas de cada par Q6 y dejaba el dip "a confirmar".

## Decisión
- **Q11:** `configs/silver.yaml: positive_dip_is_down: true`. Silver guarda `dip = −|dip|`; la
  columna `upward` sigue marcando las estaciones que venían positivas. Los crudos no se tocan.
- **Q6:** `duplicate_samples_seed`. De cada grupo de ensayos con exactamente el mismo intervalo (sin
  traslapes parciales) se conserva una muestra elegida al azar con esa semilla; las demás van a
  cuarentena con el detalle "elegida al azar". Los traslapes parciales siguen yendo todos a
  cuarentena. Con `null` se vuelve a la regla de ADR-020.
- **Q14:** `description_overrides` lista intervalos donde la descripción manda sobre `rock_type`.
- Las tres reglas son parámetros de `configs/silver.yaml` y el reporte de calidad describe la acción
  que se aplicó.

## Alternativas consideradas
- **Promediar los duplicados:** mezcla original y duplicado de QA/QC; no hay base para hacerlo.
- **Quedarse con el número de muestra menor:** sesgo sistemático sin justificación; el usuario pidió
  elegir al azar y dejarlo notificado.
- **Corregir el dip en `00_raw`:** prohibido (CLAUDE.md, PLAN §3.4).

## Consecuencias (positivas / negativas)
- (+) 0 sondajes suben sobre el collar (antes 36); 238 ensayos más en silver (33 966 → 34 204).
- (+) Decisiones reproducibles y reversibles desde la configuración.
- (−) La elección al azar cambia si cambia la semilla; los resultados de gold dependen de ella.
