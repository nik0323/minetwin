# Estado del proyecto

> Leer al inicio de cada sesión. Actualizar al cerrar cada tarea.
> Última actualización: 2026-12-14

## Posición actual
- **Fase activa:** 1 — Ingesta y capa bronze/silver (`docs/PLAN_MAESTRO.md` §10)
- **Tarea activa:** 1.3 — Esquemas pandera silver; reglas Q1–Q15 implementadas como funciones puras testeadas; tabla `quarantine`.

## Hecho
- 2026-12-13: organización del repo (git init, `.gitignore`, auditoría movida a `data/auditoria_dataset.md`, este archivo, `docs/adr/`). Sin código todavía.

- 2026-12-13: **tarea 0.1 cerrada** (rama `feat/0.1-tooling`). `uv` + Python 3.12, `pyproject.toml` (ruff, mypy `--strict`,
  pytest + cobertura ≥ 85 %), esqueleto `src/minetwin/` con los 15 subpaquetes de §4, `tests/{unit,integration,property,fixtures}`,
  `Makefile` (`install`, `lint`, `format`, `typecheck`, `test`, `check`, `clean`), pre-commit (ruff, mypy, bloqueo de `data/`),
  CI en `.github/workflows/ci.yml`. `make check` verde en local y en CI
  (repo privado `nik0323/minetwin`, PR #1).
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

## Pendientes con el profesor (de la auditoría §2.4, bloqueantes solo para publicar)
- [ ] Permiso para publicar el dataset o sus derivados. Sin permiso → demo pública con `data/public/` anonimizado (PLAN §3.4).
- [ ] CRS real de las coordenadas y convención de dip.
- [ ] Densidades por litología. Mientras tanto se usan valores `[SUPUESTO]` (ver `data/auditoria_dataset.md` §2.4).
- [ ] Límite de detección de Au por campaña/laboratorio y existencia de datos QA/QC (estándares, blancos, duplicados).

## Bloqueos / notas
- Nuevo ADR → siguiente número libre (hoy 020); agregarlo a `docs/adr/index.md` y al `nav` de `mkdocs.yml`.
- Material for MkDocs llega a fin de vida el 2027-05-05: migrar a Zensical antes (ver ADR-017).
- Los targets `pipeline` y `anonymize` del `Makefile` se agregan en las tareas que los implementan (Fase 1).
- `data/00_raw/` está en solo lectura y se puebla con `make raw` (se niega si ya tiene datos). Si el profesor
  entrega una versión nueva del dataset: vaciar `data/00_raw/`, `make raw ARCHIVE=<zip>` con el zip nuevo, y la
  regeneración del manifiesto queda registrada en este archivo.
- El init SQL de Postgres solo corre con el volumen vacío: si cambia, `docker compose down -v` (borra datos).
