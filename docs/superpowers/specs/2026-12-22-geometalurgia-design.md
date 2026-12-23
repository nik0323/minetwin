# Diseño corto: tarea 6.1, recuperación paramétrica y penalidad por As

Fecha: 2026-12-22. Tarea 6.1 del PLAN §10 (Fase 6), §6 M7 y §7 (página 8). Sin ronda de preguntas:
decisiones mías, `[SUPUESTO]` donde corresponde.

## Intención
Pasar de onzas contenidas a **onzas recuperables** y poner precio al arsénico, bloque a bloque, para
que la 6.2 calcule el valor del bloque. En este depósito el As acompaña al Au (Spearman 0.77 en
los bloques): castiga justo el material más rico.

**No-objetivos:** valor del bloque, precio y costos (6.2); modelo ML de recuperación (se hace con los
demás casos de ML en la 7.1). **Anti-objetivo:** presentar como medida una recuperación supuesta: no
hay un solo ensayo metalúrgico.

## Enfoques considerados
1. **As por kriging en bloques + fórmula por bloque (elegido).** Reusa la variografía (4.1) y el
   kriging (4.2) con `as_ppm_cap`. El As queda fijo entre realizaciones.
2. As medio por dominio: más simple, pero borra la relación Au–As dentro de la brecha.
3. Cosimulación Au–As: lo correcto para la incertidumbre conjunta; cuesta otra SGS y una
   corregionalización. Queda como mejora posible.

## Decisiones
- **As en bloques:** OK con bordes duros, los mismos parámetros que el Au y variograma propio. Se
  recorta en 0. Los bloques con Au que el kriging de As no alcanza (casi todos CL y QDP) toman la
  media desagrupada del dominio `[SUPUESTO]` y quedan marcados (`as_source`).
- **Recuperación** (PLAN §6 M7): `Rec = Rec_max − k·log10(As / As_ref)`, acotada entre un mínimo y
  `Rec_max`; bajo `As_ref` no hay castigo. `calibrate_recovery` ajusta `Rec_max` y `k` a ensayos
  el día que existan.
- **Ruta** `[SUPUESTO]`: flotación y venta de un concentrado de Au. La penalidad se cobra sobre el
  concentrado: `As_conc = As_mineral × rec_As / tirada`, y por tonelada de mineral
  `tirada × tarifa × exceso sobre el umbral`. Tarifa y umbral de fuentes públicas (configs/geomet.yaml).
- **Onzas recuperables** por realización de la SGS y con el OK, sobre las leyes de corte de la 5.3,
  solo bloques clasificados. La recuperación que se informa es la del **metal** (onzas recuperadas /
  contenidas), no el promedio por tonelada, que es más optimista.
- La penalidad es aditiva por bloque: como es convexa, sumada es una cota superior de la que
  pagaría la mezcla de esos mismos bloques.

## Salidas
- Gold `arsenic_models` (variogramas del As), `block_geomet` (As, recuperación y penalidad por
  bloque), `geomet_summary` (dominio × corte, P10 / P50 / P90 / media / OK), `geomet_arsenic_bins`
  y `geomet_sensitivity` (k).
- `reports/geometalurgia.md`; `make geomet`; assets Dagster.
- Web: página **"Geometalurgia"**, capas As / recuperación / penalidad en Estimación y recuperación
  en el visor 3D.
