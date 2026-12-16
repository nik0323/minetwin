# Diseño — Tarea 2.4: EDA reproducible, desagrupamiento y topes por dominio

Fecha: 2026-12-15 · Escrito sin ronda de preguntas: el usuario pidió avanzar en su ausencia. Cada
decisión marcada **[decisión]** queda para su revisión.

## Intención
Estadística exploratoria reproducible de las leyes por dominio (PLAN §6 M3), con desagrupamiento y
topes, como insumo de los compósitos (Fase 3) y de la variografía (Fase 4). La lógica vive en
`src/minetwin/geostats/`; el notebook `01_eda` solo importa y grafica.

## Datos de entrada
`intervals_merged` (gold, tarea 2.2): segmentos con ensayo **y** dominio (34 390 en los datos reales).
Peso de cada segmento = su largo. Los compósitos son de la Fase 3: aquí se trabaja sobre muestras.

## Qué se calcula
1. **Estadística univariada ponderada por largo** por dominio y elemento (Au, Ag, As, Cu, Zn):
   n, metros, media, desviación, CV, mínimo, P10/P25/P50/P75/P90/P95/P99, máximo.
   Cuantiles ponderados por interpolación de la función de distribución ponderada. **[decisión]**
2. **Censurados (Au bajo DL):** se imputa `factor · DL` con `factor = 0.5` `[SUPUESTO]` (PLAN M3).
   Sensibilidad: media y CV con factor 0, 0.5 y 1 por dominio.
3. **Desagrupamiento por celdas** (Deutsch, DECLUS) sobre los puntos medios 3D, por dominio:
   - celdas con razón de anisotropía Z/XY `[SUPUESTO]` y varios orígenes desplazados (promedio);
   - peso de un segmento = largo / nº de muestras de su celda, promediado sobre los orígenes y
     reescalado a la suma de largos (así, con celdas mínimas o una sola celda, se recupera la
     ponderación por largo). **[decisión, cambiada en la implementación]**;
   - curva media desagrupada vs tamaño de celda; se elige el tamaño que **minimiza** la media
     (muestreo preferente en zonas de alta ley, como indica la auditoría). **[decisión]** Si
     ninguna celda baja la media ponderada por largo, no se desagrupa (`not_needed`); si el mínimo
     es la celda más grande, se marca `edge` (revisión final).
   - Rango de tamaños y nº de orígenes en `configs/eda.yaml` `[SUPUESTO]`.
4. **Topes por dominio y elemento:**
   - análisis de deciles de Parrish (metal por decil y por percentil del decil superior) con sus
     cuatro criterios: decil superior > 40 % del metal, decil superior > 2.3 × decil 9, percentil
     superior > 10 % del metal, percentil superior > 1.75 × el siguiente;
   - puntos de la gráfica de probabilidad log (para el notebook);
   - tope = percentil ponderado configurado por dominio (`configs/eda.yaml`, por defecto P99
     `[SUPUESTO]`), aplicado solo si Parrish indica que hace falta; si no, sin tope. **[decisión]**
   - por tope: nº de muestras topadas, % de metal removido, media y CV antes y después.
   - **Metal en riesgo (Parker)** queda pendiente: necesita la tasa de producción anual (Fase 6).
     **[decisión]**
5. **Correlaciones Spearman** entre elementos por dominio (la auditoría reporta Au–As 0.75).

## Salidas
- `data/03_gold/grade_caps.parquet`: dominio, elemento, `cap_needed`, `cap_value`, percentil,
  `n_capped`, `metal_removed_pct`, media/CV antes y después. La consumen los compósitos (Fase 3).
- `data/03_gold/eda_stats.parquet`: tabla larga de estadísticas (cruda, desagrupada, topada).
- `reports/eda.md` (fuera de git, como el reporte de calidad): tablas por dominio, curva de
  desagrupamiento, Parrish, topes, sensibilidad de censurados, correlaciones. Con el aviso
  "Ejercicio académico…".
- Assets Dagster `eda_stats`, `grade_caps`, `eda_report` (grupo gold / reports), `make eda`.
- `notebooks/01_eda.ipynb`: histogramas log, probabilidad log y curva de desagrupamiento, con
  salidas borradas antes de commitear (derivan de datos sin permiso de publicación). **[decisión]**

## Restricciones
- Funciones puras con numpy/pandas (sin scipy: no es dependencia hoy). Tipado estricto, docstrings
  con unidades. Cobertura 100 % en `src/` salvo `viz/`.
- Todo parámetro no derivado de datos en `configs/eda.yaml` con `[SUPUESTO: …]`.

## Enfoques considerados
1. **Módulos puros + tablas gold + reporte Markdown, notebook solo para gráficos** (elegido): mismo
   patrón que el reporte de calidad (1.5); los topes quedan como dato para la Fase 3.
2. Todo en el notebook: no reproducible ni testeable (contradice CLAUDE.md).
3. Topes elegidos a mano en un YAML: no reproducible si cambian los datos; se deja solo el
   percentil por dominio en config.
