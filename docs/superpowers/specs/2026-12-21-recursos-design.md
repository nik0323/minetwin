# Diseño corto: tarea 5.3, clasificación de recursos y curvas tonelaje-ley con bandas

Fecha: 2026-12-21. Tarea 5.3 del PLAN §10 (Fase 5), §6 M6 y §7 (páginas 1, 3 y 7). Cierra el DoD de
la Fase 5: "P10/P50/P90 y probabilidad > ley de corte en visor y panel". Sin ronda de preguntas:
decisiones mías, `[SUPUESTO]` donde corresponde.

## Intención
Decir cuánto material hay sobre una ley de corte, con qué ley y cuántas onzas, **con qué
incertidumbre** (realizaciones SGS) y **con qué confianza geológica** (Medido, Indicado, Inferido).

**No-objetivos:** pit y economía (Fase 6): sin una envolvente económica no hay "perspectivas
razonables de extracción", así que esto es un inventario clasificado, no un recurso reportable.
**Anti-objetivo:** ajustar los umbrales hasta que aparezca material Medido.

## Decisiones
- **Densidad** por dominio en `configs/densities.yaml` (PLAN §4), todas `[SUPUESTO]`: el dataset no
  trae densidades (decisión del usuario, 2026-12-16: valores referenciales). El reporte incluye la
  sensibilidad (toneladas y onzas son proporcionales).
- **Clasificación** con los tres criterios del PLAN; un bloque debe cumplirlos todos:
  - *distancia*: media a los 3 sondajes más cercanos con compósitos del dominio, ≤ 25 m Medido,
    ≤ 50 m Indicado `[SUPUESTO]`;
  - *sondajes* usados por el OK: ≥ 3 en ambos `[SUPUESTO]`;
  - *incertidumbre SGS*: error relativo de la ley del panel al 90 % de confianza,
    `(P95 − P5) / 2 / media` entre realizaciones, ≤ ±15 % en un **panel trimestral** para Medido y en
    un **panel anual** para Indicado. Es la regla habitual (15 % al 90 % por trimestre / año; p. ej. la
    cláusula publicada en lawinsider.com/clause/resource-classification, y Parker y Dohm, FINEX
    2014, para el intervalo al 90 %).
    Paneles de 100 × 100 × 20 m y 200 × 200 × 20 m: un trimestre y un año a ~2.2 Mt/año `[SUPUESTO]`.
    El error de un bloque es la mediana de 8 grillas corridas medio panel (con una sola, qué queda
    Medido dependía del origen; revisión independiente). Medido exige cumplir también Indicado.
  - Inferido: a ≤ 50 m del sondaje más cercano `[SUPUESTO]`; más lejos, *Sin clasificar*.
  - El reporte muestra cuántos bloques pasan cada criterio por separado y la sensibilidad a la
    tolerancia (15 / 20 / 30 %), para que se vea qué limita la clasificación.
- **Curvas tonelaje-ley**: por realización, toneladas, ley media y onzas sobre cada corte, por
  dominio y categoría; bandas P10–P90 (P10 = valor bajo) y la curva del OK al lado. Las
  categorías son fijas: no cambian entre realizaciones.
- **Total**: la realización *r* del total suma la realización *r* de cada dominio. Los dominios se
  simularon por separado, así que el total supone independencia entre ellos `[SUPUESTO]`: su
  banda es más angosta que si estuvieran correlacionados.
- Soporte: bloques de 10 × 10 × 5 m; las curvas suponen que se selecciona a esa escala.

## Salidas
- Gold `block_class` (densidad, toneladas, distancias, errores de panel y categoría),
  `grade_tonnage` (PLAN §5.2: dominio × categoría × corte × realización) y
  `grade_tonnage_summary` (P10 / P50 / P90, media y OK) y `probability_tonnage` (toneladas según
  la probabilidad de superar la ley de corte).
- `reports/recursos.md`; `make resources`; assets Dagster.
- Web: página **"Recursos"** (panel con toneladas, ley y onzas P10/P50/P90; curvas con bandas;
  tabla por categoría), capa "Categoría" en Estimación y, en el visor 3D, elección de la
  propiedad de los bloques (OK, P10, P50, P90, probabilidad, categoría).

## Pasos
1. `configs/densities.yaml`, `configs/resources.yaml` y sus esquemas.
2. `minetwin.block_model.resources` (puro) con tests.
3. `resources_io` (tablas, reporte, CLI) + assets + `make resources`.
4. Web y capturas; datos reales; revisión independiente; `estado.md`; PR.
