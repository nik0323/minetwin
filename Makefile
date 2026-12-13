# Comandos del proyecto (PLAN §4). Requiere uv y GNU Make.
# Los targets up/down/pipeline/docs/anonymize se agregan en las tareas que los implementan.

.PHONY: help install lint format typecheck test check clean

help:  ## Lista los comandos disponibles
	@uv run python -X utf8 -c "import re; [print(f'{m[0]:<12} {m[1]}') for m in re.findall(r'^([a-z]+):.*?## (.*)$$', open('Makefile', encoding='utf-8').read(), re.M)]"

install:  ## Crea .venv, instala dependencias e instala los hooks de pre-commit
	uv sync
	uv run pre-commit install

lint:  ## ruff: lint + verificación de formato
	uv run ruff check .
	uv run ruff format --check .

format:  ## ruff: corrige lint y aplica formato
	uv run ruff check --fix .
	uv run ruff format .

typecheck:  ## mypy --strict sobre src/ y tests/
	uv run mypy

test:  ## pytest con cobertura (mínimo 85 %)
	uv run pytest

check: lint typecheck test  ## lint + tipos + tests (debe pasar antes de cerrar una tarea)

clean:  ## Borra cachés de herramientas
	uv run python -c "import shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('.mypy_cache', '.ruff_cache', '.pytest_cache', 'htmlcov')]"
