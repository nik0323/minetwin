# PLAN MAESTRO — Plataforma de Data Science Minera (nombre de trabajo: `minetwin`)

> Documento base del proyecto. Con Claude Code no se lee completo: ver §0.
> Autor del proyecto: Nicolás Santana (Ing. Civil Geológica, UOH). Versión 1.0 — 2026-12-12.
> Convención: todo lo que no viene de un dato real se marca `[SUPUESTO: justificación]`.

---

## 0. Cómo usar este documento con Claude Code

1. `docs/estado.md` es la fuente de verdad de **dónde estamos**: fase activa, tarea activa y pendientes.
2. Copia el zip del dataset en `data/00_raw/` (no se versiona en git; ver §3.4).
3. Trabaja **una fase a la vez** (§10). Al inicio de cada sesión dile a Claude Code:
   *"Lee CLAUDE.md y docs/estado.md. Del plan, lee solo la fase activa y las secciones que cite. Escribe tests primero. No avances a la siguiente tarea sin que pasen `make check`."*
4. Al cerrar una tarea se actualiza `docs/estado.md` (tarea siguiente, hechos, pendientes).
5. Cada decisión de arquitectura nueva se registra como ADR en `docs/adr/` (§11).
6. Cada fase termina con: tests verdes, CI verde, README de la fase actualizado y un tag git `v0.N`.

---

## 1. Visión y objetivo

### 1.1 Qué es
Una plataforma web que reproduce el flujo de trabajo de datos de un proyecto minero aurífero real,
de la base de sondajes a la decisión económica, con cálculo propio, trazabilidad completa, dashboards
y visualización 3D. Columna vertebral: **base de sondajes real** (dataset del curso de evaluación de
recursos). Módulos complementarios con datos públicos (teledetección, planta, precios).

### 1.2 Para qué (criterio de éxito)
- Demostrar en un solo repo las competencias de **ingeniero de datos** (ingesta, modelado, calidad,
  orquestación, SQL, almacenamiento) y **científico de datos** (EDA, geoestadística, ML, incertidumbre,
  MLOps, comunicación) aplicadas a minería.
- Un evaluador técnico debe poder: abrir el link público, ver el visor 3D y el panel ejecutivo en < 2 min,
  y clonar el repo y levantarlo con `make up` en < 10 min.

### 1.3 Objetivos / No-objetivos / Anti-objetivos
| Tipo | Contenido |
|---|---|
| Objetivos | Pipeline reproducible de punta a punta; estimación de recursos con validación; modelos ML con tracking; cuantificación de incertidumbre propagada hasta el VAN; visor 3D web; despliegue público |
| No-objetivos (v1) | Reemplazar software comercial (Leapfrog, Vulcan, Datamine); plan minero de largo plazo detallado; tiempo real verdadero |
| Anti-objetivos (fracaso aunque "funcione") | Notebooks sueltos sin pipeline; validación cruzada aleatoria en datos espaciales (fuga espacial); números sin unidades; publicar datos del curso sin permiso; declarar los recursos "JORC/NI 43-101 compliant" |

---

## 2. Auditoría del dataset recibido (hecha el 2026-12-12)

Movida a **`data/auditoria_dataset.md`** (no versionado en git). Contiene: 2.1 inventario, 2.2 hallazgo
principal (depósito Au-Ag-As, no Cu), 2.3 reglas de calidad Q1–Q15, 2.4 pendientes con el profesor
(seguimiento en `docs/estado.md`) y 2.5 contraste con datos públicos. Las referencias "§2.x" y "Q1–Q15"
de este plan apuntan a ese archivo.

---

## 3. Arquitectura

### 3.1 Vista general
```
           ┌──────────── Fuentes ─────────────┐
           │ CSV sondajes (curso) │ APIs públicas│
           │ Sentinel/DEM │ Kaggle planta │ BCCh│
           └──────────────┬───────────────────┘
                          ▼
  [Ingesta] ──► BRONZE (Parquet inmutable, tal cual llegó + metadata de carga)
                          ▼  validación (pandera) + limpieza + reglas Q1–Q15
                SILVER (Parquet tipado + DuckDB; tablas relacionales limpias, cuarentena)
                          ▼  transformaciones de dominio (desurvey, compósitos, dominios)
                GOLD (tablas analíticas: compósitos 3D, modelo de bloques, KPIs)
                          ▼
   ┌──────────────┬───────────────┬────────────────┐
   │ Núcleo de    │ ML + MLflow   │ Economía y     │
   │ geoestadística│ (geomet, planta,│ optimización  │
   │ (paquete py) │ mantención)    │ (pit, ley corte)│
   └──────┬───────┴──────┬────────┴───────┬────────┘
          ▼              ▼                ▼
        PostgreSQL + PostGIS (capa de servicio)  ◄── FastAPI (REST) ──► Frontend (Streamlit v1 / React v2)
                                                                      └── Visor 3D (PyVista/vtk.js)
  Orquestación: Dagster (assets)   Versionado datos: DVC   Tracking: MLflow   CI: GitHub Actions
```

### 3.2 Decisiones técnicas (cada una con su ADR)
| Área | Decisión | Por qué | Alternativa descartada |
|---|---|---|---|
| Lenguaje | Python 3.12, tipado con `mypy --strict` en `src/` | stack del autor; ecosistema geo/ML | — |
| Gestión de entorno | `uv` + `pyproject.toml` | rápido, lockfile reproducible | conda (lento), poetry |
| Almacenamiento analítico | **Parquet + DuckDB** (bronze/silver/gold) | columnar, SQL rápido local, cero servidor, ideal para portafolio | Spark (sobredimensionado) |
| Transformaciones SQL | **dbt-duckdb** para silver→gold tabulares | muestra SQL/modelado de datos con tests y linaje | SQL suelto |
| Capa de servicio | **PostgreSQL 16 + PostGIS** | consultas espaciales, estándar industria, lo consume la API | SQLite |
| Arreglos 3D (modelo de bloques, simulaciones) | **xarray + Zarr** (dims `x,y,z,realization`) y tabla Parquet `(i,j,k)` para SQL | N realizaciones × 10⁶ bloques no caben bien en tablas | NetCDF (peor en escritura paralela) |
| Orquestación | **Dagster** (software-defined assets) | encaja con medallón, linaje visual, UI demostrable | Airflow (pesado), Prefect (menos orientado a assets) |
| Validación de datos | **pandera** (esquemas DataFrame) + tests dbt | validación tipada en Python | Great Expectations (verboso) |
| Versionado de datos/modelos | **DVC** (remoto local o Google Drive) | datos fuera de git, reproducibilidad | git-lfs |
| Experimentos ML | **MLflow** (tracking + model registry) | estándar | W&B (SaaS) |
| Drift / monitoreo | **Evidently** | reportes HTML de drift para el módulo planta | — |
| Geoestadística | Implementación propia de variograma, OK, IK, SGS (numba) + validación contra **gstools/scikit-gstat/pykrige** | demostrar dominio, no solo usar librerías | solo librerías |
| ML | scikit-learn, LightGBM, (PyTorch solo si el módulo lo justifica) | — | — |
| Optimización de pit | Pseudoflow/max-flow (Lerchs-Grossmann equivalente) con `networkx`/OR-Tools; validar en casos chicos | competencia de investigación operativa | — |
| API | **FastAPI** + Pydantic v2 + SQLAlchemy 2 | tipado, OpenAPI automático | Flask |
| Frontend v1 | **Streamlit** multipágina + `stpyvista` (3D) + Plotly | rápido, el autor lo domina | — |
| Frontend v2 (Fase 9) | Next.js + TypeScript + deck.gl / vtk.js / three.js consumiendo la API | look profesional, separa front/back | Dash |
| Contenedores | Docker + docker compose (servicios: db, api, web, dagster, mlflow) | `make up` reproducible | — |
| CI/CD | GitHub Actions: ruff, mypy, pytest (+cobertura), dbt test, build de imágenes | — | — |
| Calidad de código | ruff (lint+format), pre-commit, conventional commits | — | black+flake8 |
| Documentación | MkDocs Material + mkdocstrings; informe técnico en LaTeX en `docs/latex/` | — | Sphinx |
| Despliegue demo | Render / Fly.io / Hugging Face Spaces (front) + Postgres gestionado (Neon/Supabase) | gratis o barato | AWS completo (costo) |

### 3.3 Convenciones de unidades y sistema de referencia
- Coordenadas internas: metros, sistema cartesiano `X` (Este), `Y` (Norte), `Z` (elevación msnm).
- Leyes en BD: unidades de laboratorio originales (`au_ppb`, `ag_ppm`…). Columnas derivadas en unidades
  de ingeniería: `au_gpt` (g/t) = au_ppb / 1000.
- Ángulos: azimut 0–360° desde el Norte, horario; dip en grados, **negativo hacia abajo**.
- Densidad t/m³; tonelaje t; metal en oz troy (1 oz = 31.1035 g); dinero en USD.
- Toda tabla tiene en su docstring/dbt `schema.yml` la unidad de cada columna.

### 3.4 Política de datos y confidencialidad
- `data/` está en `.gitignore`. DVC rastrea `data/` hacia un remoto **privado**.
- `data/00_raw/` es inmutable (solo lectura; un test verifica hashes SHA-256 registrados en `data/raw_manifest.json`).
- Si no hay permiso de publicación: pipeline `anonymize` → `data/public/` con transformaciones
  documentadas (traslación + rotación de coordenadas, factor de escala de leyes, renombre de sondajes).
  La demo pública usa solo `data/public/`. El factor y la rotación viven en `.env` (no versionado).

---

## 4. Estructura del repositorio
```
minetwin/
├── CLAUDE.md                     # instrucciones permanentes para Claude Code
├── mkdocs.yml                    # config de MkDocs (en la raíz; docs_dir: docs)
├── README.md                     # pitch + GIF del visor 3D + quickstart
├── pyproject.toml / uv.lock
├── Makefile                      # up, down, check, test, lint, pipeline, docs, anonymize
├── docker-compose.yml
├── .env.example
├── .pre-commit-config.yaml
├── .github/workflows/ci.yml
├── dvc.yaml / .dvc/
├── configs/
│   ├── project.yaml              # parámetros globales (CRS, unidades, semillas)
│   ├── domains.yaml              # dominios de estimación y su agrupación
│   ├── densities.yaml            # densidades [SUPUESTO] por dominio
│   ├── estimation.yaml           # parámetros de kriging/SGS por dominio
│   ├── block_model.yaml          # origen, tamaño de bloque, extensión, rotación
│   └── economics.yaml            # precio Au, costos, recuperación, tasa de descuento
├── data/                         # NO versionado en git (DVC)
│   ├── 00_raw/  01_bronze/  02_silver/  03_gold/  04_models/  quarantine/  public/
│   ├── raw_manifest.json
│   └── auditoria_dataset.md      # auditoría del dataset (ex §2)
├── src/minetwin/
│   ├── __init__.py
│   ├── config.py                 # carga YAML → modelos Pydantic
│   ├── io/                       # lectores robustos (separador, encoding, ancho fijo)
│   ├── schemas/                  # esquemas pandera bronze/silver/gold
│   ├── drillholes/
│   │   ├── desurvey.py           # curvatura mínima, tangente balanceada
│   │   ├── intervals.py          # validación traslapes/gaps, merge de tablas de intervalos
│   │   ├── compositing.py        # compósitos por largo / por dominio / por banco
│   │   └── qaqc.py
│   ├── geology/
│   │   ├── domains.py            # mapeo litología→dominio, contactos
│   │   └── implicit.py           # modelamiento implícito (RBF / indicadores) de sólidos de dominio
│   ├── geostats/
│   │   ├── declustering.py       # celdas, polígonos
│   │   ├── capping.py            # topes: probabilidad log, CV, análisis de metal en riesgo
│   │   ├── transforms.py         # normal score (con back-transform y colas)
│   │   ├── variography.py        # experimental 3D direccional, mapas de variograma, ajuste
│   │   ├── kriging.py            # OK, SK, IK (numba)
│   │   ├── simulation.py         # SGS / SIS multi-realización
│   │   ├── neighborhood.py       # búsqueda por octantes, KD-tree
│   │   └── validation.py         # swath plots, NN check, cross-validation espacial, QKNA
│   ├── block_model/
│   │   ├── grid.py               # definición regular (dataclass) + índices i,j,k
│   │   ├── model.py              # xarray Dataset + export Parquet/VTK
│   │   ├── classification.py     # categoría por distancia/nº sondajes/varianza
│   │   └── reporting.py          # curvas tonelaje-ley, tablas de recursos
│   ├── geomet/                   # modelos de recuperación (As como penalidad)
│   ├── economics/
│   │   ├── block_value.py
│   │   ├── pit_optimization.py   # pseudoflow / LG
│   │   ├── cutoff.py             # ley de corte, Lane (opcional)
│   │   └── npv.py                # VAN con incertidumbre (realizaciones × precio)
│   ├── ml/
│   │   ├── features.py
│   │   ├── spatial_cv.py         # GroupKFold por sondaje / bloques espaciales
│   │   ├── train.py  evaluate.py  registry.py
│   ├── plant/                    # soft sensor (dataset Kaggle) + monitoreo drift
│   ├── maintenance/              # RUL / anomalías (sintético o C-MAPSS)
│   ├── geotech/                  # serie de desplazamientos de talud, inversa de velocidad
│   ├── exploration/              # índices espectrales Sentinel-2, prospectividad
│   ├── viz/                      # funciones de gráficos reutilizables (plotly, pyvista)
│   └── utils/                    # logging estructurado, timers, semillas
├── dbt/                          # proyecto dbt-duckdb (silver→gold tabular + tests)
├── orchestration/                # definiciones Dagster (assets, jobs, schedules, sensors)
├── api/                          # FastAPI (routers, deps, schemas)
├── web/                          # Streamlit (v1) — páginas por módulo
├── frontend/                     # Next.js (v2, Fase 9)
├── notebooks/                    # SOLO exploración; numerados; nada de lógica de producción
├── tests/
│   ├── unit/  integration/  property/  fixtures/
├── reports/                      # salidas generadas (md/html/png), no editadas a mano
└── docs/
    ├── PLAN_MAESTRO.md  estado.md  adr/  methodology/  latex/
```
Regla: **la lógica vive en `src/minetwin/`**. Notebooks, Dagster, API y web solo importan y orquestan.

---

## 5. Modelo de datos

### 5.1 Capa silver (relacional, DuckDB y luego PostgreSQL)
```sql
CREATE TABLE collar (
  hole_id        TEXT PRIMARY KEY,
  x              DOUBLE NOT NULL,        -- m, grilla local
  y              DOUBLE NOT NULL,
  z              DOUBLE NOT NULL,        -- msnm
  campaign       SMALLINT,               -- derivado del prefijo (2005..2008)
  hole_type      TEXT,                   -- QD, QDR, QPD (significado a confirmar)
  max_depth      DOUBLE,
  coord_quality  TEXT CHECK (coord_quality IN ('ok','suspect')),
  source_file    TEXT, load_id TEXT
);

CREATE TABLE survey (
  hole_id  TEXT REFERENCES collar, depth DOUBLE CHECK (depth >= 0),
  azimuth  DOUBLE CHECK (azimuth BETWEEN 0 AND 360),
  dip      DOUBLE CHECK (dip BETWEEN -90 AND 90),
  PRIMARY KEY (hole_id, depth)
);

CREATE TABLE assay (
  sample_id   TEXT PRIMARY KEY,
  hole_id     TEXT REFERENCES collar,
  depth_from  DOUBLE, depth_to DOUBLE, CHECK (depth_to > depth_from),
  au_ppb DOUBLE, au_below_dl BOOLEAN, au_dl DOUBLE,
  ag_ppm DOUBLE, as_ppm DOUBLE, cu_ppm DOUBLE, zn_ppm DOUBLE,   -- NULL si -99
  load_id TEXT
);

CREATE TABLE lithology (
  hole_id TEXT REFERENCES collar, depth_from DOUBLE, depth_to DOUBLE,
  rock_type TEXT, description TEXT, rock_code SMALLINT,
  domain TEXT, domain_group TEXT,
  PRIMARY KEY (hole_id, depth_from)
);

CREATE TABLE domain_mapping (rock_type TEXT PRIMARY KEY, description TEXT, domain TEXT, domain_group TEXT);
CREATE TABLE quarantine (table_name TEXT, record_key TEXT, rule TEXT, detail TEXT, load_id TEXT, ts TIMESTAMP);
CREATE TABLE load_audit (load_id TEXT PRIMARY KEY, file TEXT, sha256 TEXT, rows_in INT, rows_ok INT, rows_quarantined INT, ts TIMESTAMP);
```

### 5.2 Capa gold
| Tabla / artefacto | Granularidad | Columnas clave |
|---|---|---|
| `drillhole_traces` | punto de survey desurveyado | hole_id, depth, x, y, z |
| `intervals_merged` | intervalo común assay∩litología | hole_id, from, to, x_mid, y_mid, z_mid, leyes, domain |
| `composites_{L}m` | compósito de L m por dominio | + n_samples, length_coverage, was_capped |
| `variogram_models` | dominio × variable | tipo, nugget, estructuras (sill, rangos, ángulos) en JSON |
| `block_model.zarr` | bloque × realización | au_ok, au_ok_var, au_sgs[r], domain, density, class, recovery, value |
| `block_model` (Parquet/PostGIS) | bloque (E-type + estadísticos) | i,j,k,x,y,z, au_ok, p10, p50, p90, prob_above_cutoff, class |
| `grade_tonnage` | ley de corte × realización | cutoff, tonnes, grade, oz |
| `pit_shells` | factor de ingreso × realización | revenue_factor, tonnes, oz, npv |
| `kpi_snapshot` | corrida del pipeline | run_id, KPIs del panel ejecutivo |

### 5.3 PostGIS (servicio)
Geometrías `POINTZ` para collars y compósitos, `LINESTRINGZ` para trazas, índices GiST. El modelo de bloques
se sirve como tabla con índice B-tree en `(k, j, i)` y vistas filtradas por banco para la API.

---

## 6. Metodología técnica por módulo (qué debe calcularse y cómo validarlo)

### M1. Base de sondajes y QA/QC
- Desurvey por **curvatura mínima** (fórmula con factor de razón RF = (2/β)·tan(β/2)); test contra un caso
  analítico (sondaje recto inclinado) y contra un ejemplo publicado.
- Merge de tablas de intervalos (assay ∪ litología) con división en contactos.
- Reporte QA/QC: % muestras bajo DL por campaña, histograma de largos, gaps/traslapes, sondajes sospechosos.
  Si no hay estándares/blancos: el reporte lo declara explícitamente como limitación.

### M2. Geología y dominios
- Dominios de estimación iniciales `[SUPUESTO, a revisar con EDA]`: **BX** (Breccia + Marble Breccia),
  **SK** (Skarn), **MB** (Marble + Carbonates), **QDP**, **CL** (clásticos). Validar con boxplots, curvas
  de probabilidad y análisis de contactos (perfil de ley vs distancia al contacto: duro vs blando).
- Modelamiento implícito: interpolación RBF de distancia con signo por dominio → sólidos (marching cubes
  con `skimage`/PyVista). Alternativa: kriging de indicadores de dominio.

### M3. EDA y preparación
- Estadística univariada ponderada por largo y **desagrupada** (declustering por celdas, elegir tamaño
  que minimiza la media).
- Compósitos (largo por defecto 2 m = moda del muestreo; evaluar 4–6 m `[SUPUESTO]`).
- Topes de ley: probabilidad log, análisis de deciles (Parrish), metal en riesgo. Documentar por dominio.
- Tratamiento de censurados: DL/2 + análisis de sensibilidad.

### M4. Variografía
- Mapas de variograma, variogramas experimentales en 3 direcciones principales, ajuste (esférico/exponencial,
  anidado) con mínimos cuadrados ponderados y revisión manual; variograma de normal scores para SGS.
- Salida serializada en `variogram_models` + figura por dominio.

### M5. Estimación y simulación
- Modelo de bloques regular `[SUPUESTO: 10×10×5 m; ajustar según espaciamiento de sondajes]`.
- OK con búsqueda por octantes, discretización 3×3×2. IK (≥ 7 cortes) para distribución local.
- SGS: ≥ 50 realizaciones `[SUPUESTO: 100 si el cómputo lo permite]`, cambio de soporte por promedio a bloque.
- Validación obligatoria: (1) global (media OK vs desagrupada), (2) swath plots X/Y/Z, (3) NN check,
  (4) validación cruzada **leave-one-hole-out**, (5) reproducción de histograma y variograma en SGS,
  (6) QKNA (pendiente de regresión, eficiencia de kriging) para justificar el vecindario.

### M6. Clasificación y reporte de recursos
- Categorías tipo Medido/Indicado/Inferido por distancia promedio, nº de sondajes y varianza/incertidumbre de SGS.
  Etiqueta obligatoria en UI: *"Ejercicio académico, no es un reporte conforme a JORC/NI 43-101/CH20235"*.
- Curvas tonelaje-ley con bandas P10–P90 de las realizaciones.

### M7. Geometalurgia
- Sin ensayos metalúrgicos reales → modelo de recuperación **paramétrico** documentado:
  `[SUPUESTO: Rec_Au = Rec_max − k·log10(As_ppm/As_ref), acotado; parámetros calibrables]` +
  modelo ML de demostración sobre datos sintéticos coherentes. El código queda listo para reentrenarse con datos reales.
- Penalidad por As en el valor del bloque.

### M8. Economía y optimización
- Valor de bloque: ingreso (oz × precio × Rec) − costo mina − costo planta − penalidades.
- Pit final por pseudoflow; pit anidados por factor de ingreso; ley de corte marginal.
- **Propagación de incertidumbre**: (realizaciones SGS × escenarios de precio) → distribución del VAN y de las oz.
  Este es el diferenciador del proyecto: mostrarlo en el panel ejecutivo.
- Parámetros económicos en `configs/economics.yaml`, todos `[SUPUESTO]` con su fuente (Cochilco, benchmarks públicos).

### M9. ML aplicado (spatial-aware)
- Caso 1 — **Predicción de Au a partir de multielemento + litología** (útil cuando Au falta o para relogging):
  LightGBM, CV con `GroupKFold` por sondaje y por bloques espaciales; comparar contra kriging. Interpretación SHAP.
- Caso 2 — **Clasificación de dominio** desde geoquímica (control de logueo; detectar errores de mapeo).
- Caso 3 — **Detección de anomalías** en assays (Isolation Forest) como herramienta de QA/QC.
- Regla de oro: nunca CV aleatorio en datos espaciales; reportar la diferencia entre CV aleatorio y espacial
  como evidencia de fuga.

### M10. Planta (dataset público Kaggle "Quality Prediction in a Mining Process")
- Ojo: es flotación inversa de **mineral de hierro** (predice % sílice en el concentrado). Se presenta como
  módulo de proceso independiente, demostrando series de tiempo industriales.
- Resampling horario, lags, ventanas; soft sensor (LightGBM, opcional LSTM); split temporal; Evidently para drift;
  simulación de "streaming" con replay del dataset a la API.

### M11. Mantenimiento predictivo (Fase tardía)
- NASA C-MAPSS (turbofan) como sustituto de RUL o datos sintéticos de flota de camiones con física simple.
  Etiquetar como sustituto.

### M12. Geotecnia (Fase tardía)
- Serie sintética de desplazamientos de radar de talud con fases regresiva/progresiva; método de la inversa
  de la velocidad (Fukuzono) para pronosticar falla; umbrales de alerta. Conecta con la experiencia en SAT/quebradas.

### M13. Exploración regional (datos públicos chilenos)
- Distrito aurífero chileno real elegido por el autor. Sentinel-2: índices de óxidos de hierro y arcillas
  (razones de bandas), PCA dirigida (Crósta); capas GeoMin (geología, geoquímica de sedimentos);
  modelo de prospectividad (pesos de evidencia o RF) con validación espacial.

---

## 7. Plataforma: páginas y experiencia de usuario

| Página | Contenido | Componentes |
|---|---|---|
| 1. Panel ejecutivo | Recursos por categoría, oz contenidas (P10/P50/P90), VAN distribución, precio Au actual, alertas (planta, talud) | KPI cards, histograma VAN, fan chart |
| 2. Base de sondajes | Mapa en planta, tabla filtrable, log gráfico por sondaje (litología + leyes), reporte QA/QC | Plotly, AgGrid |
| 3. Visor 3D | Trazas coloreadas por ley, sólidos de dominio, modelo de bloques filtrable (ley, categoría, prob. > ley de corte), pit shell, cortes por sección | PyVista/stpyvista (v1), vtk.js/deck.gl (v2) |
| 4. EDA | Histogramas, prob. log, boxplots por dominio, correlaciones, declustering, topes | Plotly |
| 5. Variografía | Variogramas interactivos con modelo ajustado; mapas de variograma | Plotly + sliders |
| 6. Estimación | Secciones/plantas del modelo, swath plots, validación cruzada, realizaciones SGS animadas | — |
| 7. Recursos y economía | Curva tonelaje-ley con bandas, sensibilidad a precio y ley de corte, pits anidados | sliders de precio/costo |
| 8. Geometalurgia | Recuperación por bloque, efecto As | — |
| 9. ML Lab | Experimentos MLflow, comparación kriging vs ML, SHAP | — |
| 10. Planta | Soft sensor en replay, drift | — |
| 11. Geotecnia / Mantención | Series y alertas | — |
| 12. Metodología | Documentación, supuestos, ADRs, linaje (link a Dagster) | MkDocs embebido |

Diseño: tema oscuro sobrio, paleta consistente (un color por dominio, escala secuencial perceptual para leyes,
p. ej. `viridis`/`cividis`), unidades en todos los ejes, texto en español con nombres técnicos en inglés cuando corresponda.

---

## 8. API (FastAPI) — contrato inicial
```
GET  /health
GET  /drillholes                      ?bbox=&campaign=&domain=
GET  /drillholes/{hole_id}            collar + survey + intervalos
GET  /drillholes/{hole_id}/trace
GET  /composites                      ?domain=&min_au=
GET  /variograms/{domain}/{variable}
GET  /block-model/summary
GET  /block-model/bench/{z}           ?field=au_ok|p50|prob_above&cutoff=
GET  /block-model/section             ?axis=x|y&value=&field=
GET  /resources                       ?cutoff=&class=
GET  /economics/npv-distribution      ?price=&scenario=
POST /economics/run                   (parámetros) → job_id (async, ejecuta pipeline de economía)
GET  /ml/models                        modelos registrados en MLflow
POST /ml/predict/au                    features → predicción + intervalo
GET  /plant/stream                     (SSE) replay de la planta
```
Paginación, esquemas Pydantic, errores RFC 7807, tests con `httpx.AsyncClient`.

---

## 9. MLOps y calidad

### 9.1 Pipeline (Dagster assets)
`raw_files → bronze_* → silver_* (validación pandera, cuarentena) → dbt silver→gold → traces → composites →
declustered_stats → variograms → block_grid → ok_estimate → sgs_realizations → validation_report →
classification → geomet → block_values → pit_shells → npv_distribution → kpi_snapshot → load_postgis`
- Cada asset tiene metadata (filas, hash, tiempo) y checks (asset checks de Dagster).
- Particiones por dominio en estimación/simulación (paralelizable).
- Sensor: si cambia `data/00_raw/` o un YAML de `configs/`, se rematerializa lo aguas abajo.

### 9.2 Reproducibilidad
- Semillas globales en `configs/project.yaml`; cada realización SGS con semilla derivada.
- `dvc.yaml` refleja las etapas pesadas; `dvc repro` debe reproducir los resultados gold.
- Cada corrida registra en MLflow: parámetros (YAML aplanado), métricas, artefactos (figuras, reportes).

### 9.3 Testing
| Tipo | Ejemplos |
|---|---|
| Unitarios | desurvey vertical/inclinado, compósitos conservan metal (Σ ley·largo), kriging exacto en un dato, SK con media conocida, normal score ida-vuelta |
| Propiedades (hypothesis) | compósitos nunca cruzan contacto de dominio; varianza de kriging ≥ 0; tonelaje monótono decreciente con ley de corte |
| Integración | pipeline completo sobre fixture reducido (5 sondajes) en < 60 s |
| Regresión numérica | resultados gold de referencia con tolerancia |
| Validación cruzada de librerías | variograma propio vs scikit-gstat; OK propio vs pykrige/gstools en el mismo caso |
| API | contrato OpenAPI + respuestas |
| Datos | pandera + `dbt test` (unique, not_null, relationships, rangos) |
Cobertura objetivo: ≥ 85 % en `src/minetwin/` (excluye viz).

### 9.4 CI (GitHub Actions)
`lint (ruff) → typecheck (mypy) → unit+property tests → integration (fixture) → dbt build en fixture → build docker`.
Badge en README. Release con tag dispara build de imágenes y deploy de la demo.

### 9.5 Observabilidad
Logging estructurado (`structlog`, JSON), métricas de tiempo por asset, reporte de drift de planta (Evidently)
servido en la web.

---

## 10. Hoja de ruta por fases (con criterios de término)

> Estimación con ~4–5 h/día. Cada fase cierra con tag `v0.N`, demo actualizada y post corto para LinkedIn (opcional).

### Fase 0 — Fundaciones (3–4 días)
- 0.1 Repo, `uv`, estructura §4, `Makefile`, pre-commit, ruff, mypy, pytest, CI mínimo.
- 0.2 `config.py` con Pydantic leyendo `configs/*.yaml`; logging; semillas.
- 0.3 docker compose con Postgres+PostGIS, MLflow, Dagster (servicios vacíos que levantan).
- 0.4 MkDocs con este plan y plantilla ADR; ADR-001..00N de §3.2.
- **DoD:** `make up` levanta todo; `make check` verde en CI; README con quickstart.

### Fase 1 — Ingesta y capa bronze/silver (5–7 días)
- 1.1 `raw_manifest.json` con SHA-256; test de inmutabilidad.
- 1.2 Lectores robustos (separador, strip, `-99`→NULL); bronze en Parquet con `load_id`.
- 1.3 Esquemas pandera silver; reglas Q1–Q15 implementadas como funciones puras testeadas; tabla `quarantine`.
- 1.4 `domain_mapping.csv` largo (resolver Q10, Q14).
- 1.5 Reporte automático de calidad `reports/data_quality.md` (reproduce y amplía §2.3 de `data/auditoria_dataset.md`).
- 1.6 Assets Dagster de la fase.
- **DoD:** silver cargado en DuckDB; 0 filas con violaciones fuera de cuarentena; reporte generado por el pipeline.

### Fase 2 — Sondajes en 3D + EDA + contraste público (6–8 días)
- 2.1 Desurvey (curvatura mínima) + tests; `drillhole_traces`.
- 2.2 Merge de intervalos y coordenadas de puntos medios.
- 2.3 dbt-duckdb: modelos gold tabulares con tests.
- 2.4 EDA reproducible (módulo + notebook 01); declustering; topes por dominio.
- 2.5 Contraste con datos públicos (§2.5 de `data/auditoria_dataset.md`) → `reports/contraste_publico.md`.
- 2.6 **Primer visor 3D** (Streamlit + stpyvista): trazas coloreadas por Au, filtros. Primera demo pública (datos anonimizados si aplica).
- **DoD:** se ven los sondajes en 3D en la web; EDA y contraste documentados.

### Fase 3 — Dominios y compósitos (4–6 días)
- 3.1 Validación de dominios (contactos duros/blandos).
- 3.2 Modelamiento implícito de sólidos; export VTK; capa en visor.
- 3.3 Compósitos por dominio; test de conservación de metal.
- **DoD:** sólidos de dominio visibles en 3D; compósitos gold con tests.

### Fase 4 — Geoestadística núcleo (8–12 días)
- 4.1 Variografía propia + validación contra scikit-gstat; página de variografía.
- 4.2 Grilla de bloques; OK y SK (numba); validación contra pykrige/gstools.
- 4.3 Validación del modelo (global, swaths, NN, LOHO, QKNA) → `reports/validation.md`.
- 4.4 IK.
- **DoD:** modelo de bloques OK validado y visible (plantas, secciones, 3D).

### Fase 5 — Simulación e incertidumbre (6–8 días)
- 5.1 Normal score + SGS multi-realización, almacenamiento Zarr.
- 5.2 Validación de realizaciones (histograma, variograma).
- 5.3 Clasificación de recursos; curvas tonelaje-ley con bandas.
- **DoD:** P10/P50/P90 y probabilidad > ley de corte en visor y panel.

### Fase 6 — Geometalurgia, economía y optimización (6–8 días)
- 6.1 Modelo de recuperación paramétrico + penalidad As.
- 6.2 Valor de bloque; pseudoflow con tests en casos pequeños conocidos.
- 6.3 Pits anidados; ley de corte; VAN bajo incertidumbre (realizaciones × precio).
- 6.4 Ingesta de precios (Banco Central/Cochilco/LBMA) como asset programado.
- **DoD:** distribución del VAN en el panel ejecutivo; pit shell en 3D.

### Fase 7 — ML + MLOps (6–8 días)
- 7.1 Casos M9 (predicción Au, clasificación de dominio, anomalías) con CV espacial.
- 7.2 MLflow tracking + registry; endpoint `/ml/predict/au`.
- 7.3 DVC completo; `dvc repro` reproduce gold.
- **DoD:** página ML Lab; experimentos comparables; modelo servido por la API.

### Fase 8 — API, PostGIS y despliegue (5–7 días)
- 8.1 Carga gold → PostGIS; FastAPI completa según §8; tests de contrato.
- 8.2 Streamlit consume la API (no lee archivos directo).
- 8.3 Deploy público; dominio; README con GIF y arquitectura.
- **DoD:** demo pública estable; `make up` local idéntico.

### Fase 9 — Frontend profesional v2 (10–15 días, opcional pero recomendado)
- Next.js + TypeScript; visor 3D con vtk.js/three.js/deck.gl; panel ejecutivo pulido; diseño responsive.

### Fase 10 — Módulos de operación (continuo)
- Planta (M10), mantenimiento (M11), geotecnia (M12), exploración regional (M13). Cada uno como paquete,
  asset, página y endpoint propios.

### Fase 11 — Comunicación
- Informe técnico en LaTeX (`docs/latex/`) estilo memoria de cálculo; video demo 3 min; post técnico.

Duración total estimada: **3–4 meses** para Fases 0–8; 5–6 meses con 9–11.

---

## 11. Plantilla ADR (`docs/adr/NNN-titulo.md`)
```
# ADR-NNN: <título>
Fecha: YYYY-MM-DD   Estado: propuesto | aceptado | reemplazado por ADR-XXX
## Contexto
## Decisión
## Alternativas consideradas
## Consecuencias (positivas / negativas)
```

---

## 12. Mapa de competencias demostradas (para README y entrevistas)
| Competencia | Dónde se demuestra |
|---|---|
| Ingeniería de datos: ingesta, medallón, calidad, linaje | Fase 1, Dagster, dbt, pandera, cuarentena |
| SQL y modelado relacional | §5, dbt, PostGIS |
| Datos espaciales 3D | desurvey, PostGIS, xarray/Zarr, VTK |
| Estadística y geoestadística | EDA, declustering, variografía, OK/IK/SGS, validación |
| Machine learning con validación espacial | M9 |
| Cuantificación de incertidumbre y decisión | M5 → M8 (VAN probabilístico) |
| Investigación operativa | pseudoflow, ley de corte |
| Series de tiempo industriales | M10, M11, M12 |
| MLOps | MLflow, DVC, Evidently, CI/CD, Docker |
| Ingeniería de software | paquete tipado, tests, ADRs, API |
| Visualización y producto | Streamlit/Next.js, visor 3D, panel ejecutivo |
| Comunicación técnica | MkDocs, LaTeX, README, video |

---

## 13. Riesgos
| Riesgo | Mitigación |
|---|---|
| Sin permiso para publicar datos | anonimización (§3.4) desde Fase 1 |
| CRS desconocido | grilla local; contraste por tipo de depósito |
| Alcance excesivo | fases con DoD; Fase 9–10 opcionales; congelar alcance por fase |
| Rendimiento (SGS con muchos bloques, 2 núcleos) | numba, particiones por dominio, nº de realizaciones configurable, submuestreo para la demo |
| Pseudoflow complejo | empezar con LG en 2D y casos chicos; validar contra solución por fuerza bruta |
| Datos de geomet/densidad inexistentes | parámetros `[SUPUESTO]` explícitos y sensibilidad |
