# Diseño corto: tarea 5.2, validación de las realizaciones SGS

Fecha: 2026-12-21. Tarea 5.2 del PLAN §10 (Fase 5) y §6 M5, punto 5: "reproducción de histograma y
variograma en SGS". Sin ronda de preguntas: decisiones mías, `[SUPUESTO]` donde corresponde.

## Intención
Comprobar que las realizaciones de la 5.1 reproducen lo que la SGS promete: la distribución de
los datos (en normal scores, N(0, 1); en ley, la distribución desagrupada) y el variograma de
normal scores modelado en la 4.1.

## Decisiones
- **Soporte de nodo y espacio gaussiano**, como es estándar: el promedio a bloque reduce la
  varianza (efecto de soporte) y no sirve para validar la reproducción. La 5.1 guarda bloques, así
  que la validación vuelve a simular **10 realizaciones** `[SUPUESTO]` por dominio a nivel de nodo
  con el mismo código y preparación (`prepare_domain`, `simulate`), con semilla propia.
- **Histograma:** por realización, media, varianza y P10 / P50 / P90 de los normal scores de todos
  los nodos (esperados 0, 1, −1.28, 0, 1.28) y de las leyes transformadas, frente a la
  distribución desagrupada de los compósitos. Aviso si |media| > 0.1 o la varianza sale de
  0.8–1.2 `[SUPUESTO]`.
- **Variograma:** en una muestra de 20 000 nodos por dominio `[SUPUESTO]` (los pares de 1.9 M de
  nodos no caben), variogramas experimentales en las direcciones de la 4.1 (mayor, menor,
  vertical; mismas clases y tolerancias de `configs/variography.yaml`), por realización. Se
  informa la media y el rango P10–P90 entre realizaciones frente al modelo y al experimental de
  los datos. Error de reproducción: media ponderada por pares de |γ_sim − γ_modelo| / meseta;
  aviso sobre 0.15 `[SUPUESTO]`.
- Lógica en `minetwin.geostats.sgs_validation` (pura) y `sgs_validation_io`; reutiliza
  `experimental_variogram`, `direction_mask` y `variogram_value` de la 4.1.

## Salidas
- Gold `sgs_validation_histogram`, `sgs_validation_variogram`, `sgs_validation_summary`.
- `reports/sgs_validation.md`; página web **"Simulación"** (reproducción del variograma por
  dirección con banda entre realizaciones y cuantiles simulados frente a los de los datos).
- `make sgs-validation` y assets Dagster.
