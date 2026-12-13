# Estado del proyecto

> Leer al inicio de cada sesión. Actualizar al cerrar cada tarea.
> Última actualización: 2026-12-13

## Posición actual
- **Fase activa:** 0 — Fundaciones (`docs/PLAN_MAESTRO.md` §10)
- **Tarea activa:** 0.2 — `config.py` con Pydantic leyendo `configs/*.yaml`; logging; semillas.

## Hecho
- 2026-12-13: organización del repo (git init, `.gitignore`, auditoría movida a `data/auditoria_dataset.md`, este archivo, `docs/adr/`). Sin código todavía.

- 2026-12-13: **tarea 0.1 cerrada** (rama `feat/0.1-tooling`). `uv` + Python 3.12, `pyproject.toml` (ruff, mypy `--strict`,
  pytest + cobertura ≥ 85 %), esqueleto `src/minetwin/` con los 15 subpaquetes de §4, `tests/{unit,integration,property,fixtures}`,
  `Makefile` (`install`, `lint`, `format`, `typecheck`, `test`, `check`, `clean`), pre-commit (ruff, mypy, bloqueo de `data/`),
  CI en `.github/workflows/ci.yml`. `make check` verde en local.

## Pendientes con el profesor (de la auditoría §2.4, bloqueantes solo para publicar)
- [ ] Permiso para publicar el dataset o sus derivados. Sin permiso → demo pública con `data/public/` anonimizado (PLAN §3.4).
- [ ] CRS real de las coordenadas y convención de dip.
- [ ] Densidades por litología. Mientras tanto se usan valores `[SUPUESTO]` (ver `data/auditoria_dataset.md` §2.4).
- [ ] Límite de detección de Au por campaña/laboratorio y existencia de datos QA/QC (estándares, blancos, duplicados).

## Bloqueos / notas
- El CI todavía no corrió: no hay remoto en GitHub. Al crear el repo (privado) y hacer push, verificar que el workflow quede verde.
- Los targets `up`, `down`, `pipeline`, `docs` y `anonymize` del `Makefile` se agregan en las tareas que los implementan (0.3, 0.4, Fase 1…).
