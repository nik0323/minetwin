# Diseño corto: tarea 4.3, validación del modelo de bloques

Fecha: 2026-12-21. Tarea 4.3 del PLAN §10 (Fase 4) y §6 M5 (validación obligatoria, puntos 1–4 y
6; el 5 es de la SGS, Fase 5). Sin ronda de preguntas (el usuario pide avanzar "con todo"): las
decisiones son mías y van marcadas `[SUPUESTO]` donde corresponde.

## Intención
Comprobar que el modelo OK de la 4.2 reproduce los datos sin sesgo global ni local, medir su
error en validación cruzada por sondaje y justificar el vecindario de búsqueda con el QKNA.

**No-objetivos:** IK (4.4), clasificación de recursos (Fase 6), reproducción de histograma y
variograma (SGS, Fase 5). **Anti-objetivo:** una validación cruzada aleatoria por compósito
(CLAUDE.md: en datos espaciales se agrupa por sondaje).

## Decisiones
- **Referencia sin suavizar = vecino más cercano (NN):** cada bloque estimado toma la ley del
  compósito más cercano de su dominio (distancia euclidiana `[SUPUESTO]`). Es la media
  desagrupada sobre el mismo volumen que el OK; la media desagrupada por celdas de los compósitos
  se informa al lado (punto 1 del PLAN), pero no cubre el mismo volumen (lo mostró la 4.2).
- **(1) Global y (3) NN check:** por dominio, media OK, media NN y media desagrupada; diferencia
  relativa OK / NN. Aviso sobre ±5 % `[SUPUESTO]`. También se comparan las varianzas: el OK debe
  ser más suave que el NN (razón de varianzas < 1).
- **(2) Swath plots** por dominio en X, Y y Z: franjas de 50 m en planta y 10 m en cota
  `[SUPUESTO]`; en cada franja, media OK, media NN, media de los compósitos y cantidades. Franjas
  con menos de 20 bloques no se informan `[SUPUESTO]`.
- **(4) Validación cruzada dejando fuera un sondaje (LOHO)** y, más exigente, **una plataforma**
  (los sondajes en abanico desde un mismo collar se ven entre sí; `pad_groups` de la 3.2): cada
  compósito se estima por OK puntual sin los datos de su grupo, con el mismo vecindario.
  Métricas por dominio: error medio, RMSE, correlación, pendiente de la regresión del valor real
  sobre el estimado y media / varianza del error estandarizado (esperadas 0 y 1).
- **(6) QKNA:** en una muestra de bloques por dominio (2 000, con semilla `[SUPUESTO]`) se
  recalcula el OK con máximos de muestras 8, 12, 16, 24, 32 y 48 `[SUPUESTO]` y se informan la
  eficiencia y la pendiente medias y la fracción de bloques con pendiente ≥ 0.8. Sirve para ver si
  el vecindario de la 4.2 (24) está en la zona plana de la curva.
- Todo el cálculo reutiliza `minetwin.geostats.kriging.krige` (mismo núcleo validado).

## Salidas
- Gold `validation_global`, `validation_swaths`, `validation_crossval` (por compósito y
  esquema), `validation_crossval_summary` y `validation_qkna`.
- `reports/validation.md` (nombre del PLAN) con las cinco validaciones y avisos.
- Página web **"Validación"**: swath plots, dispersión estimado vs real de la validación
  cruzada y curvas del QKNA.
- `make validation` y assets Dagster.

## Pasos
1. `configs/validation.yaml` + `ValidationConfig`.
2. `minetwin.geostats.validation` (puro): NN, global, swaths, validación cruzada, QKNA; tests.
3. `validation_io` (tablas, reporte, CLI) + assets + `make validation`.
4. Página web, capturas; datos reales, `estado.md`, PR.
