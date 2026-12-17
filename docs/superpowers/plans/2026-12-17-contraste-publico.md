# Contraste con datos públicos (tarea 2.5): plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Contrastar las leyes y la firma Au-Ag-As del proyecto con los modelos ley-tonelaje del USGS y dejar la serie mensual del precio del oro (Banco Mundial) en gold, con el reporte `reports/contraste_publico.md`.

**Architecture:** La descarga y el registro de las fuentes externas (`make external`) quedan fuera del pipeline. Funciones puras en `minetwin.geology.benchmark` (USGS) y `minetwin.economics.prices` (Pink Sheet). La E/S y el reporte van en `minetwin.geology.contrast_io` (`make contrast`), y los assets Dagster solo orquestan.

**Tech Stack:** Python 3.12, pandas, numpy, pandera, pydantic, openpyxl (nuevo), urllib (stdlib), Dagster.

**Spec:** `docs/superpowers/specs/2026-12-17-contraste-publico-design.md`

## Global Constraints
- Documentación y comentarios en español; identificadores en inglés; docstrings con la unidad de cada argumento.
- TDD; `make check` (ruff + mypy --strict + pytest, cobertura ≥ 85 %, hoy 100 %) en verde antes de cerrar.
- Todo parámetro no derivado de datos reales va en `configs/contrast.yaml` y se marca `[SUPUESTO: …]`.
- Unidades: Au g/t en el contraste (`au_gpt = au_ppb / 1000`), Ag g/t (= ppm), tonelaje en Mt, precio en USD/oz troy nominal.
- Nunca commitear `data/`; los tests no usan la red (los fixtures se arman en el test). La CI no tiene `data/external/`.
- El reporte incluye el aviso: "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235".
- Nuevo ADR: 025 (agregarlo a `docs/adr/index.md` y al `nav` de `mkdocs.yml`).
- Commits convencionales, pequeños y atómicos, en la rama `feat/2.5-public-contrast`.

## Review Focus
1. Un archivo de `data/external/` modificado o reemplazado a mano (por ejemplo, una versión nueva del Pink Sheet) → `verify_external` lo reporta por nombre y el reporte se niega a usarlo. El test está en la Task 1.
2. Pink Sheet con celdas "…" o vacías en meses antiguos → esas filas quedan como NaN y el resumen las ignora, sin fallar. El test está en la Task 4.
3. La ley del proyecto queda bajo el mínimo o sobre el máximo de un modelo → percentil 0 o 100, nunca NaN ni error. El test está en la Task 3.
4. Ningún segmento supera el corte → la ley A es NaN y el reporte lo dice ("sin segmentos sobre el corte"). El test está en la Task 3.
5. Depósitos del USGS sin Ag (`AgToGrade` = 0 significa "no reportado") → se excluyen de la razón Au/Ag y no cuentan como Ag = 0. El test está en la Task 2.

---

### Task 1: Configuración, descarga y registro de fuentes externas

**Files:**
- Create: `configs/contrast.yaml`, `src/minetwin/io/external.py`, `tests/unit/test_external.py`, `docs/adr/025-datos-externos.md`
- Modify: `src/minetwin/config.py` (`ExternalSource`, `ContrastConfig`, `load_contrast_config`), `tests/unit/test_config.py`, `configs/project.yaml` + `PathsConfig` (nueva ruta `external: data/external`), `pyproject.toml` (`openpyxl`), `Makefile` (`external`), `docs/adr/index.md`, `mkdocs.yml`

**Interfaces:**
- Produces:
  - `ExternalSource(name: str, url: str, filename: str, citation: str)` (frozen)
  - `ContrastConfig(sources: tuple[ExternalSource, ...], cutoff_gpt: float, cutoff_sensitivity_gpt: tuple[float, ...], au_skarn_csv: Path, price_windows_years: tuple[int, ...])`; `cutoff_gpt` tiene que estar en `cutoff_sensitivity_gpt`; nombres de fuente únicos.
  - `load_contrast_config(path: Path) -> ContrastConfig`
  - `minetwin.io.external`: `MANIFEST_NAME = "external_manifest.json"`; `download_sources(sources, dest: Path, fetch: Callable[[str], bytes] = _http_get, today: date | None = None) -> dict[str, dict[str, str]]` (escribe archivos + manifiesto `{name: {url, filename, sha256, downloaded}}`; no vuelve a descargar un archivo que ya calza con el manifiesto); `verify_external(dest: Path) -> list[str]` (nombres faltantes o con SHA distinto); `require_external(dest: Path, names: Sequence[str]) -> dict[str, Path]` (lanza `FileNotFoundError`/`ValueError` con el nombre); `main(argv) -> int` con subcomandos `download` y `verify`.

`configs/contrast.yaml` (valores del spec):
```yaml
sources:
  - {name: usgs_sediment_hosted_au, url: "https://pubs.usgs.gov/of/2014/1074/downloads/ofr2014-1074_appendixes.zip", filename: ofr2014-1074_appendixes.zip, citation: "Berger, V.I., Mosier, D.L., Bliss, J.D., Moring, B.C., 2014, USGS OFR 2014-1074 (ver. 1.1)"}
  - {name: usgs_au_skarn, url: "https://pubs.usgs.gov/bul/1930/report.pdf", filename: usgs_b1930.pdf, citation: "Theodore, T.G., Orris, G.J., Hammarstrom, J.M., Bliss, J.D., 1991, Gold-bearing skarns, USGS Bulletin 1930"}
  - {name: worldbank_pink_sheet, url: "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx", filename: CMO-Historical-Data-Monthly.xlsx, citation: "World Bank Commodity Price Data (The Pink Sheet), monthly"}
cutoff_gpt: 0.5          # [SUPUESTO: corte típico de rajo para oro diseminado; decisión del usuario 2026-12-17]
cutoff_sensitivity_gpt: [0.3, 0.5, 1.0]   # [SUPUESTO]
au_skarn_csv: configs/external/usgs_b1930_au_skarn.csv
price_windows_years: [1, 5, 10]  # [SUPUESTO: horizontes habituales para precios de escenario]
```

- [ ] **Step 1: Tests (fallan):** `test_contrast_config_loads_repo_yaml`, `test_cutoff_must_be_in_sensitivity`, `test_duplicate_source_names_rejected`; `test_download_writes_files_and_manifest` (con `fetch` falso que devuelve `b"abc"`: SHA-256 = `ba7816bf…`, fecha = `today`), `test_download_skips_matching_file` (el `fetch` falso cuenta las llamadas: 0 en la segunda corrida), `test_verify_reports_modified_and_missing`, `test_require_external_names_missing_source`, `test_main_verify_exit_codes` (0 si está bien, 1 si no).
- [ ] **Step 2:** `uv run pytest tests/unit/test_external.py tests/unit/test_config.py -q` → FAIL (ImportError).
- [ ] **Step 3:** Implementar. `_http_get` usa `urllib.request` con un User-Agent genérico (`minetwin-academic`), timeout de 60 s y escritura atómica (`.tmp` + `os.replace`). Se excluye de la cobertura con `# pragma: no cover` porque usa la red. Agregar `openpyxl` (`uv add openpyxl`). Target `external: ## Descarga las fuentes públicas a data/external (USGS, Banco Mundial) y registra su SHA-256`. Escribir el ADR-025 (capa `data/external/`, descarga fuera del pipeline, registro con SHA-256, tablas transcritas a mano en `configs/external/`).
- [ ] **Step 4:** Los tests de Step 2 → PASS, más `uv run pytest tests/unit/test_docs.py -q` (ADR y nav) → PASS.
- [ ] **Step 5:** Corrida real: `make external` → 3 archivos en `data/external/` + manifiesto; `uv run python -m minetwin.io.external verify` → 0.
- [ ] **Step 6:** Commit `feat: descarga y registro de fuentes públicas externas (2.5)`.

### Task 2: Tablas del USGS normalizadas

**Files:**
- Create: `src/minetwin/geology/benchmark.py`, `configs/external/usgs_b1930_au_skarn.csv`, `tests/unit/test_benchmark_tables.py`, `tests/integration/test_contrast_real_data.py`

**Interfaces:**
- Consumes: `require_external` (Task 1).
- Produces:
  - `DEPOSIT_COLUMNS = ("deposit", "model", "au_gpt", "ag_gpt", "tonnage_mt", "lists_as")`; `ag_gpt` NaN = no reportado; `lists_as` es un booleano anulable (NA si la fuente no lo informa).
  - `read_sediment_hosted(xlsx: Path) -> pd.DataFrame`: lee `Appendix 2. Sediment-hosted Au DB.xlsx` (dentro del zip, con `zipfile`; el argumento es el zip). Usa `NameDeposit`, `AuToGrade`, `AgToGrade` (0 → NaN), `TotalTonnage` y `Subtype`. Cada depósito sale dos veces: con `model="sediment_hosted"` y con `model="sediment_hosted_" + subtype.lower()` (`carlin`, `chinese`). Se excluyen las filas sin `AuToGrade`. `lists_as` = "As" ∈ `GeochemicalIndicators`, separado por comas.
  - `read_au_skarn(csv: Path) -> pd.DataFrame`: el CSV transcrito, columnas `deposit, au_gpt, ag_gpt, tonnage_t, source_page` → `model="au_skarn"`, `tonnage_mt = tonnage_t / 1e6`, `lists_as = NA`.
  - `MODELS = ("au_skarn", "sediment_hosted", "sediment_hosted_carlin", "sediment_hosted_chinese")`

- [ ] **Step 1: Transcribir** la tabla de depósitos Au-skarn del Bulletin 1930 (`data/external/usgs_b1930.pdf`, la tabla con ley y tonelaje de los 40 depósitos Au-skarn del modelo) a `configs/external/usgs_b1930_au_skarn.csv`, con encabezado comentado (fuente, cita y "transcrito a mano el 2026-12-17"). Una fila por depósito y `source_page` con la página del PDF. Verificar a mano: n = 40, medianas 8.6 g/t Au, 5.0 g/t Ag y 213 000 t.
- [ ] **Step 2: Tests (fallan)** con un xlsx sintético de 4 filas (2 Carlin, 2 Chinese; un `AgToGrade` = 0; un `GeochemicalIndicators` "Au, As, Sb, Hg") metido en un zip temporal con el nombre real del apéndice: `test_sediment_hosted_duplicates_by_subtype` (8 filas, los modelos esperados), `test_zero_silver_means_not_reported` (NaN), `test_lists_as_parsed`, `test_au_skarn_csv_units` (t → Mt). Test real (se omite sin `data/external/`): `test_usgs_published_medians` → sediment_hosted n = 118, mediana Au 2.9 ± 0.05 g/t, mediana del tonelaje 5.7 ± 0.1 Mt; carlin n = 88, mediana 2.0 ± 0.05 g/t; chinese n = 30, mediana 4.6 ± 0.05 g/t; au_skarn n = 40, mediana Au 8.6 ± 0.05 g/t, tonelaje 0.213 ± 0.005 Mt.
- [ ] **Step 3:** Run → FAIL. **Step 4:** Implementar. **Step 5:** Run (unit + integración) → PASS. Si alguna mediana publicada no se reproduce, revisar la transcripción o el filtro: no relajar la tolerancia.
- [ ] **Step 6:** Commit `feat: tablas ley-tonelaje del USGS (sedimentario y Au skarn)`.

### Task 3: Métricas de contraste (puras)

**Files:**
- Modify: `src/minetwin/geology/benchmark.py`; Test: `tests/unit/test_benchmark_metrics.py` (+ un test de propiedad con hypothesis en el mismo archivo)

**Interfaces:**
- Consumes: `cell_declustering_weights`, `declustering_curve`, `optimal_cell_size` (geostats.declustering); `assayed_segments`, `grades` (geostats.eda); `EdaConfig`; las tablas gold `grade_caps` y `eda_stats`.
- Produces:
  - `percentile_rank(value: float, reference: ArrayLike) -> float`: % de depósitos con ley ≤ `value` (0–100; ignora NaN; NaN si `value` es NaN o si la referencia está vacía).
  - `capped_au_gpt(merged: pd.DataFrame, caps: pd.DataFrame, factor: float, au_dl_ppb: float) -> pd.DataFrame`: segmentos ensayados (`assayed_segments`) con `au_gpt` topado según el `cap_value` de Au de su dominio (solo si `cap_effective`) y censurados imputados con `grades`. Columnas `hole_id, domain, x_mid, y_mid, z_mid, length, au_gpt, ag_gpt`.
  - `global_declustering_weights(segments: pd.DataFrame, config: EdaConfig) -> tuple[np.ndarray, float | None]`: el tamaño que minimiza la media de Au (grilla de `config.declustering`); si ninguno la baja, usa los largos y devuelve `None`.
  - `deposit_type_grade(segments: pd.DataFrame, weights: np.ndarray, cutoff_gpt: float) -> CutoffGrade`, con el dataclass frozen `CutoffGrade(cutoff_gpt, mean_au_gpt, mean_ag_gpt, metres, fraction_metres)`: media ponderada de los segmentos con `au_gpt ≥ cutoff`. Si ninguno pasa, `mean_* = NaN` y `metres = 0`.
  - `domain_reference_grades(eda_stats: pd.DataFrame) -> pd.DataFrame`: ley B = `domain, basis, au_gpt` para `basis ∈ {declustered, capped}` y elemento `au_ppb` (÷ 1000).
  - `au_ag_ratio(au_gpt: ArrayLike, ag_gpt: ArrayLike) -> float`: mediana de Au/Ag sobre las filas con Ag > 0 reportado.
  - `model_positions(grade_a: Mapping[float, CutoffGrade], grade_b: pd.DataFrame, deposits: pd.DataFrame) -> pd.DataFrame`: `model, kind ("A"|"B"), label (corte o dominio/basis), au_gpt, percentile, n_deposits, model_median_au_gpt`.

- [ ] **Step 1: Tests (fallan):** `test_percentile_rank_bounds` (bajo el mínimo → 0, sobre el máximo → 100, NaN → NaN, referencia [1, 2, 3, 4] y 2.5 → 50); `test_capped_au_respects_cap_effective` (dominio con `cap_effective=False` no se topa; 5000 ppb con tope 2000 → 2.0 g/t); `test_deposit_type_grade_weighted` (largos 1 y 3, leyes 1 y 0.6, corte 0.5 → 0.7 g/t, `fraction_metres` = 1.0); `test_deposit_type_grade_none_above_cutoff` (NaN, `metres` = 0); `test_global_declustering_uniform_grid_not_needed` (grilla regular → `None`, pesos = largos); `test_au_ag_ratio_ignores_missing_silver`; `test_model_positions_shape` (2 cortes × 4 modelos + 2 dominios × 2 bases × 4 modelos = 24 filas). Propiedad: `percentile_rank` no decrece al subir `value`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implementar. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: métricas de contraste con modelos del USGS`.

### Task 4: Serie del precio del oro (Pink Sheet)

**Files:**
- Create: `src/minetwin/economics/prices.py`, `tests/unit/test_prices.py`
- Modify: `src/minetwin/schemas/gold.py` (`GOLD_PRICE_MONTHLY`)

**Interfaces:**
- Produces:
  - `read_pink_sheet(xlsx: Path) -> pd.DataFrame`: hoja `Monthly Prices`. Busca la fila de encabezados con las celdas "Gold" y "Silver" (no por posición fija), con los meses `YYYYMmm` en la columna 0. Devuelve `month` (datetime64, día 1), `gold_usd_oz`, `silver_usd_oz` (float; "…" o vacío → NaN), ordenado por mes. Error claro si falta "Gold".
  - `GOLD_PRICE_MONTHLY` (pandera, `strict`, `month` único, precios > 0 o nulos).
  - `price_summary(prices: pd.DataFrame, windows_years: Sequence[int]) -> pd.DataFrame`: `metal, statistic ("last"|"mean_<n>y"), value_usd_oz, start, end`. Las ventanas terminan en el último mes con dato.
- [ ] **Step 1: Tests (fallan)** con un xlsx sintético armado con openpyxl (4 filas de título, encabezados en la fila 5, unidades en la 6, meses desde 2015M01 hasta 2026M11, un "…" en 2015M02): `test_reads_gold_and_silver_by_header`, `test_ellipsis_becomes_nan`, `test_month_parsed_first_day`, `test_missing_gold_column_raises`, `test_price_summary_windows` (serie constante 100 + último 200: last = 200; mean_1y con 12 meses = (11·100 + 200)/12), `test_schema_validates`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implementar. **Step 4:** Run → PASS. Agregar al test real de la Task 2: `test_pink_sheet_real` (oro de 1960M01 = 35.0 USD/oz y último mes ≥ 2026M01).
- [ ] **Step 5:** Commit `feat: serie mensual del precio del oro y la plata (Banco Mundial)`.

### Task 5: Reporte y escritura (`make contrast`)

**Files:**
- Create: `src/minetwin/geology/contrast_io.py`, `tests/unit/test_contrast_io.py`
- Modify: `Makefile` (`contrast`; agregarlo a `.PHONY`)

**Interfaces:**
- Consumes: Tasks 1–4; `load_eda_config`, `load_silver_config` (DL y factor de censurados de `eda.yaml`); gold `intervals_merged`, `grade_caps`, `eda_stats` (Parquet de las tareas 2.2 y 2.4).
- Produces:
  - `REPORT_NAME = "contraste_publico.md"`, `POSITIONS_TABLE = "public_contrast"`, `PRICES_TABLE = "gold_price_monthly"`.
  - `ContrastResult` (frozen): `positions`, `cutoff_grades` (DataFrame de `CutoffGrade`), `signature` (`statistic, project, usgs_model, usgs_value`), `prices`, `price_summary`, `sources` (el manifiesto).
  - `build_contrast(merged, caps, eda_stats, deposits, prices, contrast: ContrastConfig, eda: EdaConfig, au_dl_ppb: float, manifest: dict) -> ContrastResult` (puro).
  - `build_contrast_report(result: ContrastResult, contrast: ContrastConfig) -> str` (puro, determinista, sin fecha de ejecución).
  - `write_contrast(root: Path) -> ContrastResult`: verifica `data/external/` (`verify_external` vacío o error), lee y escribe `data/03_gold/public_contrast.parquet`, `gold_price_monthly.parquet` y `reports/contraste_publico.md`; `main(argv) -> int` (1 si falta algo).
- Secciones del reporte (en este orden): aviso académico; 1 Fuentes (cita, URL, fecha, SHA-256 abreviado a 12); 2 Qué se compara y qué no (muestras frente a depósito; sin tonelaje ni sitio; corte `[SUPUESTO]`); 3 Ley tipo depósito A por corte (metros, % de metros, Au y Ag g/t); 4 Posición percentil A y B por modelo (más la mediana y la n del modelo); 5 Firma: Au/Ag del proyecto frente a cada modelo; % de depósitos sedimentarios que listan As frente al Spearman Au-As del proyecto (sobre todos los segmentos ensayados: `Series.rank` + Pearson, sin scipy); 6 Precio del oro y la plata (`price_summary`); 7 Conclusiones generadas con reglas simples: "dentro del rango intercuartil" si el percentil está entre 25 y 75, y "bajo/sobre" en otro caso.
- [ ] **Step 1: Tests (fallan):** fixture sintético mínimo (3 sondajes, 2 dominios, caps, eda_stats, 6 depósitos, 24 meses de precio): `test_build_contrast_tables`, `test_report_has_disclaimer_and_sections` (los 7 títulos y el aviso literal), `test_report_deterministic` (dos llamadas → mismo texto), `test_report_says_no_segments_above_cutoff` (corte 100 g/t), `test_write_contrast_refuses_modified_external` (archivo alterado → `main` devuelve 1 y el nombre aparece en stderr), `test_write_contrast_writes_outputs`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implementar. **Step 4:** Run → PASS.
- [ ] **Step 5:** Corrida real: `make contrast` → reporte. Revisarlo a mano (¿las medianas del USGS cuadran con lo publicado? ¿los percentiles tienen sentido?).
- [ ] **Step 6:** Commit `feat: reporte de contraste con datos públicos (make contrast)`.

### Task 6: Dagster, notebook 02 y cierre

**Files:**
- Modify: `orchestration/assets.py` (asset `public_contrast`, multi-asset con `gold_price_monthly`, `public_contrast` y `public_contrast_report`; depende de `eda_stats`, `grade_caps` e `intervals_merged`; grupo gold/reports como la EDA), `orchestration/resources.py` (`contrast()`), `tests/integration/test_orchestration.py` (las nuevas claves están en `pipeline` y no en `fase1_ingesta`)
- Create: `notebooks/02_contraste_publico.ipynb` (sin salidas; importa `minetwin.geology.contrast_io`; gráfico de posición percentil: curva acumulada de cada modelo del USGS con las leyes A y B marcadas en eje log)
- Modify: `docs/estado.md` (cerrar la 2.5, resultados, hallazgos; la tarea activa pasa a 2.6), `README`/`mkdocs` si citan la lista de comandos

- [ ] **Step 1:** Test de orquestación (falla) → implementar → PASS.
- [ ] **Step 2:** Notebook (lo validan `test_notebook_has_no_outputs` y `test_notebook_is_numbered`).
- [ ] **Step 3:** `make check` en verde; `make pipeline` RUN_SUCCESS con los datos reales (requiere `make external` antes; dejarlo anotado en estado.md y en el docstring del asset).
- [ ] **Step 4:** Actualizar `docs/estado.md` con los resultados reales (percentiles, Au/Ag, precio) y commit `docs: cerrar la tarea 2.5`.
