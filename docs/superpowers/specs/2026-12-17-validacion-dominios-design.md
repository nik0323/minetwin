# Diseño corto: tarea 3.1, validación de dominios (contactos duros/blandos)

Fecha: 2026-12-17. Tarea 3.1 del PLAN §10 (Fase 3) y §6 M2. El usuario pidió avanzar sin ronda de
preguntas ("con todo"). Lo que sigue son decisiones mías, marcadas `[SUPUESTO]` donde corresponde.

## Intención
Antes de estimar hay que decidir **qué rocas se estiman juntas** (dominios de estimación) y **cómo
se tratan sus bordes**. En un contacto **duro** la ley cambia de golpe y el kriging no debe usar
muestras del otro lado. En uno **blando** la ley cambia gradualmente y se pueden compartir muestras
cerca del borde. La tarea deja esa decisión respaldada por datos, en un archivo de configuración
que leen las fases 3.2 a 5.

**No-objetivos:** los sólidos 3D (tarea 3.2), los compósitos (3.3) y la variografía (Fase 4).
**Anti-objetivo:** agrupar dominios "porque lo dice el plan" sin mostrar la evidencia.

## Decisiones
- **Dominios de estimación iniciales** (PLAN M2, `[SUPUESTO]` a validar):
  BX = Breccia, SK = Skarn, MB = Marble + Carbonates, QDP, CL = Coarse-clastic + Fine-clastic. El plan
  no incluye N.R: el usuario lo definió como un dominio más, así que queda como NR `[SUPUESTO]`, con
  pocas muestras y la advertencia en el reporte. Mapeo en `configs/domains.yaml`.
- **Análisis de contactos sobre los dominios litológicos (8)**, que es la escala más fina. Los
  contactos dentro de un mismo dominio de estimación justifican la agrupación (deberían ser
  blandos y de leyes parecidas); los contactos entre dominios de estimación fijan el tipo de borde.
- **Contacto:** cambio de dominio entre dos intervalos litológicos contiguos de un sondaje (sin hueco
  mayor que la tolerancia de silver). La distancia se mide **a lo largo del sondaje**, solo dentro
  del cuerpo contiguo de cada lado (se corta en el contacto siguiente).
- **Perfil:** para cada par A|B (en orden alfabético) se calcula la ley media de Au ponderada por
  largo, en clases de distancia `bin_m` hasta `max_distance_m`, con signo negativo del lado A y
  positivo del lado B. Au censurado = `factor · DL` (igual que la EDA).
- **Clasificación** `[SUPUESTO, configs/domains.yaml]` (revisada tras la revisión final): con
  `near_m` metros a cada lado del contacto ("cerca") y el resto hasta `max_distance_m` ("lejos"),
  salto = `ln(B / A)` entre las medias de cada lado (con signo) y retención = salto cerca / salto
  lejos.
  - **Duro:** retención ≥ `hard_ratio` (0.7). La ley salta en el borde (> 1 = realce junto al
    contacto).
  - **Blando:** retención entre 0 y `hard_ratio`. La ley converge hacia el contacto.
  - **Invertido:** retención negativa. Cerca del borde manda el otro lado; hay que revisarlo.
  - **Sin contraste:** ni lejos ni cerca la razón de medias llega a `min_contrast` (1.5).
  - **Anomalía de contacto:** lejos no hay contraste, pero cerca sí.
  - **Sin datos suficientes:** menos de `min_contacts` contactos o de `min_metres` m por franja.
- **Comparación de dominios:** estadística ponderada por largo de Au por dominio litológico y de
  estimación (n, metros, media, CV, cuantiles para boxplot) y puntos de probabilidad log, reusando
  `minetwin.geostats`.

## Salidas
- Tablas gold: `domain_contacts` (un contacto por fila), `contact_profiles` (par × clase de
  distancia) y `contact_classes` (par: tipo, contrastes, n y metros).
- `reports/dominios.md`: dominios de estimación, comparación de leyes, tabla de contactos con su
  clasificación y una recomendación de borde por par de dominios de estimación (duro / blando). El
  reporte lleva el aviso académico.
- Web: página **"Dominios"** con boxplots (escala log) por dominio de estimación y el perfil de
  contacto del par elegido (las dos curvas de cada lado más la banda "cerca del contacto"), con el
  mismo sistema visual del visor.
- Asset Dagster `domain_validation` (las tres tablas + el reporte) y `make domains`.

## Pasos
1. `configs/domains.yaml` + `DomainsConfig` + asignación de dominio de estimación.
2. `minetwin.geology.contacts` (puro): contactos, perfiles, clasificación; con tests.
3. Comparación de dominios + `domains_io` (tablas, reporte) + asset + `make domains`.
4. Página web "Dominios" (`minetwin.viz.domains` para las figuras) + test de humo.
5. Datos reales, `estado.md`, revisión y PR.
