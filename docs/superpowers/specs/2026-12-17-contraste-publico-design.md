# Diseño corto — Tarea 2.5: contraste con datos públicos

Fecha: 2026-12-17. Tarea 2.5 del PLAN §10 (Fase 2); fuentes acordadas con el usuario el 2026-12-16.

## Intención
Mostrar con fuentes públicas citables si el dataset se comporta como un depósito aurífero real del
tipo que sugiere la geología (Au en brechas de mármol / skarn, firma Au-As), y dejar el precio
histórico del oro listo para la economía de la Fase 6. Salida: `reports/contraste_publico.md` y el
notebook `notebooks/02_contraste_publico.ipynb` (gráfico de posición percentil).

**No-objetivos:** contraste sitio-específico (sondajes sintéticos, sin CRS), contraste de tonelaje
(no hay modelo de bloques hasta la Fase 6), GeoMin / Sentinel / DEM (módulo M13), USGS MRDS.
**Anti-objetivo:** presentar la ley de muestras como si fuera la ley de un depósito; el reporte
explica la diferencia y lo que no se puede contrastar.

## Fuentes (en `data/external/`, fuera de git; registro con URL, fecha y SHA-256)
1. **USGS OFR 2014-1074** (Berger et al., 2014), *Sediment-hosted gold deposits of the world*:
   `Appendix 2 ... DB.xlsx` (118 depósitos con `AuToGrade`, `AgToGrade`, `TotalTonnage`, `Subtype`,
   `GeochemicalIndicators`). Validación: mediana publicada 2.9 g/t Au y 5.7 Mt (n = 118).
2. **USGS Bulletin 1930** (Theodore et al., 1991), *Gold-bearing skarns*: solo PDF. La tabla de
   depósitos Au-skarn se **transcribe a mano** a `configs/external/usgs_b1930_au_skarn.csv` (con
   página de origen por fila). Validación: mediana publicada 8.6 g/t Au, 5.0 g/t Ag, 213 000 t (n = 40).
3. **Banco Mundial, Pink Sheet** mensual (`CMO-Historical-Data-Monthly.xlsx`, hoja *Monthly Prices*):
   oro y plata, USD/oz troy nominales.

## Enfoques considerados
- **Ley del proyecto que se pone en la curva** (decidido por el usuario):
  - **A (principal):** ley "tipo depósito" = media de Au de los segmentos ensayados con
    Au ≥ ley de corte, ponderada por largo y desagrupada, con leyes topadas por dominio
    (`grade_caps`). Corte `[SUPUESTO]` en `configs/contrast.yaml` (0.5 g/t, con sensibilidad a 0.3 y 1.0).
  - **B (referencia, al lado):** media desagrupada y topada por dominio, sin corte (de `eda_stats`).
- **Cómo obtener las curvas del USGS:** datos por depósito (elegido: permite el percentil exacto y
  reproducir las medianas publicadas) frente a digitalizar las curvas de las figuras (descartado:
  menos preciso y sin validación).
- **Descarga:** comando aparte (`make external`) frente a un asset que descarga dentro del pipeline
  (descartado: el pipeline dependería de la red y la CI también).

## Contenido del reporte
1. Fuentes con cita, URL, fecha de descarga y SHA-256.
2. Posición percentil de la ley A (y de B por dominio) en cada modelo: Au-skarn, sedimentario
   general, subtipos Carlin y chino. Validación: las medianas del USGS reproducidas.
3. Firma geoquímica: razón Au/Ag del proyecto frente a los depósitos del USGS que reportan Ag;
   porcentaje de depósitos sedimentarios que listan As como indicador frente al Spearman Au-As del
   proyecto (0.75).
4. Precio del oro: último valor, promedios de 1, 5 y 10 años (nominales); la serie queda en gold.
5. Qué **no** se contrasta y por qué (tonelaje, sitio, CRS).
6. Aviso "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235".

## Lo que queda al constructor (decisiones de arquitectura propuestas)
- `minetwin.io.external`: descarga y registro (`data/external/external_manifest.json`) y
  verificación de SHA-256; CLI → `make external`.
- `minetwin.geology.benchmark` (puro): percentil empírico de una ley en una distribución, ley tipo
  depósito por corte, razón Au/Ag, lectura y normalización de las tablas del USGS.
- `minetwin.economics.prices` (puro): lectura del Pink Sheet → serie mensual `gold_price_monthly`
  (gold Parquet; esquema pandera en `schemas.gold`).
- `minetwin.geology.contrast_io`: arma y escribe el reporte; `make contrast`.
- Assets Dagster `gold_price_monthly` y `public_contrast_report` (leen `data/external/`; no descargan).
- Dependencia nueva: `openpyxl` (lectura de xlsx). ADR-025: capa `data/external/` y su registro.
- Tests con fixtures sintéticos pequeños (sin red, corren en CI); test de datos reales que se omite
  si falta `data/external/` (reproduce las medianas publicadas del USGS).
