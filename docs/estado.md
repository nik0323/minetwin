# Estado del proyecto

> Leer al inicio de cada sesión. Actualizar al cerrar cada tarea.
> Última actualización: 2026-12-13

## Posición actual
- **Fase activa:** 0 — Fundaciones (`docs/PLAN_MAESTRO.md` §10)
- **Tarea activa:** 0.4 — MkDocs con este plan y plantilla ADR; ADR-001..00N de §3.2.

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

## Pendientes con el profesor (de la auditoría §2.4, bloqueantes solo para publicar)
- [ ] Permiso para publicar el dataset o sus derivados. Sin permiso → demo pública con `data/public/` anonimizado (PLAN §3.4).
- [ ] CRS real de las coordenadas y convención de dip.
- [ ] Densidades por litología. Mientras tanto se usan valores `[SUPUESTO]` (ver `data/auditoria_dataset.md` §2.4).
- [ ] Límite de detección de Au por campaña/laboratorio y existencia de datos QA/QC (estándares, blancos, duplicados).

## Bloqueos / notas
- Numeración de ADR: el 001 ya lo usa el stack docker; los ADR de §3.2 (tarea 0.4) parten en 002.
- Los targets `pipeline`, `docs` y `anonymize` del `Makefile` se agregan en las tareas que los implementan (0.4, Fase 1…).
- El init SQL de Postgres solo corre con el volumen vacío: si cambia, `docker compose down -v` (borra datos).
