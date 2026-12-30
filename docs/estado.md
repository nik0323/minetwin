# Estado del proyecto

> Leer al inicio de cada sesión. Actualizar al cerrar cada tarea.
> Última actualización: 2026-12-30

## Posición actual
- **Fase 9 activa: rediseño del frontend** (Next.js en `frontend/`, ADR-044). Diseño y etapas en
  `docs/superpowers/specs/2026-12-25-frontend-economia-design.md`. Prioridad del usuario: fácil de entender y de explicar
  para cualquiera; después, bonito y profesional.
- **Tarea 9.1 (base del frontend y simulador económico):** en `master` por fast-forward (2026-12-25, PR #43; ADR-044).
- **Tarea 9.2 (portada con el recorrido en 3D):** en `master` (2026-12-26, PR #44; ADR-045).
- **Tarea 9.3 (variografía):** en `master` (2026-12-26, PR #45; ADR-046).
- **Tarea 9.4 (ejes corregidos):** en `master` (2026-12-26, PR #46; ADR-047). **El este y el norte venían
  cruzados: todos los resultados cambiaron.** Las cifras vigentes son las de `docs/cifras.json`.
- **Para quién es:** el usuario lo va a mostrar a alguien que pueda contratarle, en trabajos de minería y datos más que de software. Agregar una página "Cómo está hecho" (qué se construyó, con qué, y
  enlaces al código y al informe).
- **Tarea 9.5 (identidad, entrada 3D y "Cómo está hecho"):** en `master` (2026-12-26, PR #47).
- **Tareas 9.6 y 9.7 (todas las páginas en la web nueva):** en `master` (2026-12-26, PR #48 y #49).
- **Tarea 9.8 (recursos bajo el terreno, ADR-048; idiomas, ADR-049):** en `master` (2026-12-26, PR #50).
- **Tarea 9.9 (retiro de la web en Streamlit, ADR-050):** en `master` (2026-12-29, PR #51).
- **Tarea 9.10 (la mina año a año en 3D, ADR-052):** en `master` (2026-12-29, PR #54) y publicada. Licencia MIT para el código.
- **Tarea 9.11 (resumen de un minuto, `/en-un-minuto`):** rama `feat/9.11-resumen`, sin integrar ni publicar.
- **Lo que sigue, aprobado por el usuario (2026-12-29):** video corto al final. Él: que alguien de minería lo revise y que una persona revise el inglés. **Sin sección de presentación personal** y sin más módulos.
- **Tarea 8.3 (publicar, ADR-051):** en `master` (PR #52 y #53). Fly.io y Neon con apagado automático.
  **En línea desde el 2026-12-29: https://minetwin.fly.dev** (API privada `minetwin-api`). Para actualizar: `make publish-data` si cambian datos o
  modelo, `make deploy-api` y `make deploy-web` si cambia el código.
- **El video y el post de la Fase 11 siguen en pausa** hasta que el usuario los pida.
- **Tarea 11.2 (revisión final de la web):** en `master` por fast-forward (2026-12-25, PR #42; ADR-043).
- **Tarea 11.1 (metodología, README e informe, Fase 11):** en `master` por fast-forward (2026-12-25, PR #41; ADR-042).
- **Tarea 10.1 (módulo de planta, M10, Fase 10):** en `master` por fast-forward (2026-12-24, PR #40; ADR-041).
- **Fase 8** — API, PostGIS y despliegue (`docs/PLAN_MAESTRO.md` §10). 8.1 y 8.2 en `master` por
  fast-forward (2026-12-24, PR #35 y #36; ADR-036 y 037), CI verde.
- **La 8.3 (publicar) queda para el final**, por decisión del usuario (2026-12-24): primero se deja listo el
  resto. Al retomarla: **preguntar antes de publicar o crear cuentas**. Opción recomendada, sin aprobar:
  Fly.io (web y API, con apagado automático) y Neon (base).
- **Tarea 7.4 (validación del ML con franja sin datos y sesgo):** en `master` por fast-forward (2026-12-24, PR #39;
  ADR-040), CI verde. Sus cifras de ML reemplazan a las de la 7.1 y 7.2.
- **Tarea 4.5 (revisión de la estimación de QDP, SK y CL):** en `master` por fast-forward (2026-12-24, PR #38;
  ADR-039). Las cifras vigentes de recursos, rajo y plan son las suyas.
- **Tarea 6.5 (impuestos de Chile y costos fijos):** en `master` por fast-forward (2026-12-24, PR #37; ADR-038),
  CI verde.
- **Orden acordado para lo que sigue:** (1) módulo de planta (M10, hecho); (2) páginas de metodología, README e
  informe LaTeX (hecho); (3) revisión final de la web y su memoria (hecho); (4) publicar.
- **Fase 7 cerrada** (2026-12-23): 7.1, salida de los 17 sondajes de Q12, 7.2 y 7.3 en `master`
  (PR #31 a #34; ADR-033, 034 y 035).
- **Cifras vigentes:** las de la 4.5, al final de "Hecho"; lo que ella no toca, las del cierre de Q12. Las de las fases 2 a 6 y la 7.1 en "Hecho" son
  las de su fecha, con esos sondajes adentro.
- **Fase 6 cerrada** (2026-12-23): 6.1 a 6.4 y el panel ejecutivo. El panel entró
  con el PR #30.
- **Fase 6 integrada** en `master` por fast-forward (PR #26 a #30).
- **DoD de la Fase 6:** cumplido. Pit shell en 3D (visor, Rajo y Plan) y distribución del VAN en el
  panel ejecutivo (página "Resumen").
- **Fase 5 cerrada** (2026-12-22): 5.1, 5.2 y 5.3 en `master` (PR #23, #24 y #25). Sin ramas ni PR
  pendientes.
- **Para la Fase 6:** llevar OK y SGS en paralelo (sus onzas difieren en los cinco dominios) y
  revisar las densidades de BX y SK, que no tienen fuente.
- **Fase 4 cerrada** (2026-12-21): 4.2–4.4 integradas en `master` por fast-forward (PR #19, #20,
  #21 → e88cd48); el cierre (bloques en el visor 3D) entró con el PR #22 (f353acb).
- Fase 3 cerrada e integrada en `master` por fast-forward (PR #16 → 20439bf, PR #17 → 808b910),
  CI verde.
- **Demo pública:** el usuario decidió (2026-12-17) desplegarla más adelante, con la Fase 8 (8.3).
- Fase 2 cerrada: PR #13 (2.5) y #14 (2.6) integrados en `master` (01f6246), CI verde.

## Hecho
- 2026-12-13: organización del repo (git init, `.gitignore`, auditoría movida a `data/auditoria_dataset.md`, este archivo, `docs/adr/`). Sin código todavía.

- 2026-12-13: **tarea 0.1 cerrada** (rama `feat/0.1-tooling`). `uv` + Python 3.12, `pyproject.toml` (ruff, mypy `--strict`,
  pytest + cobertura ≥ 85 %), esqueleto `src/minetwin/` con los 15 subpaquetes de §4, `tests/{unit,integration,property,fixtures}`,
  `Makefile` (`install`, `lint`, `format`, `typecheck`, `test`, `check`, `clean`), pre-commit (ruff, mypy, bloqueo de `data/`),
  CI en `.github/workflows/ci.yml`. `make check` verde en local y en CI
  (repo `nik0323/minetwin`, PR #1; público desde 2026-12-21).
- 2026-12-13: **tarea 0.2 cerrada** (rama `feat/0.2-config`). `minetwin.config` (`ProjectConfig` inmutable, sin claves
  desconocidas, rutas relativas validadas, `find_project_root`), `configs/project.yaml` (semilla `[SUPUESTO]`, `crs: null`),
  `minetwin.utils.seeds` (`derive_seed`, `make_rng` con `SeedSequence`, `set_global_seeds`) y `minetwin.utils.logging`
  (structlog, formatos `console`/`json`). 37 tests, cobertura 100 %. Los demás YAML de §4 se crean en las fases que los usan.
- 2026-12-13: **tarea 0.3 cerrada** (rama `feat/0.3-docker`, apilada sobre `feat/0.2-config`). `docker-compose.yml`
  con `db` (postgis 16-3.7; bases de servicio, `mlflow` y `dagster`), `mlflow` 3.18.1 y `dagster-webserver`/`dagster-daemon`
  1.13.33 (code location vacía en `orchestration/definitions.py`); healthchecks en todo, puertos solo en 127.0.0.1.
  `make up`/`down`/`smoke`/`env`. Tests: contrato compose↔`.env.example` (unitario, en `make check`) y humo `-m docker`
  (`make smoke`, 5/5 en local). Job `compose` en CI levanta el stack y corre el humo. ADR-001 (Postgres compartido).
- 2026-12-13: **tarea 0.4 cerrada** (rama `feat/0.4-docs`, apilada sobre `feat/0.3-docker`). `mkdocs.yml` (Material,
  `strict`, mkdocstrings para `minetwin.config`/`utils`), páginas `index`, `referencia`, `adr/index`, `adr/plantilla`;
  ADR-002..018 desde la tabla §3.2 (filas afines agrupadas). `make docs`/`docs-build`; build estricto en CI.
  `tests/unit/test_docs.py` valida formato y numeración de ADRs y el nav. 66 tests, cobertura 100 %.
- **Fase 0 completa** (DoD: `make up` levanta todo, `make check` verde en CI, README con quickstart).
- 2026-12-14: PR #2, #3 y #4 mergeados en `master` (rebase, historial lineal); tag `v0.0` publicado.
  `make check` y `make smoke` (5/5) verdes en local sobre `master`.
- 2026-12-14: **tarea 1.1 cerrada** (rama `feat/1.1-raw-manifest`). `minetwin.io.manifest`: `extract_raw_archive`
  (zip → `data/00_raw/`, rechaza destino no vacío y rutas inseguras, archivos en solo lectura), `build_manifest`,
  `write_manifest` (no sobrescribe sin `overwrite`), `read_manifest`, `diff_manifest`/`verify_raw` (faltantes,
  sobrantes, modificados), `assert_raw_unchanged` y CLI. Nueva ruta `paths.raw_manifest` en `configs/project.yaml`.
  `make raw` / `manifest` / `verify-raw`. Dataset real extraído: 5 CSV, manifiesto con SHA-256 del zip de origen.
  `tests/integration/test_raw_immutability.py` verifica `data/00_raw` en cada `make check` (se omite sin datos, p. ej.
  en CI). 90 tests, cobertura 100 %.
- 2026-12-14: **tarea 1.2 cerrada** (rama `feat/1.2-bronze`). `minetwin.io.readers` (puro: codificación
  utf-8/cp1252/latin-1, separador detectado, `strip`, vacío y `-99` → nulo por valor numérico, encabezados vacíos →
  `unnamed_<i>`, repetidos → `<nombre>_<k>`, filas irregulares = error con nº de línea). `minetwin.io.bronze`:
  Parquet por tabla en `data/01_bronze/`, columnas del archivo como `string` + `_load_id`, `_source_file`,
  `_source_row`; `load_id = <tabla>-<sha256[:12]>` (reproducible byte a byte); verifica `00_raw` contra el manifiesto
  antes de leer. `configs/ingest.yaml` (tablas y centinelas). `make bronze`. ADR-019. Dependencias: `pyarrow`
  (+ `pyarrow-stubs` en dev). Sobre los datos reales, conteos = auditoría (267 / 1 238 / 34 460 / 9 599 / 21 filas;
  nulos por `-99`: 436 en Ag/As/Cu, 1 917 en Zn); `tests/integration/test_bronze_real_data.py` lo verifica.
- 2026-12-14: **tarea 1.3 cerrada** (rama `feat/1.3-silver`). `minetwin.silver.rules` (reglas puras: cada una
  devuelve el motivo por fila), `minetwin.silver.tables` (cadena de reglas; la primera que falla manda la fila a
  `quarantine`), `minetwin.silver.build` (E/S, `make silver`), `minetwin.schemas.silver` (pandera, validación final),
  `minetwin.drillholes.intervals` (`find_overlaps`, `find_gaps`). Salida en `data/02_silver/`: `collar`, `survey`,
  `assay`, `lithology`, `quarantine`, `interval_gaps`, `load_audit`. `configs/silver.yaml` con los `[SUPUESTO]`
  (Q13 coordenadas, Q4 DL = 5 ppb, tolerancias, Q12). ADR-020. Dependencias: `pandas`, `pandera`
  (+ `pandas-stubs`). 218 tests, cobertura 100 %. Resultado sobre los datos reales
  (`tests/integration/test_silver_real_data.py`): collar 264 (Q8: 2, Q9: 1), survey 1 237 (TYPE: 1), assay 33 966
  (Q5: 1, Q6: 493), lithology 9 597 (Q6: 2); 178 gaps; 11 929 ensayos con Au censurado; 39 sondajes con dip > 0.
- **Hallazgos nuevos de la 1.3** (no estaban en la auditoría):
  - Q6: de los 256 pares traslapados en ensayos, **241 son el mismo intervalo con números de muestra consecutivos**
    → probables **duplicados de campo de QA/QC** (responde en parte la pregunta 4 al profesor). Hoy van a cuarentena
    los dos de cada par (ADR-020); si el profesor confirma cuál es el original, se pueden recuperar.
  - Q12: la serie artificial tiene **17 collars, no 11**: 08QD-570…576, 08QDR-564/566, 08QPD-010…017 (paso exacto
    +8.87 E, +290.35 N, +4.47 Z). 08QD-570 es el punto de partida, junto a 08QD-567/568, y podría ser real.
  - Survey 07QD-459 a 0 m trae azimut y dip `"NULL"` como texto → cuarentena (TYPE).
  - 1 litología con Rock_Code 2 y Rock_Domain vacío (además de las 889 de código 13) → resuelta en la 1.4 (Q14).
  - Gaps: 178 (la auditoría contó 179 incluyendo el intervalo negativo de Q5).
  - DuckDB: silver queda en Parquet; la carga a DuckDB (DoD de la fase) se hace en la 1.6 con los assets.
- 2026-12-14: **tarea 1.4 cerrada** (rama `feat/1.4-domain-mapping`). `configs/domain_mapping.csv` escrito a mano
  (26 descripciones → 8 dominios, códigos 1–8 y grupos de la tabla original), clave = descripción (no `rock_type`,
  que es ambiguo en los datos). `minetwin.geology.domains`: `load_domain_mapping` (esquema pandera: claves únicas,
  dominio ↔ código 1 a 1, un grupo por dominio), `check_domain_assignment` (regla Q14), `assign_domains` (Q10),
  `parse_codification_table` + `compare_with_codification` (contraste con el original: **sin diferencias**).
  Silver: litología con `domain`/`domain_group` (sale `rock_domain`), nueva tabla `domain_mapping`, regla Q14;
  `silver.yaml: domain_mapping_csv`. ADR-021. 239 tests, cobertura 100 %. Datos reales: 9 596 litologías con
  dominio (Breccia 1 558 = 671 + 887 de código 13), 1 en cuarentena Q14: 08QD-565 54.44–82.29 m (`MRBA` = Marble
  Banded, pero descripción "Marble Breccia" y Rock_Code 2).
- 2026-12-14: **tarea 1.5 cerrada** (rama `feat/1.5-quality-report`). `minetwin.silver.report`:
  `build_quality_report` (pura y determinista, sin fecha) → `reports/data_quality.md` con 1) cargas (separador,
  codificación, filas bronze/silver/cuarentena, `load_id`), 2) tabla Q1–Q15 con cantidades **calculadas**, 3) otras
  reglas, 4) detalle de la cuarentena (10 ejemplos por regla), 5) resumen de silver (metros por dominio, P50/P95/máx.
  por elemento, Au censurado por campaña). `make quality`. Incluye el aviso "Ejercicio académico…". 257 tests,
  cobertura 100 %. **`reports/` queda fuera de git** (`.gitignore`, salvo `.gitkeep`): son salidas generadas que
  derivan de datos sin permiso de publicación (PLAN §3.4). Dato nuevo del reporte: Au censurado por campaña
  2005 34 %, 2006 41 %, 2007 42 %, 2008 23 % (2008 es la campaña con 2.0 y 2.5 ppb → otro laboratorio o DL).
- 2026-12-14: **tarea 1.6 cerrada** (rama `feat/1.6-dagster-assets`). `orchestration/`: `ProjectPaths`
  (resource), assets `raw_files` (check **bloqueante** `coincide_con_manifiesto`), `bronze_<tabla>` ×5 y
  `silver_<tabla>` ×8 (multi-assets; checks `filas_cuadran` y `esquemas_pandera`), `silver_duckdb`,
  `data_quality_report`; job `fase1_ingesta`. `minetwin.silver.duckdb_load` (base armada en temporal y reemplazo
  atómico). `make pipeline` (= `dagster job execute -j fase1_ingesta`). Dagster 1.13.33 en el grupo `orchestration`
  (instalado por defecto); `duckdb` como dependencia. Imagen de Dagster instala `minetwin` desde `uv.lock`; compose
  monta `configs/`, `pyproject.toml`, `data/` y `reports/`. Prueba de humo nueva: la code location carga los
  assets (6/6). mypy cubre `orchestration/` (override documentado: genéricos sin parámetro). ADR-022. 267 tests,
  cobertura 100 %. Con los datos reales: `make pipeline` → RUN_SUCCESS en local y dentro del contenedor.
- **Fase 1 completa** (DoD: silver cargado en DuckDB — `data/02_silver/silver.duckdb`, 8 tablas; 0 filas con
  violaciones fuera de cuarentena — check `esquemas_pandera`; reporte generado por el pipeline —
  asset `data_quality_report`). PR #10 mergeado; tag `v0.1` publicado en `master` (268 tests verdes).
- 2026-12-14: **tarea 2.1 cerrada** (rama `feat/2.1-desurvey`). `minetwin.drillholes.desurvey` (puro):
  `direction_vectors`, `ratio_factor` (RF = 2/β·tan(β/2), serie para β pequeño), `minimum_curvature_offsets`,
  `desurvey_hole` (prolonga la primera orientación hasta 0 m y sigue recto hasta `max_depth`), `locate` (posición y
  orientación a cualquier profundidad sobre el arco, para la 2.2), `build_traces`. Validado contra un **arco circular
  analítico** (exacto) y el **ejemplo publicado** de Lyons (*Formulas and Calculations for Drilling, Production and
  Workover*, 2.ª ed.: N 27.22, E 19.45, TVD 94.01 ft, coincide a 0.01; el RF intermedio impreso en la fuente, 1.00408,
  es una errata: el correcto es 1.00428). Propiedad (hypothesis): la cuerda nunca supera el largo medido.
  `minetwin.drillholes.traces` + `minetwin.schemas.gold.DRILLHOLE_TRACES` → `data/03_gold/drillhole_traces.parquet`.
  Asset `drillhole_traces` (grupo gold); jobs `fase1_ingesta` (solo Fase 1) y `pipeline` (todo; `make pipeline`).
  295 tests, cobertura 100 %. Datos reales: 264 sondajes, 1 467 estaciones.
- **Hallazgo de la 2.1 (Q11):** con el dip tal como viene (negativo = abajo), **36 sondajes suben por encima del
  collar**; 15 más de 50 m y hasta 144 m (07QD-448, 07QD-449, 07QD-481, 08QD-562, 07QD-484). Para collars de superficie
  es físicamente imposible → muy probablemente en esos sondajes el dip positivo significa "hacia abajo". 4 sondajes
  tienen signos mezclados (05QD-179, 05QD-180, 05QD-202, 07QD-500). Las trazas siguen el dato `[SUPUESTO]` hasta que
  el profesor confirme; cambiarlo sería un parámetro nuevo en config (sin tocar los datos crudos).
- 2026-12-14: **tarea 2.2 cerrada** (rama `feat/2.2-intervals-merge`). `merge_intervals` (en
  `minetwin.drillholes.intervals`, puro): por sondaje, segmentos entre todos los bordes de ensayos y litología;
  cada segmento hereda el ensayo y la litología que lo contienen; los tramos sin ninguno no generan segmento;
  bordes a ≤ 1 mm se fusionan (`interval_tolerance_m`). Propiedad (hypothesis): **conservación de metal y de
  largos**. `minetwin.drillholes.merged`: `add_midpoints` (con `locate` de la 2.1), `build_intervals_merged`,
  `write_intervals_merged` → `data/03_gold/intervals_merged.parquet` (esquema `INTERVALS_MERGED`: sin traslapes,
  length = to − from). `minetwin.io.parquet.write_parquet_atomic` reemplaza tres escrituras duplicadas. Asset
  `intervals_merged` (gold). 312 tests, cobertura 100 %. Datos reales: 35 136 segmentos (34 390 con ensayo y
  dominio); metros y metal Au **idénticos** a silver; 223.8 m ensayados sin litología. Au ponderado por dominio
  reproduce la auditoría §2.2: Breccia 1 498, Skarn 474, Fine-clastic 324, Marble 254, Carbonates 168, N.R 100,
  QDP 68, Coarse-clastic 40 ppb.

- 2026-12-15: **tarea 2.3 cerrada** (rama `feat/2.3-dbt-gold`). Proyecto `dbt/` (dbt-core 1.12,
  dbt-duckdb 1.12, dagster-dbt 0.29.33): `silver.duckdb` adjunto en solo lectura + Parquet gold de
  Python como fuentes externas; `stg_*` (vistas) y tres tablas en `data/03_gold/gold.duckdb`:
  `drillhole_summary` (por sondaje, todos los collars), `domain_stats`, `campaign_stats`. Tests:
  `unique`/`not_null`/`relationships`, macro propia `accepted_range` (sin `dbt_utils` ni red) y tres
  tests singulares (metros por dominio conservados, metros por campaña = por sondaje, metros
  ensayados ≤ largo). `minetwin.io.dbt_runner` (`run_dbt` en subproceso, rutas por
  `MINETWIN_SILVER_DIR`/`MINETWIN_GOLD_DIR`, `manifest_is_stale`), `make dbt`, asset
  `minetwin_dbt_assets` en el grupo gold del job `pipeline`. En docker `dbt/` va en solo lectura y
  los artefactos de dbt van al volumen de Dagster. Telemetría de dbt apagada. ADR-023. Fixture
  sintético de 3 sondajes armado por el test (corre en `make check` → CI). 334 tests, cobertura
  100 %. Datos reales (`make pipeline` RUN_SUCCESS): 264 sondajes, 65 732.4 m ensayados;
  `domain_stats` reproduce el Au ponderado de la auditoría §2.2 al entero. Au censurado **por
  metros** por campaña: 2005 35.0 %, 2006 40.6 %, 2007 42.2 %, 2008 21.7 % (el reporte de calidad
  de la 1.5 lo cuenta por muestras: 34/41/42/23 %).
  `make smoke` no se corrió en local (Docker apagado): lo verifica el job `compose` de la CI.

- 2026-12-15: **tarea 2.3 mergeada en `master` local** (fast-forward, 337 tests verdes; falta push y el
  job `compose` de CI).
- 2026-12-15: **tarea 2.4 cerrada** (rama `feat/2.4-eda`, hecha sin ronda de preguntas por pedido del
  usuario; diseño en `docs/superpowers/specs/2026-12-15-eda-design.md`, **revisar sus [decisión]**).
  `minetwin.geostats.stats` (estadística y cuantiles ponderados, `impute_censored`),
  `declustering` (celdas 3D con anisotropía, orígenes desplazados deterministas, peso
  largo/n_celda reescalado a metros, curva y tamaño que minimiza la media), `capping` (deciles de
  Parrish ponderados: tope si decil y percentil lo indican; tope = percentil ponderado de
  `configs/eda.yaml`; efecto del tope), `eda` (por dominio y elemento: bases raw / declustered /
  capped, sensibilidad de censurados, Spearman sin scipy), `eda_io` (tablas gold `eda_stats`,
  `grade_caps`; `reports/eda.md`). `configs/eda.yaml` con sus `[SUPUESTO]`. Assets `eda_stats`,
  `grade_caps`, `eda_report`; `fase1_ingesta` selecciona ahora solo `data_quality_report` del grupo
  reports. `make eda`. Notebook `01_eda` (grupo `notebooks`: `uv sync --group notebooks`),
  versionado sin salidas (test que lo exige). `make pipeline` RUN_SUCCESS con datos reales.
  Resultados (Au ppb, cruda → desagrupada → topada): Breccia 1498 → 1096 → 1430, Skarn 473 → 217
  → 397, Marble 253 → 215 → 230, Fine-clastic 324 → 183 → 286; Parrish pide tope de Au en los 8
  dominios con P99 (metal removido 0.4–29 %).
- **Revisión final de la 2.4** (revisor nuevo, veredicto "con correcciones"; corregidos con tests):
  censurados imputados como `factor · DL` desde `configs/silver.yaml` (antes se reducía a la mitad
  el 2.5/2.0 ya imputado); Parrish reparte peso y metal entre deciles/percentiles (con n < 100 los
  criterios de percentil eran artefactos); estado del desagrupamiento `applied` / `edge` /
  `not_needed` (si ninguna celda baja la media se usan los largos); pesos desagrupados por elemento
  sobre sus filas con dato; `grade_caps.cap_effective`.
- **Hallazgos de la 2.4** (resueltos con el usuario el 2026-12-16, ver "Decisiones del usuario"):
  sin desagrupar Carbonates/QDP, óptimo de Skarn/Coarse-clastic en el borde (300 m), P99.5 en
  Coarse-clastic y QDP, valores de 10 000 ppm capeados por el laboratorio, N.R como dominio.
  Metal en riesgo (Parker) sigue pendiente para la Fase 6 (necesita producción anual).
- **Menores diferidos de la revisión de la 2.4:** el reporte no muestra las tablas de deciles de
  Parrish ni la curva completa de desagrupamiento (están en el notebook); tablas vacías con columnas
  sin tipo en Parquet; ningún test ejecuta el notebook; el histograma log del notebook omite valores
  < 1 ppb; el multi-asset `eda` no admite selección parcial (y vive en `phase1_assets`).

- 2026-12-17: **tarea 2.5 cerrada** (rama `feat/2.5-public-contrast`; diseño en
  `docs/superpowers/specs/2026-12-17-contraste-publico-design.md`, plan en
  `docs/superpowers/plans/2026-12-17-contraste-publico.md`). `minetwin.io.external` (`make external`:
  descarga a `data/external/` con registro de URL, fecha y SHA-256; `require_external` se niega a usar
  archivos faltantes o modificados; ADR-025), `minetwin.geology.benchmark` (tablas del USGS
  normalizadas, percentil empírico, ley tipo depósito sobre corte, Au/Ag),
  `minetwin.economics.prices` (Pink Sheet → `gold_price_monthly`), `minetwin.geology.contrast_io`
  (`make contrast` → `data/03_gold/{public_contrast,gold_price_monthly}.parquet` +
  `reports/contraste_publico.md`), `configs/contrast.yaml` (corte 0.5 g/t `[SUPUESTO]`, decisión del
  usuario: ley A sobre corte como principal y B por dominio al lado), assets `gold_price_monthly`,
  `public_contrast`, `public_contrast_report` (job `pipeline`; **`make pipeline` necesita `make
  external` una vez antes**), notebook `02_contraste_publico`. Dependencias: `openpyxl`
  (+ `types-openpyxl` en dev). Fuentes: USGS OFR 2014-1074 (118 depósitos de oro en sedimentos),
  USGS Bulletin 1930 tabla 2 (40 Au-skarn, transcrita a mano a `configs/external/`), Pink Sheet.
  Un test con los datos reales reproduce las medianas publicadas del USGS.
- **Resultados de la 2.5** (fuentes descargadas el 2026-12-17): ley A = 1.79 g/t Au (corte 0.5 g/t,
  17.6 % de los metros ensayados; 1.46 g/t a 0.3 y 2.68 g/t a 1.0). Percentil de A: Carlin 45,
  sedimentario general 34, Au-skarn 10, subtipo chino 0 → **leyes de un depósito tipo Carlin /
  oro diseminado en carbonatos, no de un Au-skarn de alta ley**. Au/Ag 2.86 con Au y Ag topados
  (Au-skarn 1.49; Carlin 5.32): entre ambos modelos. El 95 % de los depósitos sedimentarios con dato
  (103; "n.d." no cuenta) lista As como indicador; Spearman Au-As del proyecto 0.75. Ley B (topada y
  desagrupada por dominio, sin corte): Breccia 1.05 g/t (percentil 17 en Carlin); los demás
  dominios < 0.5 g/t. Oro (Pink Sheet, nominal): último 3 821 USD/oz (2026-11), promedios de 1, 5 y 10 años 4 434,
  2 759 y 2 123 USD/oz.
- **Hallazgos de la 2.5:**
  - La tabla 2 del Bulletin 1930 reproduce n = 40, la mediana de Au (8.61 g/t) y las 29 leyes de Ag
    (mediana 5.1, "about 5.0"), pero su mediana de tonelaje es 0.163 Mt y el texto dice "about
    213,000 t" (leído del gráfico). Queda anotado en el reporte.
  - El desagrupamiento global de Au elige 300 m, el borde del rango de `configs/eda.yaml` (como
    Skarn y Coarse-clastic en la 2.4); el reporte lo advierte.
  - Revisión final (revisor nuevo, "con correcciones"; corregidos con tests): la Ag del proyecto no
    se topaba (Au/Ag 1.44 → 2.86), "n.d." en los indicadores del USGS se contaba como "sin As"
    (83 % → 95 %) y la ley B era desagrupada **o** topada según la fila de `eda_stats` (ahora se
    calcula topada y desagrupada por dominio; el contraste ya no lee `eda_stats`).
  - Menores diferidos: la ley A es de soporte de muestra (sin dilución ni ancho mínimo: optimista
    frente a una ley de depósito; falta decirlo en el reporte); las conclusiones solo usan el corte
    principal; redacción rara cuando no hay segmentos sobre el corte; `price_summary` revienta con
    una columna de metal toda vacía; el inicio de la ventana de precio es nominal; división por
    cero en `fraction_metres` sin segmentos; falta `make verify-external`; Ag y Au se promedian
    sobre subconjuntos levemente distintos (46 de 6 186 segmentos sin Ag).

- 2026-12-17: **tarea 2.6 cerrada** (rama `feat/2.6-visor-3d`, apilada sobre la 2.5; diseño en
  `docs/superpowers/specs/2026-12-17-visor-3d-design.md`, hecho sin ronda de preguntas por pedido
  del usuario, con prioridad en que se vea profesional). `minetwin.viz.theme` (tokens: fondo
  basalto `#1E2528`, ley de Au de gris roca a oro en escala log 0.01–10 g/t, 8 colores de dominio
  de la paleta validada, Barlow), `minetwin.viz.drillholes3d` (tramos con extremos 3D, filtros,
  resumen, `richest_hole`, `focus_bounds`, escena 3D y registro por sondaje),
  `minetwin.viz.viewer_data` (tablas gold `viewer_segments` y `viewer_collars`, asset Dagster,
  `make viewer`). Web Streamlit 1.68 en `web/` (`make web`, http://127.0.0.1:8501): visor 3D
  (colorear por ley o dominio, campañas, dominios, encuadre núcleo/todo, ley mínima, cifras de la
  selección, registro del sondaje) y "Sobre el proyecto"; tema y fuentes propias
  (`web/.streamlit/config.toml`, `web/static/`, OFL). Servicio `web` en docker compose
  (`docker/web/Dockerfile`, `WEB_PORT`). ADR-026: Plotly en vez de stpyvista para el 3D.
  Dependencias: grupo `web` (streamlit, plotly), instalado por defecto. Pruebas: figuras como
  datos (pytest) y humo de la web con `AppTest`. 522 tests, cobertura 100 %; `make pipeline`
  RUN_SUCCESS. Revisión visual con capturas (Playwright + Chrome) en escritorio y celular.
  **El build de la imagen web no se probó en local (Docker apagado): lo cubre el job `compose`.**
- **Hallazgos de la 2.6:**
  - 26 de 264 sondajes son casi horizontales (dip entre 0 y −4°; p. ej. 05QD-179: 133 m de largo y
    5 m de desnivel). Es el dato del survey (no un error de desurvey); el visor lo muestra tal cual.
  - La serie artificial de collares (Q12) estira la escena 3D a ~5 km: el encuadre "Núcleo" (valla
    de Tukey k = 3 sobre la distancia de cada collar a la mediana; deja fuera los 10 sondajes más
    alejados de la serie, todos de Q12, y el resto entra entero) es el predeterminado; "Todo"
    muestra la extensión completa.
  - Revisión final (revisor nuevo, "con correcciones"; corregidas con tests): la escena se
    reconstruía y reenviaba en cada interacción (1.85 s, 14.5 MB) → arreglos NumPy, figura en
    caché por filtros y registro en `st.fragment` (0.4 s, solo al cambiar filtros); el encuadre por
    cuantiles por eje recortaba 19 % de los tramos; con todos los dominios marcados se perdían 107
    tramos ensayados sin litología; el aviso académico no se veía en celular (ahora al pie de cada
    página); grises de la escena explicados en la leyenda; tooltip de censurados en el registro.
    Se mantuvo "sondajes sintéticos" en la web (dato del usuario, 2026-12-16), aunque el revisor
    lo objetó.
  - Menores diferidos: la caché de datos de la web no se invalida al regenerar los Parquet
    (reiniciar la app tras `make viewer`); la escena pesa ~14 MB (los tooltips son la mayor parte);
    las trazas de contexto unen estaciones con rectas y los tramos usan curvatura mínima (se
    apartan un poco cuando un filtro oculta tramos); el selector de sondaje no sigue a los filtros
    después de la primera carga (el texto de ayuda ya lo dice).

- 2026-12-17: **tarea 3.1 cerrada** (rama `feat/3.1-validacion-dominios`; diseño en
  `docs/superpowers/specs/2026-12-17-validacion-dominios-design.md`, sin ronda de preguntas por
  pedido del usuario). `configs/domains.yaml` (`DomainsConfig`: dominios de estimación BX, SK,
  MB = Marble + Carbonates, QDP, CL = Coarse- + Fine-clastic, NR `[SUPUESTO]`, y parámetros del
  análisis de contactos `[SUPUESTO]`), `minetwin.geology.contacts` (contactos entre cuerpos
  litológicos contiguos, perfiles de Au contra la distancia al contacto a lo largo del sondaje,
  clasificación por salto con signo ln(B/A) y retención = salto cerca / salto lejos: duro ≥ 0.7,
  blando, invertido, anomalía de contacto, sin contraste, sin datos), `minetwin.geology.domain_validation` (leyes por dominio litológico y
  de estimación, contactos en los dos niveles, `reports/dominios.md`, `make domains`, asset
  Dagster con 4 tablas gold + reporte), `minetwin.viz.domains` y página web "Dominios" (boxplots
  por dominio, tabla de contactos y perfil con veredicto). Las páginas web pasan a `web/views/`.
  569 tests, cobertura 100 %; `make pipeline` RUN_SUCCESS.
- **Resultados de la 3.1** (2 318 contactos litológicos):
  - MB respaldado: Carbonates|Marble (299 contactos) es **sin contraste**.
  - **CL a revisar:** Coarse-|Fine-clastic (20 contactos) es **anomalía de contacto**: lejos del
    borde las leyes se parecen (0.046 / 0.033 g/t), pero junto al contacto Coarse-clastic sube a
    0.197 frente a 0.010 g/t. Pocos datos (CL = 1 213 m); se mantiene el grupo hasta la 3.2.
  - Carbonates|Skarn (24 contactos) sale **invertido**: lejos manda Skarn y cerca Carbonates
    (posible enriquecimiento de contacto). No cambia el borde MB|SK, que es blando.
  - Bordes entre dominios de estimación: **BX|MB duro** (962 contactos; Au 1.42 vs 0.47 g/t
    junto al contacto, retención 0.75). Blandos: MB|QDP, MB|SK, QDP|SK, BX|QDP, BX|SK, BX|CL. Sin
    datos (tratar como duros): MB|NR, NR|QDP, CL|QDP, NR|SK, CL|MB, CL|SK.
  - Au medio por dominio de estimación (g/t, ponderado por largo, sin topes): BX 1.49, SK 0.47,
    MB 0.23, CL 0.11, NR 0.10, QDP 0.07. NR tiene solo 56 muestras (127 m).
  - Para la 3.2–4: los sólidos y el kriging deben tratar BX|MB como borde duro; los blandos
    pueden compartir muestras en una franja de 4 m.
  - Revisión final (revisor nuevo, "con correcciones"; corregidas con tests): el contraste sin
    signo clasificaba como duro un contacto invertido (Carbonates|Skarn) y "sin contraste" miraba
    solo lejos del borde (CL quedaba "respaldado" con 20× junto al contacto). Además: litología
    repetida dentro de un grupo, división por cero con `min_contrast = 1`, "tramos" en vez de
    "muestras", contrastes numéricos en la tabla web.
  - Menores diferidos: doble conteo de metros en cuerpos delgados (documentado); línea de
    referencia DL/2 en los boxplots (hay una nota); curvas de probabilidad log por dominio (están
    en el notebook de la EDA, no en la página).

- 2026-12-20: **tarea 3.2 cerrada** (rama `feat/3.2-solidos-dominio`; diseño en
  `docs/superpowers/specs/2026-12-20-solidos-dominio-design.md`, ADR-027). `configs/solids.yaml`
  (`SolidsConfig`, todo `[SUPUESTO]`), `minetwin.io.vtk` (mallas y VTK legacy ASCII propio, con
  lector), `minetwin.geology.implicit` (distancia con signo a lo largo del sondaje truncada en
  30 m, RBF lineal local de scipy con 48 vecinos, partición por mínima distancia en grilla de 20 m
  con máscara de 60 m, marching cubes de scikit-image cerrado con relleno, suavizado de Taubin,
  validación GroupKFold por plataforma frente a vecino más cercano), `minetwin.geology.solids_io`
  (`data/03_gold/solids/<DOM>.vtk`, tabla gold `domain_solids`, `reports/solidos.md`,
  `make solids`, asset Dagster `domain_solids` + `solids_report`), `minetwin.viz.solids` y control
  "Sólidos de dominio" en el visor (mallas Plotly semitransparentes, BX encendido por defecto).
  Dependencias nuevas: scipy, scikit-image, scipy-stubs. 633 tests, cobertura 100 %;
  `make pipeline` RUN_SUCCESS; capturas en escritorio y celular (`docs/img/visor-solidos.png`).
- **Resultados de la 3.2:**
  - 264 sondajes en 74 plataformas (collares a ≤ 15 m). Volumen modelado 383.6 Mm³; MB 240 Mm³,
    BX 51, QDP 49, SK 21, CL 20, NR 1.
  - Acierto por plataformas: **60.5 %** de los metros (vecino más cercano 53.4 %); balanceado por
    dominio 35.2 % frente a 34.9 % (empate). El modelo gana en MB (81 % vs 71 %); BX (20 %) y SK
    (17 %), los dominios mineralizados, se reproducen mal entre plataformas.
  - Para la Fase 4: los sólidos sirven de envolvente y visualización, no como borde duro exacto de
    BX. Conviene comparar con kriging de indicadores de dominio y usar la franja blanda de la 3.1.
  - Revisión final (revisor nuevo, "con correcciones"; corregidas con tests): validar por sondaje
    era optimista (68.7 %) por los sondajes en abanico → validación por plataforma; el titular
    dependía de MB → acierto balanceado y comparación con empate; unidad del suavizado; volumen
    del hover; caché de sólidos sin invalidar; test web que no miraba las mallas; ayuda escrita a
    mano; mínimo de muestras de la RBF.
  - Menores diferidos: la distancia con signo se mide a lo largo del sondaje, no en 3D; el acierto
    por dominio es sensibilidad (no precisión); el volumen de la malla suavizada es 5–10 % menor
    que el de la partición en el borde de la máscara.

- 2026-12-20: **tarea 3.3 cerrada** (rama `feat/3.3-compositos`; diseño en
  `docs/superpowers/specs/2026-12-20-compositos-design.md`). `configs/composites.yaml`
  (`CompositesConfig`: largos 2, 4 y 6 m, principal 2 m, `min_coverage` 0.5,
  `min_length_fraction` 0.5, todo `[SUPUESTO]`), `minetwin.drillholes.compositing` (tramos de
  dominio de estimación, mejor ajuste n = max(1, ⌊T/L + ½⌋), ley ponderada por largo ensayado
  con y sin tope, `n_samples` por `sample_id`, balance de metal por dominio y control
  independiente por metal acumulado), `minetwin.drillholes.compositing_io` (Au censurado DL/2,
  topes de la EDA por litología, punto medio 3D, esquema pandera `composites_schema`, tablas gold
  `composites_{2,4,6}m`, `composite_stats`, `composite_metal_balance`, `reports/compositos.md`,
  `make composites`; no escribe nada si el metal no se conserva) y multi-asset Dagster
  `composites` con check bloqueante `conserva_metal` sobre `composites_2m`. Tests de propiedades
  (hypothesis): metal conservado y ningún compósito cruza un contacto, con huecos tolerados,
  ensayos parciales y muestras partidas. 666 tests, cobertura 100 %; `make pipeline`
  RUN_SUCCESS. **DoD de la Fase 3 cumplido** (sólidos en 3D, compósitos gold con tests).
- **Resultados de la 3.3:**
  - 2 m: 33 987 compósitos (33 076 estimables); 4 m: 17 184; 6 m: 11 623. Error de metal
    1.6e-16 (balance) y 6.1e-16 (acumulado). Queda fuera el 0.04 % del metal de Au (tramos sin
    litología).
  - Efecto de soporte (Au con tope, CV muestras → 6 m): BX 1.57 → 1.39, MB 2.37 → 2.01,
    SK 3.19 → 2.56, QDP 4.07 → 3.58, CL 9.42 → 8.25; la media se mantiene.
  - Para la Fase 4: CL y MB mezclan topes de Au distintos por litología (CL: Coarse 1 251 frente a
    Fine 15 797 ppb; MB: Marble 3 287 frente a Carbonates 2 265); revisar topes por dominio de
    estimación. La cobertura de `estimable` mira solo Au: para Zn hay 1 361 compósitos de 2 m
    estimables con menos de 50 % ensayado (filtrar por `len_<elemento>`).
  - Revisión final (revisor nuevo, "con correcciones"; corregidas con tests): el check "bloqueante"
    se evaluaba después de escribir y colgaba de una tabla sin dependientes; el balance por
    dominio era casi tautológico (se agregó el control por metal acumulado); `n_samples` contaba
    piezas de muestra; compósitos de 0.23 m eran estimables; traslapes de redondeo; estadística
    por soporte sobre poblaciones distintas; esquema con elementos fijos.

- 2026-12-20: **tarea 4.1 cerrada** (rama `feat/4.1-variografia`; diseño en
  `docs/superpowers/specs/2026-12-20-variografia-design.md`). `configs/variography.yaml`
  (`VariographyConfig`, todo `[SUPUESTO]`), `minetwin.geostats.variography` (normal scores con
  despiking aleatorio, pares por KDTree, direcciones al estilo GSLIB, Matheron, variograma a lo
  largo del sondaje con clases centradas, mapa horizontal, modelo esférico anidado anisótropo,
  `variogram_value`, ajuste WLS de Cressie con meseta en banda 0.8–1.2 × varianza),
  `minetwin.geostats.variography_io` (dirección mayor elegida en normal scores y aplicada a la
  ley, tablas gold `variogram_experimental`, `variogram_maps`, `variogram_models`,
  `variogram_azimuths`, `reports/variografia.md` con avisos, `make variography`, asset Dagster),
  `minetwin.viz.variography` y página web "Variografía" (direccionales con modelo, mapa
  horizontal, variograma del sondaje). Validación: omnidireccional = scikit-gstat (exacto),
  direccionales = fuerza bruta, modelo = gstools (inclinación y cabeceo 0). Dependencias dev
  nuevas: scikit-gstat, gstools. 716 tests, cobertura 100 %; `make pipeline` RUN_SUCCESS;
  capturas en escritorio y celular (`docs/img/variografia.png`).
- **Resultados de la 4.1** (normal scores; ley con tope en `reports/variografia.md`):
  - Modelados BX, CL, MB, QDP, SK (NR tiene 64 compósitos, bajo el mínimo de 300).
  - Pepita 16–42 % de la meseta (BX 16 %, MB 27 %, SK 28 %, QDP 33 %, CL 42 %). Azimut mayor:
    BX 75°, MB 105°, QDP 150°, SK 165°, CL 165°.
  - Los alcances mayores de BX (231 m), MB, QDP y SK (300 m, en el tope del ajuste) superan la
    distancia máxima de 200 m: la continuidad larga no queda bien resuelta con estos datos.
  - Ley con tope: ajuste pobre en QDP (0.72) y SK (0.38) por la asimetría; para el kriging
    conviene revisar a mano o apoyarse en la forma de los normal scores.
  - Empates en el límite de detección: QDP 60 %, CL 36 %, MB 32 %, SK 27 %.
  - Revisión final (revisor nuevo, "con correcciones"; corregidas con tests): empates de los
    normal scores (despiking), direcciones sin datos con alcance inventado (CL), meseta forzada a
    la varianza que llevaba alcances al tope, estructuras con meseta 0 en los resúmenes,
    validación del modelo contra librería (gstools), clases del sondaje en el borde de 2 m,
    textos de configuración y reporte, web sin modelos y caché sin versión.
  - Menores diferidos: rotación 3D con inclinación o cabeceo no validada contra librería
    (gstools usa otra convención de ángulos); umbral de pares por clase absoluto (30).

- 2026-12-21: **tarea 4.2 cerrada** (rama `feat/4.2-kriging`; diseño en
  `docs/superpowers/specs/2026-12-21-kriging-design.md`). La 3.2 guarda ahora la partición en
  celdas (gold `domain_cells`). `configs/kriging.yaml` (`KrigingConfig`, todo `[SUPUESTO]`),
  `minetwin.block_model.grid` (bloques de 10 × 10 × 5 m que dividen las celdas de 20 m y heredan
  su dominio), `minetwin.geostats.kriging` (OK y SK de bloque, discretización 3 × 3 × 2, búsqueda
  por elipsoide con octantes, máximo por sondaje y total; núcleo numba `parallel`; eficiencia y
  pendiente de regresión por bloque), `minetwin.geostats.kriging_io` (gold `block_model`,
  `block_model_summary`, `reports/estimacion.md`, `make kriging`, assets Dagster),
  `minetwin.viz.estimation` y página web "Estimación" (plantas y secciones con compósitos encima;
  capas ley OK / SK, σ OK y eficiencia). Validación: OK puntual = pykrige; OK y SK con
  anisotropía = gstools; el núcleo compilado coincide con el de Python (en la suite corre sin
  compilar, `NUMBA_DISABLE_JIT=1` en `tests/conftest.py`, para la cobertura). Dependencias:
  numba (ya venía como transitiva) y pykrige (dev). 772 tests, cobertura 100 %;
  `make pipeline` RUN_SUCCESS; captura en `docs/img/estimacion.png`.
- **Resultados de la 4.2** (`au_ppb_cap`, bordes duros):
  - 761 278 de 767 232 bloques estimados (381 Mm³); NR sin modelo de variograma (2 112 bloques
    sin ley). `make kriging` tarda ~1 min.
  - Media OK por dominio (ppb): BX 999, CL 119, MB 170, QDP 31, SK 322. Coinciden con la media
    del vecino más cercano por bloque (BX 961, QDP 39, SK 357, MB 160, CL 115): no es sesgo del
    kriging. Difieren de la media desagrupada (QDP −53 %, CL +53 %, SK +58 %) porque los bloques
    cubren todo el sólido (hasta 60 m de las muestras; ~80 % de los bloques a más de 20 m de un
    compósito) y los compósitos se agrupan donde hay ley.
  - Eficiencia media negativa en BX (−0.02), QDP (−0.25) y SK (−0.23): positiva cerca de los
    datos (0.3–0.6 a < 20 m) y negativa al extrapolar. Pendiente media 0.36–0.86. Insumos para el
    QKNA (4.3) y la clasificación (Fase 6).
  - Estimaciones negativas (pesos negativos junto a leyes extremas): pocas decenas a ~120 bloques
    por dominio; se dejan como salen y el reporte las cuenta.
  - 35 % de los bloques estimados está al norte del núcleo (y > 2 535 500), con sondajes de 2006,
    2007 y 2008; la línea de 2008 que sigue sola ~3 km más al norte (08QPD, 08QDR) tiene ~11 %. La
    planta de la web es alargada en N-S. (Corregido el 2026-12-21: antes decía 35 % para la línea
    de 2008.)
  - Pendientes para la 4.3: revisar el vecindario con QKNA; decidir si se recorta el modelo a
    los bloques con eficiencia baja o se deja a la clasificación; bordes blandos (la 3.1 halló
    duro solo BX | MB).

- 2026-12-21: **tarea 4.3 cerrada** (rama `feat/4.3-validacion`, sobre la 4.2; diseño en
  `docs/superpowers/specs/2026-12-21-validacion-modelo-design.md`). `configs/validation.yaml`
  (`ValidationConfig`, todo `[SUPUESTO]`), `minetwin.geostats.validation` (vecino más cercano,
  swaths, validación cruzada agrupada, métricas, QKNA; todo con el `krige` de la 4.2) y
  `validation_io` (gold `validation_global`, `validation_swaths`, `validation_crossval`,
  `validation_crossval_summary`, `validation_qkna`, `reports/validation.md`, `make validation`
  ~25 s, assets Dagster). Validación cruzada dejando fuera el sondaje (LOHO del PLAN) y la
  plataforma (más exigente). Página web "Validación" (swaths X/Y/Z, dispersión estimado vs real
  log-log, curvas del QKNA con escala fija); captura `docs/img/validacion.png`. 803 tests,
  cobertura 100 %; `make pipeline` RUN_SUCCESS.
- **Resultados de la 4.3:**
  - NN check: OK / NN BX +3.9 %, CL +2.9 %, MB +6.3 %, QDP −20.9 %, SK −10.0 %. Razón de
    varianzas OK / NN 0.20–0.51 (el OK suaviza). QDP y SK quedan bajo el NN: revisar (QDP tiene
    60 % de compósitos en el límite de detección y su modelo de ley ajustó mal en la 4.1).
  - Validación cruzada (sondaje / plataforma): pendientes 0.14–0.65 (sesgo condicional en todos
    los dominios; peor dejando fuera la plataforma); varianza del error estandarizado 1.1–1.5
    (la varianza OK subestima un poco el error). CL: solo 308 de 605 compósitos estimables sin su
    sondaje, correlación ~0 y varianza z 0.01 (modelo de CL sin pepita, alcance 300 m: el más
    débil de la 4.1).
  - QKNA: la eficiencia y la pendiente quedan planas desde 16–24 muestras en todos los
    dominios; el vecindario de 24 se justifica. El sesgo condicional viene de los datos (pepita
    alta, leyes extremas), no del vecindario.
  - Pendientes: revisar QDP y SK frente al NN; rehacer el modelo de CL a mano; considerar bordes
    blandos y restringir leyes extremas en la búsqueda (Fase 4/6).

- 2026-12-21: **tarea 4.4 cerrada** (rama `feat/4.4-ik`, sobre la 4.3; diseño en
  `docs/superpowers/specs/2026-12-21-ik-design.md`). `krige_columns` en el núcleo de la 4.2
  (varias columnas con los mismos pesos OK; el núcleo compilado sigue igual al de Python).
  `configs/ik.yaml` (`IkConfig`, todo `[SUPUESTO]`), `minetwin.geostats.indicator` (cortes,
  indicadores, CDF desagrupada, relaciones de orden GSLIB, medias de clase, E-type,
  P(Z > corte)) e `ik_io` (IK de la mediana: variograma del indicador del corte de la mediana con
  `model_domain` de la 4.1 y la dirección de los normal scores; gold `ik_cutoffs`,
  `ik_variograms`, `block_model_ik`, `ik_summary`, `reports/ik.md`, `make ik` ~1 min, assets
  Dagster). Página Estimación con capas "E-type IK" y "P(Au > corte)" (ley de corte del
  proyecto, 0.5 g/t); captura `docs/img/ik-probabilidad.png`. 833 tests, cobertura 100 %; `make pipeline` RUN_SUCCESS.
- **Resultados de la 4.4:**
  - Cortes: 9 por dominio. Primero se usaron cuantiles interpolados y colapsaban (QDP 5, SK 6
    cortes) por el límite de detección y por compósitos que promedian muestras en el límite
    (2.500 / 2.507 / 2.56 ppb). Ahora son valores de los datos separados al menos 5 % (`min_gap`)
    y, con el mínimo empatado (> 10 %), el resto se reparte sobre la parte no empatada.
  - E-type frente a OK en los mismos bloques (ppb): BX 1 019 / 999, CL 138 / 119, MB 177 / 170,
    QDP 32 / 31, SK 295 / 342. Volumen sobre 0.5 g/t (Mm³, IK frente a OK): BX 20.4 / 27.0,
    MB 24.8 / 22.1, SK 2.3 / 4.1, CL 0.7 / 0.5, QDP 0.6 / 0.4. (Cifras corregidas en la 5.3: la
    interpolación lineal de la última clase inflaba la probabilidad, 3.4 veces en CL.)
  - Relaciones de orden: 0 % de bloques corregidos (con pesos comunes solo las romperían los
    pesos negativos).
  - Algunos bloques que el OK estima quedan sin IK (SK 39 282 frente a 42 555): el variograma
    del indicador tiene otros alcances y el elipsoide de búsqueda cambia.
  - Mejoras posibles: IK completo (un variograma por corte); cambio de soporte de la
    distribución local antes de usarla en recursos (Fase 6).

- 2026-12-21: **cierre de la Fase 4** (rama `feat/4.5-bloques-3d`; diseño en
  `docs/superpowers/specs/2026-12-21-bloques-3d-design.md`). DoD: "modelo de bloques OK validado
  y visible (plantas, secciones, 3D)". `minetwin.viz.block_model3d` agrupa los bloques OK en las
  celdas de 20 m de los sólidos (ley media de los bloques estimados) y el visor 3D tiene un
  control "Modelo de bloques (OK)" (oculto / ≥ 0.3 / 0.5 / 1 / 3 g/t; ~6 800 celdas a 0.5 g/t).
  Captura `docs/img/visor-bloques.png`. 837 tests, cobertura 100 %.
  - Pendiente de proceso (saldado en la 5.3): en la 4.2–5.2 no se corrió el revisor independiente
    al cerrar; la revisión conjunta se hizo el 2026-12-22.

- 2026-12-21: **tarea 5.1 cerrada** (rama `feat/5.1-sgs`; diseño en
  `docs/superpowers/specs/2026-12-21-sgs-design.md`; ADR-028: Zarr con dimensiones
  `(block, realization)` porque el modelo es ralo). `configs/sgs.yaml` (`SgsConfig`, todo
  `[SUPUESTO]`), `minetwin.geostats.sgs` (normal scores desagrupados con despiking y tabla
  inversa con colas lineales, grilla de nodos 2 × 2 × 1 por bloque, reubicación de datos en
  nodos, plantilla de búsqueda anisótropa, núcleo numba con una realización por hilo, promedio a
  bloque) y `sgs_io` (`data/03_gold/block_model_sgs.zarr` ~240 MB, gold
  `block_model_sgs_summary`, `sgs_realizations`, `sgs_summary`, `reports/sgs.md`, `make sgs`
  ~6 min para 100 realizaciones con 16 hilos, assets Dagster). Página Estimación: la capa pasa a
  un selector con "SGS P50", "SGS P90 − P10" y "SGS P(Au > corte)"; captura
  `docs/img/sgs-incertidumbre.png`. Dependencias nuevas: xarray, zarr. 870 tests, cobertura
  100 %; `make pipeline` RUN_SUCCESS; `mkdocs build --strict` ok.
  - **Corrección de rendimiento:** el `try` del `solve` dentro del `prange` impedía a numba
    paralelizar (avisaba `NumbaPerformanceWarning`); el kriging de la 4.2 corría secuencial. Con
    `_solve` aparte, `make kriging` bajó de ~65 s a ~21 s y la SGS corre 16 realizaciones en el
    tiempo de una.
- **Resultados de la 5.1** (media SGS frente a desagrupada y OK, ppb; rango P10–P90 de la media
  del dominio entre realizaciones; **superados por la corrección de la 5.3**, ver más abajo):
  BX 1 052 (1 019 / 999; 986–1 117), CL 87 (78 / 119; 74–101),
  MB 158 (175 / 170; 153–162), QDP 53 (66 / 31; 49–56), SK 229 (204 / 322; 214–245).
  - Se fija en nodos ~40 % de los compósitos: con nodos de 5 m y compósitos de 2 m varios caen en
    el mismo (gana el más cercano) y, además, entre 20 y 26 % de los de BX, QDP y SK caía fuera
    de los bloques de su dominio y se descartaba. **Corregido en la 5.3** (ver más abajo).
  - La incertidumbre (P90 − P10) es mayor en las zonas ricas de BX (efecto proporcional).
  - Lejos de los datos los bloques toman la distribución global del dominio (parches uniformes en
    P50): es el comportamiento esperado, sin datos cerca no hay condicionamiento.

- 2026-12-21: **tarea 5.2 cerrada** (rama `feat/5.2-validacion-sgs`; diseño en
  `docs/superpowers/specs/2026-12-21-validacion-sgs-design.md`). `prepare_domain` extraída de
  `sgs_io` (sin cambio de resultados). `minetwin.geostats.sgs_validation` (estadísticos de
  histograma, direcciones principales de la 4.1, variogramas de las realizaciones frente al
  modelo, error de reproducción) y `sgs_validation_io` (vuelve a simular 10 realizaciones a
  soporte de nodo con semilla propia; gold `sgs_validation_histogram`,
  `sgs_validation_variogram`, `sgs_validation_summary`, `reports/sgs_validation.md`,
  `make sgs-validation` ~75 s, assets Dagster). `configs/sgs.yaml` gana el bloque `validation`.
  Página web "Simulación" (variograma por dirección con banda P10–P90, cuantiles por realización
  frente a N(0, 1) o a los datos desagrupados); captura `docs/img/sgs-variograma.png`.
  890 tests, cobertura 100 %; `make pipeline` RUN_SUCCESS.
- **Resultados de la 5.2** (normal scores a soporte de nodo; media / varianza; error del
  variograma como fracción de la meseta; **superados por la corrección de la 5.3**): BX +0.08 / 0.92 / 0.047, CL +0.08 / 0.95 / 0.065,
  MB +0.00 / 0.90 / 0.052, QDP −0.12 / 0.99 / 0.070, SK +0.08 / 0.97 / 0.053. El variograma se
  reproduce bien en todos los dominios (error < 7 %); la varianza queda algo bajo 1 (0.90–0.99) y
  la media de QDP algo bajo 0 (único aviso). En ley, el P90 simulado de MB y QDP queda bajo el de
  los datos (456 / 517 y 72 / 107 ppb): la cola alta queda bajo la desagrupada. (La causa que se anotó
  primero, la reubicación de datos, se probó en la 5.3 y no era: ver más abajo.)

- 2026-12-22: **tarea 5.3 cerrada** (rama `feat/5.3-recursos`; diseño en
  `docs/superpowers/specs/2026-12-21-recursos-design.md`). `configs/densities.yaml` y
  `configs/resources.yaml` (todo `[SUPUESTO]`), `minetwin.block_model.resources` (distancia a los
  sondajes, error de panel, categorías, curvas tonelaje-ley) y `resources_io` (gold
  `block_class`, `grade_tonnage`, `grade_tonnage_summary`, `probability_tonnage`,
  `reports/recursos.md`, `make resources`, assets Dagster). Web: página "Recursos" (toneladas, ley
  y onzas P10/P50/P90, curvas con bandas, certeza de superar el corte), capa "Categoría" en
  Estimación y, en el visor 3D, elección de la propiedad de los bloques (OK, P10, P50, P90,
  probabilidad, categoría). Con esto se cumple el DoD de la Fase 5. Capturas
  `docs/img/recursos.png` y `docs/img/visor-probabilidad.png`. 947 tests,
  cobertura 100 %; `make pipeline` RUN_SUCCESS (ahora con 2 pasos a la vez como máximo: con más,
  IK y SGS juntas dejaban ~1 GB libre en un equipo de 16 GB).
- **Resultados de la 5.3** (sobre 0.5 g/t, bloques clasificados, P50 y P10–P90):
  - 104.9 Mt (102.3–107.3) a 1.61 g/t (1.57–1.67), 5 436 koz (5 205–5 757). OK: 114.5 Mt a
    1.34 g/t, 4 943 koz. Fuera quedan 30 Mt sin clasificar (a más de 50 m de un sondaje) y 5 954
    bloques sin simular.
  - **Medido e Indicado: cero.** Con la regla habitual (±15 % al 90 % de confianza en la ley de un
    trimestre / un año) ningún bloque pasa: lo limita el error de los paneles, no la distancia
    (5 % y 24 % del tonelaje la cumplen). Con ±30 % habría 4.5 y 11.9 Mt. No se movió el umbral.
  - La banda (±5 % en onzas) mide solo la ley; la densidad supuesta (±10 %) ya pesa más.
  - Las onzas del OK caen fuera de la banda de la SGS en los cinco dominios (BX 3 279 frente a
    3 554–4 086; SK 376 frente a 249–293). Para la Fase 6 conviene llevar las dos estimaciones.
- **Correcciones a tareas anteriores hechas en la 5.3** (revisión independiente de la 4.2 a la 5.3,
  que no se había corrido, y comprobaciones propias; las que cambian números, con test):
  - **SGS con meseta ≠ 1** (la que mueve los números): el variograma de normal scores de la 4.1
    queda con meseta 0.81 (BX) a 1.12 (CL) y la transformación inversa supone varianza 1. Ahora se
    reescala (`unit_sill`). Onzas clasificadas 4 955 → 5 436 koz (+10 %).
  - **Datos fuera de los bloques:** los compósitos que el sólido dejó en otro dominio (BX 25 %,
    QDP 26 %, SK 20 %) no condicionaban la SGS; ahora sí (`NodeGrid.block` = −1). Efecto chico.
  - **Paneles:** Medido e Indicado dependían del origen de la grilla (eran 2 paneles y 1 panel,
    al borde del umbral). El error es ahora la mediana de 8 grillas y Medido exige Indicado.
  - **IK:** la cola de P(Z > corte) (arriba) y la comparación con el OK en bloques distintos.
  - **Kriging:** 300 bloques recalculados desde cero por el revisor dan lo mismo (≤ 4e-13).
  - **Web:** la caché no veía cambios de IK, SGS ni categorías; textos que atribuían toda la
    diferencia OK / SGS al suavizado.
- **SGS vigente** (media / desagrupada / vecino más cercano, ppb): BX 1 158 / 1 019 / 961, CL
  66 / 78 / 115, MB 169 / 175 / 160, QDP 48 / 66 / 39, SK 240 / 204 / 357. Varianza ns 0.83–1.01;
  error del variograma 4.8–6.9 %. Avisos: BX y CL salen del rango entre las dos referencias y la
  media ns de QDP es −0.12.
  - BX +14 % no es un error de código: el kriging simple de los mismos normal scores implica
    1 140 ppb y la inversa de N(0, 1) devuelve la media desagrupada. Los sondajes ricos corren la
    media ns ~+0.07 y la asimetría lo amplifica. Es una sensibilidad mayor que la banda.
  - La cola baja de MB que se anotó en la 5.2 venía de la meseta (P90 456 → 494; datos 517). La de
    QDP no (66 / 107): sus bloques están en zonas más pobres que la distribución desagrupada.

- 2026-12-22: **tarea 6.1 cerrada** (rama `feat/6.1-geometalurgia`; diseño en
  `docs/superpowers/specs/2026-12-22-geometalurgia-design.md`). `configs/geomet.yaml` (todo
  `[SUPUESTO]`; tarifa y umbral del As con referencia pública), `minetwin.geomet.recovery` (curva
  Rec–As, balance del concentrado, penalidad, `calibrate_recovery`) y `geomet_io` (As por OK con la
  variografía y el kriging de la Fase 4; gold `arsenic_models`, `block_geomet`, `geomet_summary`,
  `geomet_arsenic_bins`, `geomet_sensitivity`; `reports/geometalurgia.md`; `make geomet` ~75 s;
  assets Dagster). 989 tests, cobertura 100 %. Web: página "Geometalurgia", capas As / recuperación / penalidad en Estimación y
  recuperación en el visor 3D; captura `docs/img/geometalurgia.png`.
  - Ajuste de variogramas: los ejes de rotación quedan en caché (mismos modelos, menos tiempo).
  - El modelo ML de recuperación con datos sintéticos (PLAN §6 M7) pasa a la 7.1 (no se hizo: ver pendientes de la 7.1).
- **Resultados de la 6.1** (sobre 0.5 g/t, bloques clasificados):
  - OK: 4 943 koz contenidas → 4 193 recuperables (84.8 % del metal), As medio 542 ppm, penalidad
    0.98 USD/t. SGS P50: 5 436 → 4 671 koz (4 480–4 929), 85.9 %.
  - BX es la más castigada (As 768 ppm, 83.4 %). Cada 5 puntos de pendiente mueven ~3.6 puntos la
    recuperación, y cada punto del máximo, uno; ninguno tiene fuente propia.
  - El 31 % de las toneladas (48 % de las onzas) daría por separado un concentrado con más de 1 %
    As, donde la tarifa lineal no sirve. Mezclar no alcanza: todo junto queda en 0.98 % y BX en
    1.38 %. **Para la 6.2:** la venta del concentrado es un riesgo, no solo un costo.
  - **Con la SGS la recuperación sale optimista (~1 punto):** el As es fijo entre realizaciones y no
    acompaña al Au (MB: 168 ppm frente a 289 con OK). En la penalidad pesa más (0.79 frente a 0.98 USD/t; QDP
    0.09 frente a 0.47). Para As y penalidad vale más el OK. Lo corregiría una cosimulación Au–As.
  - 46 642 bloques con Au (CL 98.5 %, QDP 7 %) usan la media desagrupada de As de su dominio (8 y
    63 ppm, bajo la referencia de 100: no cambia su recuperación).

- 2026-12-22: **tarea 6.2 cerrada** (rama `feat/6.2-valor-bloque-pseudoflow`; diseño en
  `docs/superpowers/specs/2026-12-22-valor-bloque-pseudoflow-design.md`, ADR-029).
  `configs/economics.yaml` (precio, venta, costos y talud, todo `[SUPUESTO]`), `minetwin.economics`:
  `pit_optimization` (pseudoflow propio en numba, igual al flujo máximo de scipy), `block_value`,
  `terrain` y `pit_io`; gold `block_value`, `pit_scenarios`, `pit_sensitivity`, `pit_surface`;
  `reports/rajo.md`; `make pit` (~50 s); asset `open_pit`. Web: página "Rajo", captura
  `docs/img/rajo.png`. 1 063 tests, cobertura 100 %.
  Falta para el DoD de la Fase 6: el rajo dentro del visor 3D (con los anidados de la 6.3).
- **Resultados de la 6.2** (2 750 USD/oz, talud 45°; sin descontar ni restar inversión):
  - Rajo OK: 115.5 Mt de mineral, estéril/mineral 6.1, 3 544 koz recuperables, 3 882 MUSD. Rajo SGS:
    96.0 Mt, 6.8, 2 976 koz, 3 083 MUSD (P10–P90 2 733–3 491). El rajo OK evaluado con la SGS vale
    2 579 MUSD: conviene diseñar con la media de la SGS.
  - Si el concentrado con más de 1 % As no se vende: 1 050 MUSD (OK) y 626 (SGS).
  - Lo que más pesa es el precio (SGS: 2 100 USD/oz → 1 594 MUSD), después el talud (40° → 2 184).
  - La SGS da menos que en la 5.3 porque el rajo fija el destino con la media: sobre 0.5 g/t quedan
    4 070 koz, contra 5 436 eligiendo en cada realización.
- **Errores que encontró la revisión independiente de la 6.2** (corregidos, con test): el cono de 8
  bancos daba un talud real de ~47° (valor 6–8 % inflado); los contactos del terreno podían
  hundirlo; la refinación se cobraba sobre onzas no pagables.
- **Pendientes de datos de la 6.2:**
  - Sin topografía: el terreno sale de 74 plataformas (error medio 44 m) y se sube donde un sondaje
    cortó roca más arriba (1 917 muestras de 34 sondajes; quedan 62 puntos de contacto).
  - Dos plataformas contradicen a un sondaje vecino (hasta 92 m): revisar 07QD-487 y 07QD-450 frente
    a la plataforma de 07QD-473/482/486 y 08QD-510, y la de 08QD-531.
  - Ejes: X ≈ 6.71 M e Y ≈ 2.53 M sugieren Este y Norte intercambiados (Q13), y de eso depende la
    dirección de los sondajes. La coincidencia entre sondajes vecinos no distingue una opción de
    otra (ni de giros de control): se mantiene la convención actual hasta que lo aclare la fuente. *Reemplazado por el ADR-047.*
  - Sin fuente: densidades de BX y SK (±10 % mueve ±470 MUSD), pagable, tratamiento y flete.

- 2026-12-23: **tarea 6.3 cerrada** (rama `feat/6.3-rajos-anidados-van`; diseño en
  `docs/superpowers/specs/2026-12-22-rajos-anidados-van-design.md`, ADR-030). `configs/mine_plan.yaml`
  (capacidades, inversión, riesgo de precio, todo `[SUPUESTO]`), `minetwin.economics`: `schedule`
  (programa anual en numba), `npv` (VAN, TIR, trayectorias de precio) y `plan_io`; gold
  `nested_pits`, `mine_plan`, `plan_summary`, `npv_distribution`, `plan_sensitivity`, `plan_surface`;
  `reports/plan_minero.md`; `make plan` (~80 s); asset `mine_planning`. Web: página "Plan y VAN", rajo
  por fases en el visor 3D, capturas `docs/img/plan-van.png` y `rajo.png`.
- **Resultados de la 6.3** (2 750 USD/oz, 5 %, planta 5 Mt/año, mina 50 Mt/año, inversión 718 MUSD; antes
  de impuestos):
  - SGS: 47 Mt, 2 099 koz, VAN base 825 MUSD, TIR 16.3 %. Con ley y precio inciertos: P50 469 (P10–P90
    −772 a 2 930) y 36 % de casos con VAN negativo. OK: base 1 135, P50 206, 44 %.
  - El precio explica el 99 % de la varianza; la ley, el 1 %.
  - Sin vender el As alto no hay proyecto: −140 (OK) y −341 MUSD (SGS).
  - El plan llega hasta el factor de ingreso 0.80 (SGS) y 0.65 (OK), no hasta el rajo de la 6.2.
  - Sensibilidad (SGS): precio 2 100 → 140 y 3 350 → 1 488; 6 o 20 bancos por año → 593 y 971.
- **Corregido durante la 6.3** (con test): la planta se pagaba varios años antes del primer mineral; ahora se
  construye en paralelo al destape. La revisión independiente encontró que los bancos por año, sin
  fuente, eran un supuesto decisivo no declarado, textos que confundían VAN negativo con pérdida y un
  corte de año injustificado.
- **Pendientes de la 6.3:** sin acopios, impuestos ni costos fijos por año; el plan no se adapta al precio;
  la volatilidad es de precios nominales; el último precio (3 821 USD/oz) supera el base.

- 2026-12-23: **tarea 6.4 cerrada** (rama `feat/6.4-precios`; diseño en
  `docs/superpowers/specs/2026-12-23-precios-design.md`, ADR-031). `configs/prices.yaml`,
  `minetwin.economics.prices` (lectura, promedios y contraste) y `prices_io` (descarga, tablas y avisos);
  gold `gold_price_monthly` (antes la escribía `contrast`), `price_summary`, `price_crosscheck`,
  `price_sources`; `reports/precios.md`; `make prices`. Dagster: `price_files` es el único asset que usa
  la red, fuera de `pipeline`; job `precios`, el día 5 de cada mes. Web: página "Precio del oro",
  captura `docs/img/precio-oro.png`. 1 184 tests, cobertura 100 %.
- **Resultados de la 6.4:**
  - Último precio 3 821 USD/oz (2026-11); promedio de 5 años 2 759: el precio base de 2 750 sigue
    vigente (−0.3 %). El último precio y el promedio de 1 año (4 434) superan el caso alto de la
    sensibilidad (3 350).
  - Pink Sheet y Cochilco difieren a lo más 0.8 % en el oro y 1.7 % en la plata en 2005–2024. Hay cinco
    meses sobre 2 %, todos de los años ochenta (el mayor, oro 1980-12: −9.7 %).
  - LBMA rechaza clientes automáticos y pide licencia; el Banco Central de Chile pide cuenta y token.
- **Errores que encontró la revisión independiente de la 6.4** (corregidos, con test): una planilla con
  historia perdida, huecos o meses repetidos reemplazaba a la vigente; algunas fallas de lectura de
  Cochilco botaban toda la descarga; la web no avisaba si las fuentes no coincidían.
- **Pendientes de la 6.4:**
  - Desde junio de 2025 el Banco Mundial publica precio spot en vez de la fijación de Londres, y
    Cochilco llega a 2024-12: ese tramo no tiene contraste.
  - La programación solo corre con el stack levantado. No se probó en Docker local; la CI verifica que
    el stack levante, no una corrida de `precios`.

- 2026-12-23: **cierre de la Fase 6** (rama `feat/6.5-panel-ejecutivo`; diseño en
  `docs/superpowers/specs/2026-12-23-panel-ejecutivo-design.md`). Página "Resumen", la primera de la
  web: cuatro cifras, alertas calculadas y figuras de VAN, onzas por categoría, oro por año y precio.
  Lógica en `minetwin.viz.overview`; captura `docs/img/resumen.png`. No calcula tablas nuevas.
- **Sensibilidad de precio hasta 4 400 USD/oz** (decisión del usuario, 2026-12-23; antes 3 350). El caso
  base no cambió. Con 4 400 y leyes de la simulación: VAN 2 731 MUSD (base 825), TIR 20.8 %, 20 años de
  operación, rajo anidado 1.15.
- **Errores que encontró la revisión independiente del panel** (corregidos, con test): decía "Sin
  alertas" aunque faltaran las tablas para revisarlas, y los tests no comprobaban las cifras.
- **Pendientes del panel:** alertas de planta y talud (Fase 10).

- 2026-12-23: **tarea 7.1 terminada** (rama `feat/7.1-casos-ml`; diseño en
  `docs/superpowers/specs/2026-12-23-casos-ml-design.md`, ADR-032). `minetwin.ml` (`features`,
  `spatial_cv`, `evaluate`, `boosting`, `grade`, `domains`, `anomalies`, `ml_io`), `configs/ml.yaml`,
  `make ml` (~2.5 min), nueve tablas gold `ml_*`, `reports/ml.md`, asset Dagster
  `machine_learning` y página "ML Lab" (captura `docs/img/ml-lab.png`). Dependencias: LightGBM y
  scikit-learn; las imágenes de Docker instalan `libgomp1`.
- **Resultados de la 7.1** (media de 5 repartos, bloques de 200 m fuera):
  - Ley de Au desde Ag, As, Cu, Zn, roca y dominio: R² 0.56 (0.65 al azar) y AUC 0.93 a 0.5 g/t. El
    kriging con los mismos grupos baja de 0.71 a −0.03. Agregar la posición no ayuda fuera del bloque.
  - Límites: la mitad de la prueba tiene un dato a menos de 81 m. A más de 200 m el R² es 0.10 y el
    sesgo +27 %: ordena las leyes, pero no acierta su valor. Por dominio el sesgo va de −25 % a +73 %.
  - Dominio: 68 % de acierto promedio por clase; QDP y SK se confunden. Hay 42 tramos (834 m) donde la
    geoquímica contradice el logueo; 16 están en sondajes con coordenadas sospechosas, sobre todo
    08QDR-566 y 08QPD-012.
  - Anomalías: la lista combinada halla el 68 % de los errores de unidad de Au, pero solo el 3 % de los
    intercambios Au–As y el 6 % de las comas corridas.
- **Errores que encontró la revisión independiente de la 7.1** (corregidos, con test): "lejos de los
  datos" prometía más de lo que mide el esquema de bloques, el sesgo del ML no se comentaba, un dominio
  ausente del entrenamiento se avisaba como mal logueado y 15 de 21 mutaciones pasaban los tests.
- **Pendientes de la 7.1:**
  - Modelo de recuperación sobre datos sintéticos (PLAN §6 M7): no se hizo. Sin ensayos metalúrgicos
    solo aprendería la curva supuesta en la 6.1.
  - Validar con una franja sin datos entre bloques y corregir el sesgo: hecho en la 7.4.

- 2026-12-23: **Q12 fuera de la estimación** (rama `fix/q12-excluir-sospechosos`, ADR-033), por decisión
  del usuario. `intervals_merged` agrega `for_estimation`; EDA, contactos, sólidos, compósitos, contraste
  y terreno usan `estimation_intervals`. Se rehizo todo desde la EDA. Efecto (antes → después):
  - Recurso inferido sobre 0.5 g/t (SGS, P50): 104.9 → 92.5 Mt; 1.61 → 1.56 g/t; 5 436 → 4 631 koz.
  - Rajo base (SGS): 96.0 → 73.3 Mt; 2 976 → 2 329 koz recuperables; 3 083 → 2 588 MUSD.
  - Plan base (SGS): VAN 825 → 568 MUSD, TIR 16.3 → 12.6 %, 12.3 → 9.2 años. Con precio y ley: P50
    469 → 253 MUSD y VAN negativo 36 → 42 %. Con el oro a 4 400: 2 731 → 2 389 MUSD.
  - Terreno: el error al predecir una plataforma con las demás baja de 44 a 34 m.
  - CL queda con 63 compósitos de 2 m y sin variograma: sus bloques no se estiman.
  - ML: ley R² 0.56 → 0.57 con bloques. El sesgo baja en QDP (−25 → −12 %), BX (−19 → −13 %) y MB
    (−11 → −8 %). CL, que tenía +73 %, ya no se evalúa: sin variograma queda fuera de la comparación.
    El acierto de dominio baja de 68 a 51 % solo por CL: sin él es 64 %, igual que antes.
- **Error que apareció al rehacer** (corregido, con test): el caso de dominio avisaba tramos mal
  logueados en sondajes sin ensayos de Ag, As, Cu ni Zn (07QDR-480, 05QD-202 y 07QD-505). Quedan 21
  tramos (299 m) para revisar.

- 2026-12-23: **tarea 7.2** (rama `feat/7.2-mlflow-api`, ADR-034; diseño en
  `docs/superpowers/specs/2026-12-23-mlflow-api-design.md`).
  - `make ml-track` corre los tres casos y registra parámetros, métricas, reporte, figura y modelo de ley
    en MLflow. En Dagster lo hace el asset `ml_grade_model` si existe `MLFLOW_TRACKING_URI`.
  - API en `api/` (servicio `api` de Docker, puerto 8080; `make api` sin Docker, 8081): `GET /health`, `GET /ml/models` y
    `POST /ml/predict/au`, con rango P10–P90, sesgo del dominio, avisos y versión. Errores RFC 7807.
  - La API sirve la versión con el alias `champion`; una versión peor queda registrada sin reemplazarla.
  - ML Lab suma "Probar el modelo" y las versiones registradas; sin la API lo dice y sigue funcionando.
  - `ml_grade_intervals` agrega `bias`, `bias_uncapped` y `widening`. Las demás tablas y `reports/ml.md` no cambian.
  - Con los datos reales: R² 0.59 con bloques sobre todos los compósitos (0.57 sobre los que el kriging
    también alcanza). Responde 1 000 muestras en 0.2 s.
  - **La revisión independiente corrigió:** el reporte que se sube a MLflow nombraba sondajes; con datos
    que faltan el rango no valía (ahora se exige la muestra completa); un MLflow colgado frenaba las
    predicciones; había respuestas 500 sin formato; el rango de los elementos era global (ahora por
    dominio) y no se decía que el Au es con tope. Contra el Au sin tope el sesgo es mayor (QDP −23 %).
  - Modelo registrado en el MLflow del usuario (versión 1), servido por la API en Docker. Al hacerlo
    apareció un error: la ruta de un modelo registrado desde Windows no existía en el contenedor Linux.

- 2026-12-23: **tarea 7.3** (rama `feat/7.3-dvc`, ADR-035; diseño en
  `docs/superpowers/specs/2026-12-23-dvc-design.md`).
  - `dvc.yaml` con 25 etapas de raw a gold, generado por `make dvc-yaml`. `make repro` rehace solo lo que
    cambió. Los datos crudos y las fuentes públicas entran por `raw.dvc` y `external.dvc`.
  - **Comprobado con los datos reales:** un clon limpio que solo recibió los crudos y las fuentes públicas
    rehízo las 25 etapas en unos 20 min. 104 de las 106 salidas tienen la misma huella; las otras dos son
    las bases DuckDB, que cambian de bytes en cada corrida pero tienen las mismas filas.
  - En CI, el trabajo `dvc` corre `make dvc-smoke`: DVC de verdad sobre un proyecto sintético.
  - MLflow en Docker usa un solo proceso y sin ejecutor de trabajos: baja de 2.5 a 0.4 GB. El equipo del
    usuario tiene 16 GB y el recálculo, con el stack levantado, llega a ocupar toda la memoria física.
  - Errores que aparecieron, con test: en Dagster, dbt no dependía de `silver_duckdb` y podía leer la
    base anterior; las tablas de dbt cambiaban de orden en cada corrida; `make bronze` y `make silver`
    fallaban en Windows al guardar su salida en un archivo; sin `WEB_PORT` en `.env`, la web salía en un
    puerto al azar.
  - **La revisión independiente corrigió:** la SGS podía repetirse con el kriging compilado viejo (caché de
    numba); faltaban avisos sobre lo que borran `repro` y `checkout` y sobre `commit` sin etapa; los
    tests no veían claves olvidadas en ramas que los datos sintéticos no recorren.
  - **Pendiente del usuario:** elegir el remoto privado (`make dvc ARGS="remote add --local -d …"`);
    mientras tanto la única copia versionada es la caché de su equipo.

- 2026-12-23: **tarea 8.1** (rama `feat/8.1-postgis-api`, ADR-036). Gold en PostGIS y API de datos.
  - `minetwin.serving`: 14 tablas (887 662 filas, 143 MB) que se reemplazan en una transacción en unos
    20 s. `make load-postgis` o el asset `serving_database`.
  - API: sondajes, compósitos, variogramas, bancos y secciones, recursos, VAN y casos económicos. Con los
    datos reales las consultas toman entre 5 y 50 ms, y 200 bancos pedidos de a 60 responden sin errores.
  - Un caso económico toma cerca de 1 s (unos 10 s el primero tras reiniciar). Con los supuestos vigentes
    repite el VAN del pipeline: 568 MUSD.
  - El plan guarda dos tablas gold más (`plan_case_blocks`, `plan_case_benches`): un caso se resuelve sin
    el modelo de bloques.
  - Errores que aparecieron, con test: carga y lectura simultáneas se bloqueaban entre sí; un proyecto sin
    ningún plan que pague no se podía cargar.
  - **La revisión independiente corrigió:** un corte de la base dejaba casos colgados que llenaban la cola;
    se podía cargar un plan hecho con otros `configs/`; `cutoff` excluía los bloques iguales al umbral;
    un carácter nulo daba 500; los registros mostraban las variables de cada error, con la contraseña.
  - Queda fuera: `/plant/stream` (Fase 10) y `kpi_snapshot` (se decide en la 8.2).
- 2026-12-24: **tarea 8.2** (rama `feat/8.2-web-api`, ADR-037; diseño en
  `docs/superpowers/specs/2026-12-24-web-api-design.md`). La web pide todo a la API y no lee `data/`.
  - `minetwin.viz.datasets`: un conjunto de tablas por página, guardado en la base como Parquet. La API los
    entrega en `/datasets`. La base pasa de 143 a 170 MB y la carga toma unos 24 s.
  - La página del plan tiene "Prueba otros supuestos": rehace el plan con otro precio, costos, inversión, tasa
    o capacidades y lo compara con el vigente, en unos 3 s.
  - En Docker la web no monta `data/` y espera a la API. Sin Docker, `make web` requiere `make up` y
    `make load-postgis`.
  - `kpi_snapshot` no se crea: el panel usa los mismos conjuntos que las demás páginas.
  - **La revisión independiente corrigió:** el job mensual de precios no cargaba la base, así que la web se
    quedaba con precios viejos; `serving_database` no esperaba a todas las tablas que lee; el visor mostraba
    un error técnico si se cortaba una descarga; en precisión simple desaparecían bloques justo en el umbral
    de probabilidad; un caso podía compararse con un plan anterior a la última carga.
  - **Para la 8.3:** la web ocupa unos 0.8 GB de memoria (350 MB son librerías), justo para un plan gratuito
    de 1 GB. La primera visita tras arrancar tarda entre 10 y 13 s; las siguientes, entre 1 y 2 s.
- 2026-12-24: **tarea 4.5** (rama `feat/4.5-estimacion-qdp-sk-cl`, ADR-039; diseño en
  `docs/superpowers/specs/2026-12-24-estimacion-qdp-sk-cl-design.md`). Cierra los pendientes de la 4.3.
  - El variograma de la ley (Au y As) se deduce del de sus normal scores (`variography.grade_model`): mismos alcances,
    meseta = varianza, sin el ruido de desempatar las leyes repetidas. Error cuadrático lejos de los datos: SK −5 a
    −6 %, BX −2 a −3 %, QDP −1 a −4 %, MB igual. Cerca casi no cambia, salvo MB (−6 %).
  - Sin bloques OK negativos y con 2 292 bloques más, que también se simulan.
  - OK / vecino más cercano: BX +7 %, MB +8 %, QDP −22 %, SK −12 %. En BX y SK no es concluyente. En QDP el
    muestreo solo no lo explica (P5–P95 de −38 a −6 %) y en MB queda al límite (+1 a +16 %).
  - Sin su sondaje, el kriging no le gana a la media en QDP (−12 %) ni en SK (−19 %); sin la plataforma, en ningún
    dominio. La web y el reporte lo dicen.
  - CL y NR quedan sin ley y los rajos los tratan como estéril (4 496 bloques).
  - Probado y descartado: bordes blandos con MB, limitar a 30 m las leyes sobre el P98 y kriging simple.
  - Recursos sobre 0.5 g/t: 92.4 Mt y 4 646 koz (SGS), 4 310 koz (OK). Plan: VAN 300 → 287 MUSD y TIR 9.0 % (SGS),
    P50 46 (P10–P90 −947 a 1 438), negativo 48 %; OK 654 → 594. Con el oro a 4 400 USD/oz, 1 512.
    Los rajos de factor 0.55 a 1.05 siguen casi empatados (263 a 287).
  - **La revisión independiente corrigió:** la pepita inflada por los empates (QDP 63 → 20 %), el intervalo de
    muestreo sin reflejar y textos que exageraban o decían al revés el sesgo condicional.
  - **Pendientes:** la SGS usa normal scores con ese ruido de desempate y puede quedarse corta en continuidad en QDP y
    MB; kriging simple si QDP o SK llegan a importar.

## Decisiones del usuario (2026-12-16)
Respuestas a las dudas de la 2.4 y a los pendientes con el profesor (reglas de silver: ADR-024):
- EDA: censurados como DL/2, sin desagrupar Carbonates/QDP y rango de celdas hasta 300 m se dejan
  como están. N.R es un dominio más. Tope P99.5 en Coarse-clastic y QDP (`configs/eda.yaml`).
- Valores de 10 000 ppm (As, Zn, Cu): vienen capeados por el laboratorio (`upper_limit_ppm`); el
  reporte de la EDA los cuenta por dominio.
- Q11: el dip positivo significa hacia abajo → `positive_dip_is_down: true` (silver guarda
  −|dip|, `upward` marca el original). Con eso **0 sondajes suben sobre el collar** (antes 36).
- CRS: los sondajes son **sintéticos** (*reemplazado el 2026-12-26: son la base de un curso universitario*); no hay CRS real (`crs: null`, grilla local). El contraste
  sitio-específico de la 2.5 no aplica.
- Q6: de cada grupo de ensayos con el mismo intervalo se conserva **una muestra elegida al azar**
  (`duplicate_samples_seed: 20261216`) y queda anotado en la cuarentena y en el reporte de calidad.
  Assay: 33 966 → 34 204 filas; Q6 en cuarentena 493 → 255.
- Q14: 08QD-565 54.44–82.29 m es brecha de mármol (`description_overrides`) → Breccia.
- Densidades: no hay dato; se usarán valores **referenciales** `[SUPUESTO]` cuando se necesiten
  (Fase 6, `configs/` de la fase que las use).
- **Hay permiso para publicar** el dataset y sus derivados: la demo pública puede usar los datos
  reales (no hace falta `data/public/` anonimizado, PLAN §3.4).
- Efecto en gold: Au ponderado por dominio (dbt) Breccia 1498 → 1492, Skarn 474 → 473,
  Carbonates 168 → 166; 35 141 segmentos en `intervals_merged`.

## Bloqueos / notas
- Nuevo ADR → siguiente número libre (hoy 041); agregarlo a `docs/adr/index.md` y al `nav` de `mkdocs.yml`.
- Material for MkDocs llega a fin de vida el 2027-05-05: migrar a Zensical antes (ver ADR-017).
- El target `anonymize` del `Makefile` (PLAN §3.4) no hace falta: hay permiso para publicar. Sensor de Dagster sobre `data/00_raw/` (PLAN §9.1) pospuesto
  (ADR-022): el check bloqueante cubre los crudos modificados.
- `data/00_raw/` está en solo lectura y se puebla con `make raw` (se niega si ya tiene datos). Si el profesor
  entrega una versión nueva del dataset: vaciar `data/00_raw/`, `make raw ARCHIVE=<zip>` con el zip nuevo, y la
  regeneración del manifiesto queda registrada en este archivo.
- El init SQL de Postgres solo corre con el volumen vacío: si cambia, `docker compose down -v` (borra datos).
- 2026-12-24: **tarea 6.5** (rama `feat/6.5-impuestos-costos-fijos`, ADR-038; diseño en
  `docs/superpowers/specs/2026-12-24-impuestos-costos-fijos-design.md`). El plan paga impuestos y costos fijos.
  - `minetwin.economics.taxes`: royalty minero (ley 21.591, con su límite de carga), renta de 23 %, depreciación
    acelerada y pérdidas que se arrastran. Si la planta no se llena se paga igual todo el gasto general y
    el 30 % del costo de planta. El plan se elige por su VAN después de impuestos.
  - SGS: VAN 568 → 300 MUSD (501 antes de impuestos), TIR 12.6 → 9.4 %. Con ley y precio inciertos: P50 253 →
    73 (P10–P90 −904 a 1 448) y VAN negativo 42 → 47 %. OK: 984 → 654 MUSD, P50 −140, VAN negativo 55 %.
  - Con el oro a 4 400 USD/oz: 2 389 → 1 528 MUSD. Sin vender el As alto sigue sin haber proyecto.
  - **El plan óptimo es casi un empate:** los rajos de factor 0.55 a 1.05 valen entre 272 y 300 MUSD (SGS). Un
    cambio mínimo hace saltar de 37 Mt en 9.5 años a 62 Mt en 14.5. La web lo dice.
  - Las trayectorias de precio suben de 1 000 a 20 000: antes el VAN mediano se movía unos 40 MUSD por azar.
  - Web: sección "Adónde va el dinero" y rótulos después de impuestos. API: `npv_pretax_usd` y `taxes_usd`.
  - **La revisión independiente corrigió:** el límite de carga del artículo 8 sí se alcanza y no estaba; el
    royalty no se probaba dentro del plan; el último año ignoraba el ritmo de bancos; la web mezclaba montos
    con y sin descontar.
  - **Pendientes:** acopios; un plan que se adapte al precio; los rajos se optimizan sin impuestos.
- 2026-12-24: **tarea 7.4** (rama `feat/7.4-validacion-ml`, ADR-040; diseño en
  `docs/superpowers/specs/2026-12-24-validacion-ml-design.md`). Hasta dónde sirve el modelo de ley y su sesgo.
  - La predicción lleva un factor único (≈ 1.05) que iguala la media en el entrenamiento: el sesgo pasa de −7 a −2 % con
    el mismo error (R² 0.59 en bloques vecinos). Versión 2 del modelo en el MLflow del usuario, servida por la API.
  - Con una franja sin datos de 100 m el R² baja a 0.55; con 200 m, a 0.43, con sesgo −32 % y el rango P10–P90 en
    74 %. Quitar la misma cantidad de datos por bloques al azar deja 0.51: cerca de la mitad de la caída no es distancia.
  - Tres bloques tienen la mitad del oro. El sesgo es −20 % en ellos y +16 % en el resto; sin ellos la franja casi no
    baja el R² (0.61 a 0.59).
  - Contra el Au sin tope el sesgo es −9 % (QDP −19 %, SK −13 %). Corregir por dominio sube el error 6 %: no se aplica.
  - Tablas nuevas `ml_grade_buffer` y `ml_grade_bias`; dos figuras en ML Lab. `make ml` tarda unos 4.5 min.
  - **La revisión independiente corrigió:** decía que el sesgo "cabe en el azar" cuando parte es del objetivo gamma; el
    control por sondajes exageraba el efecto de la distancia; no se miraba el Au sin tope; el reporte se caía si una franja
    dejaba un grupo sin datos; 9 de 17 mutaciones pasaban los tests.
  - **Pendiente:** completar ensayos sin tope necesitaría un modelo entrenado sin tope o con una corrección propia.
- 2026-12-24: **tarea 10.1** (rama `feat/10.1-planta`, ADR-041; diseño en
  `docs/superpowers/specs/2026-12-24-planta-design.md`). Sensor virtual de sílice con datos públicos (CC0) de una flotación de
  hierro, sin relación con el proyecto aurífero.
  - Modelo principal: lineal, solo con ensayos anteriores. R² 0.43 en 2 030 horas, entrenando siempre con el pasado; repetir el
    último ensayo da 0.29 (−19 % de error cuadrático). Con 4 h de atraso del laboratorio baja a 0.11.
  - Sumar los 19 sensores no mejora: +9 % de error cuadrático en el lineal y +1 % en los árboles (rango −2 a +5 %).
  - Dos trampas medidas: usar el hierro del mismo ensayo (0.69) y además mezclar las horas (0.75).
  - `make plant`, tablas `plant_*`, `reports/planta.md`, página "Planta" con replay y `GET /plant/stream` (SSE). DVC: 26 etapas.
  - PSI propio en vez de Evidently.
  - **La revisión independiente corrigió:** el reporte anunciaba un cambio del proceso que ya existía dentro del entrenamiento
    (se agregó un control); atribuía a mezclar las horas lo que viene del hierro; no decía que el rango P10–P90 cubre 85 % con
    sílice baja y 70 % con alta; una transmisión lenta ocupaba su lugar por horas; 4 mutaciones pasaban los tests.
  - **Pendientes:** el atraso real del laboratorio no se conoce `[SUPUESTO: 1 h]`; calibrar el rango por nivel; un cliente que
    deja de leer el replay y se corta deja un `error_inesperado` en el registro, sin otro efecto.
- 2026-12-25: **tarea 11.1** (rama `docs/11.1-comunicacion`, ADR-042; diseño en
  `docs/superpowers/specs/2026-12-24-comunicacion-design.md`). El proyecto contado para quien no estuvo.
  - `docs/informe.pdf`: memoria de cálculo de 10 páginas en LaTeX. `docs/methodology/`: ocho páginas. README y portada con
    resultados, límites y capturas al día.
  - Las cifras se citan por nombre y salen de gold: tras un recálculo, `make cifras` y `make informe`. Un test falla si
    `docs/cifras.json` difiere de gold y otro si el PDF quedó atrasado. **Hay que releer las frases que citan lo que cambió.**
  - Sin cambios en gold ni en DVC.
  - **La revisión independiente corrigió:** los textos decían "probabilidad de perder dinero" cuando es de un VAN negativo (con
    2 100 USD/oz el VAN es negativo y la TIR, +2.1 %); la media de MB y QDP figuraba como defendible; no se decía que
    decir siempre "mármol" acierta tanto como los sólidos (64.4 contra 63.6 %); la simulación no se compara con otra librería;
    la mitad de la caída del R² con 200 m sin datos es por entrenar con menos; en GitHub las páginas mostraban nombres en
    vez de números.
  - **Pendientes:** el panel que decide Indicado supone 2.2 Mt/año (`configs/resources.yaml`, de la 5.1) y el plan procesa 5: con
    un panel de 5 Mt el error bajaría y algún bloque podría pasar a Indicado. Video y publicación de la Fase 11, para después
    de publicar.
- 2026-12-25: **tarea 11.2** (rama `feat/11.2-revision-web`, ADR-043). Revisión final de la web.
  - Memoria tras recorrer las 15 páginas: de unos 735 a 285 MB. Primera visita: Resumen de 9.4 a 1.6 s, Visor de 10.1 a 2.8 s.
  - Las librerías de cálculo se importan donde se usan; el visor baja celdas ya agrupadas en vez de los bloques; la imagen de la web
    limita la memoria que retiene el asignador y arranca con `web/serve.py`.
  - Los 20 módulos de cálculo tocados son iguales salvo dónde importan (comparados por su árbol sintáctico), y DVC no vio
    cambios en los datos: las etapas se registraron con `dvc commit`, sin recalcular.
  - Aspecto: el menú del visor escondía cinco páginas tras un "View 5 more"; miles con espacio en todos los ejes; "—" en vez de "None"
    en las tablas; en el celular las barras de herramientas ya no tapan leyendas ni textos.
  - **Requiere `make load-postgis`** en una base cargada antes.
  - **Pendientes:** en el celular, las plantas y secciones quedan chicas dentro de una figura alta. Q13 (Este y Norte quizá
    intercambiados) sigue abierto, y se nota en los rótulos de los ejes.
- 2026-12-25: **tarea 9.1** (rama `feat/9.1-simulador-economico`, ADR-044). Frontend nuevo y simulador económico.
  - Un caso económico pasa de 2–5 s (12 s el primero) a unos 0.3 s: el flujo y los impuestos de cada plan están compilados y la
    API prepara el caso vigente al arrancar. El plan es el mismo: se recalculó y sus tablas difieren en 1e-15.
  - Palanca nueva `metal_factor` (oro que se vende: ley y recuperación). El resultado trae las partidas descontadas y las de
    cada año.
  - `configs/sources.yaml`: 24 supuestos con su origen (3 por ley, 13 con referencia, 8 sin fuente), en
    `GET /economics/assumptions`. Se comprobaron en línea los comunicados de Fenix y Spanish Mountain y las leyes; el informe
    técnico de Fenix (refinación, costo por profundidad, construcción) se cita por lo anotado en la 6.2 y la 6.3.
  - `frontend/`: página `/economia` con la respuesta, palancas, hallazgos, cascada, flujo anual, precio de equilibrio (unos
    2 342 USD/oz en el caso base) y lo que más pesa. Servicio `frontend` en el puerto 3001 y trabajo propio en la CI.
  - Revisión independiente: el cálculo compilado da lo mismo que el anterior (1 160 evaluaciones sintéticas). Corregido lo que
    encontró en la página: explicaba mal una pérdida con TIR positiva, un aviso de error quedaba pegado, se mezclaban el
    resultado anterior y los supuestos nuevos, el proxy aceptaba pedidos de otros sitios y los casos guardados por versiones
    viejas daban error 500.
  - **Pendientes:** los logos de las fuentes, solo si sus dueños lo permiten. El tamaño de la planta (5 Mt/año) sale de la regla de
    Taylor para ~100 Mt, pero el plan procesa 38: con esa cantidad la regla da unas 2.4. El informe de Fenix de 2019 no está
    en línea; se enlaza su anuncio.
- 2026-12-25: **tarea 9.2** (rama `feat/9.2-portada-3d`, ADR-045). Portada: recorrido del yacimiento en cinco preguntas.
  - `GET /scene` y `GET /scene/{capa}`: sondajes, rocas, celdas sobre la ley de corte y terreno con el rajo, en metros desde un
    origen, desde las tablas que ya usa la web (no hay que recargar la base). Sus cifras son las publicadas: 264 sondajes, 68 321 m,
    4.6 millones de onzas.
  - `frontend/`: caja con coordenadas, brújula, excavación animada, y en cada paso las cifras con su origen. El paso queda en la
    dirección (`/?paso=3`). Si el 3D falla, el texto sigue y se puede reintentar.
  - Revisión independiente: la portada no decía que los sondajes son sintéticos ni que todo el recurso es Inferido; dibujaba celdas sin
    clasificar o sobre el terreno y los 6 sondajes sospechosos que caían en la vista; en ventanas angostas se redibujaba sin
    parar, y en el celular atrapaba el desplazamiento. Corregido. El encuadre se calcula según el tamaño de la vista.
  - **Pendientes:** el este y el norte quizá están intercambiados (Q13); la portada lo dice.
- 2026-12-25: **tarea 9.3** (rama `feat/9.3-variografia`, ADR-046). Página de variografía.
  - Paso nuevo `variography_views` (`make variography-views`, 25 s): variograma en 12 azimuts y mapas en los dos planos verticales del
    modelo. Las tablas del ajuste no cambian (idénticas byte a byte).
  - `GET /variography` y página `/variografia`: elipsoide que se gira sobre su roca, variograma en esa dirección y en vertical, y tres
    mapas con el contorno del modelo. Avisa si el alcance es extrapolado (sobre 200 m) o si el parecido se pierde en los primeros metros.
  - **Requiere `make load-postgis`** en una base cargada antes.
  - Revisión independiente: el modelo dibujado coincide con el de Python. Corregido: un alcance en el tope del ajuste (300 m, en skarn y
    mármol) se mostraba como resultado; un corte tenía el rótulo del lado contrario; la pérdida de parecido se medía con el ruido del
    desempate; en el celular no se podían leer valores; al girar no se veía el modelo elegido.
- 2026-12-26: **tarea 9.4** (rama `feat/9.4-ejes-corregidos`, ADR-047). El este y el norte de los collares venían cruzados (Q13, cerrada).
  - Entre 16 orientaciones, la corregida es la que mejor calza entre sondajes vecinos en Au y As, con apoyo del Zn; la anterior era la peor en Au.
    De 300 giros al azar por plataforma, ninguno la iguala en Au ni As. La roca no distingue. Se repite con
    `python -m minetwin.drillholes.axis_check --draws 300`.
  - Todo recalculado con `make repro`: 3 344 koz (antes 4 646), VAN 262 MUSD (287), TIR 11.3 % (9.0), estéril/mineral 5.3 (11.0), 2.7 Mt Medidas e
    Indicadas (0). El kriging ahora le gana a la media en BX y MB sin la plataforma más cercana.
  - Textos de la metodología, README e informe corregidos donde la conclusión cambió.
  - **Pendientes:** en BX el kriging da 25 % más que el vecino más cercano, el 60 % por una zona cerca de la cota 2 010. Subir los datos nuevos al
    remoto de DVC y registrar de nuevo el modelo de ley en MLflow (`make ml-track`).
- 2026-12-26: **tarea 9.5** (rama `feat/9.5-identidad`). Identidad nueva, entrada 3D y la parte técnica a la vista.
  - Paleta elegida por el usuario (`#22223B`, `#4A4E69`, `#9A8C98`, `#C9ADA7`, `#F2E9E4`), logo (el cerro y su reflejo vuelto rajo) y letra más grande.
    Ganancia, pérdida y rocas usan colores aparte, comprobados para daltonismo.
  - Entrada (`/`): terreno en curvas de nivel, sondajes que bajan, oro que se enciende y rajo que se abre, con los datos del proyecto. Se puede
    pausar, respeta "reducir movimiento" y no dibuja fuera de la vista. El recorrido pasa a `/recorrido`.
  - "Cómo se calculó" junto a cada resultado (`frontend/lib/methods.tsx`): pasos, fórmula, comprobación, límite y código. `/como-esta-hecho`: las
    siete piezas del sistema, un caso resuelto en vivo y el error de los ejes.
  - Las coordenadas se muestran desde una esquina de la zona.
  - **Pendientes:** el nombre y el contacto del autor, cuando los entregue. Los enlaces al código de la 9.2 en adelante funcionan al integrar en `master`.
  - Revisión independiente de la 9.4 y la 9.5: corregidas afirmaciones más fuertes que la evidencia (ejes, simulación, orden de topes y compósitos,
    "pierde" por "rinde menos de lo exigido"), el resumen del informe, la entrada en pausa o con "reducir movimiento" y un desborde en Economía.
  - **Origen de los datos, resuelto (usuario, 2026-12-26):** es el dataset del curso universitario Modelamiento y Evaluación de Recursos. La web, el README, la metodología y
    el informe lo dicen así, y ya no los llaman sintéticos.
- 2026-12-26: **tarea 9.6** (rama `feat/9.6-ml-planta`). Machine learning y planta en la web nueva.
  - `GET /ml/results` y `GET /plant/results` (`minetwin.serving.lab`): resumen de lo ya calculado. `/machine-learning`: validación al azar contra
    por zonas, distancia, variables, un sondaje no visto, probar el modelo publicado, roca mal anotada y ensayos raros. `/planta`: repetición
    hora a hora, qué información sirve, demora del laboratorio y cambio en el tiempo.
  - El modelo de ley se registró de nuevo en MLflow con los ejes corregidos (`make ml-track`, versión 3).
  - Autoría en el pie: nombre y GitHub en `frontend/lib/author.ts`; el correo solo en `.env` (`AUTHOR_EMAIL`), para no dejarlo en el repositorio público.
  - Menú agrupado, y desplegable en el celular.
- 2026-12-26: **tarea 9.7** (rama `feat/9.7-modelo-y-mina`). Lo que quedaba solo en Streamlit pasa a la web nueva.
  - `/rocas`: leyes por roca y contactos. `/estimacion`: corte del modelo que se recorre (kriging, simulación, probabilidad, roca) con terreno, rajo y
    sondajes, y sus comprobaciones. `/recursos`: ley de corte móvil, categorías y arsénico. `/rajo`: rajos anidados, año a año y escenarios.
    `/precio-del-oro`: serie, precio base y contraste.
  - `GET /pages/{rocks,validation,resources,mine,prices}` (`minetwin.serving.model_views`) y capa `model` en la escena (todas las celdas).
  - No pasaron: el registro sondaje por sondaje del visor, la plata y la sensibilidad completa del plan (la cubre el simulador).
  - Dicho en la web: solo uno de los seis contactos es duro, y aun así cada roca se estima sola.
  - Portada: el terreno sigue más allá de los datos y se pierde a lo lejos (`frontend/lib/terrain.ts`). Lo de afuera es decorado; ningún cálculo lo usa.
  - **Revisión independiente de la 9.6 y la 9.7, corregida.** Lo principal: el rango y la probabilidad de cada celda de 20 m salen ahora de la ley de la
    celda en las 100 realizaciones (`simulate_cells`), y no del promedio de los P10 y P90 de sus bloques, que exageraba el rango. La sección del arsénico usa
    solo kriging. El contraste de precios dice hasta qué mes llega y que ambas fuentes recogen el mismo mercado. `/rajo` separa el efecto de la ley del precio.
    Las conclusiones de la validación se derivan de los datos. Los gráficos se leen con las flechas del teclado.
  - Visores 3D: interruptor "Superficie" (terreno translúcido con curvas; en el rajo, al apagarla quedan la excavación y los cubos con oro). Menú del celular
    a pantalla completa, con un dibujo por página.
- 2026-12-26: **tarea 9.8** (rama `feat/9.8-recursos-bajo-terreno`).
  - Los recursos y la geometalurgia ya no cuentan los bloques sobre el terreno (ADR-048): **3 344 → 3 171 koz** sobre 0.5 g/t (P50). El plan no cambia en ninguna
    cifra (VAN 262 MUSD, TIR 11.3 %), porque el rajo ya los excluía. `minetwin.economics.terrain_io` da el mismo terreno a las dos etapas.
  - La web está en español, inglés, portugués, francés, chino y japonés (ADR-049). Parte en el idioma del navegador y se cambia desde la barra.
  - Las traducciones no las ha revisado un hablante nativo. Los errores que arma la API con valores adentro siguen en español.
  - Revisión independiente, corregida: el informe PDF y el reporte del rajo ya usan los recursos nuevos (el rajo no cuenta el aire al compararse con ellos);
    categorías, rangos y errores fijos traducidos; y una prueba busca español fuera del traductor.
- 2026-12-29: **tarea 9.9** (rama `feat/9.9-retirar-streamlit`, ADR-050). Queda una sola web.
  - Eliminados `web/`, su imagen, su servicio, sus pruebas, `make web`, `WEB_PORT` y Streamlit. Plotly queda en el grupo `viz`.
  - La carga guarda solo las tablas que usa alguna vista de la API (`minetwin.serving.web_tables`): 43.3 → 9.8 MB con los datos reales. La
    escena y las nueve vistas tienen la misma huella antes y después.
  - Se perdió, a sabiendas del usuario: el registro sondaje por sondaje, la plata y la sensibilidad completa del plan.
  - Comprobado con el stack levantado: 14 rutas de la API responden lo mismo antes y después de `make load-postgis`, y la base pasa de 182 a 150 MB.
    El README muestra el recorrido de la web nueva en vez del visor anterior.
  - Borrado también lo que quedó sin uso, con el visto bueno del usuario: las figuras Plotly de `minetwin.viz` (queda la de MLflow),
    `minetwin.io.api_client`, las rutas `/datasets`, la tabla `serving.web_dataset` y 18 capturas. Las capturas de `docs/img/` que nombran las tareas
    anteriores están en la historia de git (commit `475928f`).
- 2026-12-29: **tarea 8.3, preparación** (rama `feat/8.3-publicar`, ADR-051). Todavía nada en internet.
  - El modelo de ley se guarda en la base (`minetwin.serving.published_model`) y la API lo lee de ahí con `MINETWIN_MODEL_SOURCE=database`: no se publica MLflow.
  - Web: portada inmediata con aviso de espera, límite por visitante (`frontend/lib/limit.ts`) e imagen para compartir el enlace (`SITE_URL`).
  - `deploy/api.toml` y `deploy/web.toml`; `make publish-data`, `deploy-secrets`, `deploy-api` y `deploy-web`. La dirección de la base va en
    `.env.publicar`, que no se versiona.
  - Ensayo en local con una base aparte y la memoria de Fly: las 12 páginas con datos, predicción del modelo y el límite respondiendo 429.
- 2026-12-29: **tarea 8.3, publicada** en https://minetwin.fly.dev (Fly.io, Virginia) con la base en Neon (Postgres 18).
  - Comprobado en línea: 12 páginas con datos, simulador, predicción del modelo, límite por visitante (también con direcciones falsas) y API sin dirección pública.
  - Corregido al publicar: tras suspenderse las dos máquinas, la primera visita esperaba 46 s por una conexión muerta; ahora unos 2 s.
- 2026-12-30: **tarea 9.10** (rama `feat/9.10-mina-en-3d`, ADR-052). En `/rajo`, la vida de la mina en 3D: el rajo de cada año, el oro que aparece y el dinero acumulado.
  - Tabla nueva `plan_surface_years` y capa `pit_years`. `mine_plan` y `plan_surface` quedaron idénticas tras el recálculo.
  - Parte sola al verla (salvo con "reducir movimiento"), se pausa, y se recorre con un control.
  - **Para publicarla:** `make publish-data`, después `make deploy-api` y `make deploy-web`, en ese orden.
  - Explicada la diferencia de BX (pendiente de la 9.4) en `docs/methodology/estimacion.md`: un sondaje rico, el 07QD-400, manda en una zona sin otros datos a su cota. No se
    cambió la estimación.
- 2026-12-29: **arranque en frío de la web publicada** (rama `fix/arranque-en-frio`). La primera visita tras publicar esperó 45 s y no vio datos: Fly revisaba la API cada 30 s.
  Con las dos máquinas apagadas del todo, ahora toma unos 26 s, con datos y el título a los 5 s. Dormidas, que es lo normal, despiertan en unos 2 s.
- 2026-12-29: **tarea 9.11** (rama `feat/9.11-resumen`). `/en-un-minuto`: qué se hizo, tres resultados, lo que más enseñó (los ejes cruzados) y lo que no es. Es la
  primera opción del menú y el segundo botón de la portada. Las cifras salen de la API, en los seis idiomas.
