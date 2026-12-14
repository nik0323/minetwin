# ADR-002: Python 3.12 con uv, mypy estricto y ruff
Fecha: 2026-12-13   Estado: aceptado

## Contexto
El proyecto combina geoestadística, ML, datos espaciales y una API. Debe ser reproducible en otra
máquina y en CI, y demostrar prácticas de ingeniería de software (PLAN §1.2, §12).

## Decisión
- Python 3.12 (`requires-python >=3.12,<3.13`): ecosistema geo/ML maduro y stack del autor.
- `uv` + `pyproject.toml` + `uv.lock` para entorno y dependencias; CI usa `uv sync --locked`.
- `mypy --strict` sobre `src/` (tests con anotaciones relajadas).
- `ruff` para lint y formato, ejecutado por `pre-commit` y por `make check`.
- Commits convencionales.

## Alternativas consideradas
- **conda:** resuelve binarios científicos, pero es lento y su lock no es tan portable.
- **poetry:** maduro, pero más lento que uv y con su propio backend de build.
- **black + flake8 + isort:** tres herramientas donde ruff hace el trabajo de todas.

## Consecuencias (positivas / negativas)
- (+) Entorno idéntico en local y CI a partir del lockfile; instalación en segundos.
- (+) El tipado estricto detecta errores de unidades y formas antes de ejecutar.
- (−) Librerías sin stubs (p. ej. partes de pyvista o numba) exigen `ignore_missing_imports` puntuales.
- (−) Fijar 3.12 obliga a revisar la versión al actualizar dependencias que abandonen 3.12.
