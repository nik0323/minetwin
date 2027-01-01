# Comandos del proyecto (PLAN §4). Requiere uv y GNU Make.
# El target anonymize se agrega en la tarea que lo implementa.

.PHONY: help install lint format typecheck test check clean env up down smoke docs docs-build \
	raw manifest verify-raw bronze silver quality dbt eda external prices contrast viewer domains solids composites variography variography-views kriging validation ik sgs sgs-validation resources geomet pit plan ml ml-track plant grinding load-postgis publish-data deploy-secrets deploy-api deploy-web api pipeline silver-duckdb intervals repro dvc dvc-yaml dvc-smoke cifras informe

help:  ## Lista los comandos disponibles
	@uv run python -X utf8 -c "import re; [print(f'{m[0]:<12} {m[1]}') for m in re.findall(r'^([a-z-]+):.*?## (.*)$$', open('Makefile', encoding='utf-8').read(), re.M)]"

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

env:  ## Crea .env desde .env.example si no existe
	uv run python -c "import pathlib, shutil; p = pathlib.Path('.env'); p.exists() or shutil.copyfile('.env.example', p)"

up: env  ## Levanta el stack docker (PostGIS, MLflow, Dagster, API y web) y espera a que esté sano
	docker compose up -d --build --wait

down:  ## Baja el stack docker (conserva los volúmenes)
	docker compose down

smoke:  ## Prueba de humo contra el stack levantado (requiere make up)
	uv run pytest -m docker --no-cov

docs:  ## Sirve la documentación MkDocs en http://127.0.0.1:8000
	uv run mkdocs serve

docs-build:  ## Construye la documentación en modo estricto (falla con advertencias)
	uv run mkdocs build --strict

cifras:  ## Actualiza las cifras y figuras del README, la metodología y el informe desde gold (ADR-042)
	uv run python -m minetwin.reporting.key_figures
	uv run python -m minetwin.reporting.figures

informe:  ## Compila docs/latex/informe.tex en un contenedor → docs/informe.pdf (requiere Docker)
	docker build -t minetwin/latex:dev docker/latex
	MSYS_NO_PATHCONV=1 docker run --rm -v "$(CURDIR)/docs/latex:/informe" minetwin/latex:dev -outdir=salida informe.tex
	cp docs/latex/salida/informe.pdf docs/informe.pdf
	uv run python -c "from pathlib import Path; from minetwin.reporting.embed import report_hash; Path('docs/latex/informe.sha256').write_text(report_hash(Path()) + chr(10), newline=chr(10))"

ARCHIVE ?= data/GRUPO_4_ASSAYS_V002.zip

raw:  ## Extrae ARCHIVE a data/00_raw (solo lectura) y crea data/raw_manifest.json
	uv run python -m minetwin.io.manifest extract $(ARCHIVE)

manifest:  ## Regenera data/raw_manifest.json (FORCE=1 para sobrescribir)
	uv run python -m minetwin.io.manifest build $(if $(FORCE),--force)

verify-raw:  ## Verifica data/00_raw contra data/raw_manifest.json (SHA-256)
	uv run python -m minetwin.io.manifest verify

bronze:  ## Carga data/00_raw → data/01_bronze (Parquet, tablas de configs/ingest.yaml)
	uv run python -m minetwin.io.bronze

silver:  ## Construye data/02_silver desde bronze (reglas Q1–Q15, cuarentena, esquemas pandera)
	uv run python -m minetwin.silver.build

silver-duckdb:  ## Carga las tablas silver en data/02_silver/silver.duckdb (requiere make silver)
	uv run python -m minetwin.silver.duckdb_load

intervals:  ## Trazas e intervalos con coordenadas → data/03_gold/{drillhole_traces,intervals_merged}.parquet (requiere make silver)
	uv run python -m minetwin.drillholes.traces
	uv run python -m minetwin.drillholes.merged

quality:  ## Escribe reports/data_quality.md desde silver (reporte de calidad Q1–Q15)
	uv run python -m minetwin.silver.report

dbt:  ## dbt build: modelos gold tabulares + tests → data/03_gold/gold.duckdb (requiere silver y gold de Python)
	uv run python -m minetwin.io.dbt_runner build

eda:  ## EDA por dominio, desagrupamiento y topes → data/03_gold/{eda_stats,grade_caps}.parquet + reports/eda.md
	uv run python -m minetwin.geostats.eda_io

external:  ## Descarga las fuentes públicas a data/external (USGS, Banco Mundial, Cochilco, Kaggle) y registra su SHA-256
	uv run python -m minetwin.io.external download
	uv run python -m minetwin.economics.prices_io download
	uv run python -m minetwin.plant.plant_io download
	uv run python -m minetwin.grinding.grinding_io download

prices:  ## Actualiza los precios de metales → data/03_gold/{gold_price_monthly,price_*}.parquet + reports/precios.md (usa la red)
	uv run python -m minetwin.economics.prices_io download
	uv run python -m minetwin.economics.prices_io build

contrast:  ## Contraste con datos públicos (USGS) → data/03_gold + reports/contraste_publico.md (requiere make external y make eda)
	uv run python -m minetwin.geology.contrast_io

viewer:  ## Tramos y collares para el 3D → data/03_gold/{viewer_segments,viewer_collars}.parquet (requiere gold y dbt)
	uv run python -m minetwin.viz.viewer_data

domains:  ## Validación de dominios y contactos duros/blandos → data/03_gold + reports/dominios.md
	uv run python -m minetwin.geology.domain_validation

solids:  ## Sólidos de dominio (modelamiento implícito) → data/03_gold/solids/*.vtk + domain_solids + reports/solidos.md
	uv run python -m minetwin.geology.solids_io

composites:  ## Compósitos por dominio (2, 4 y 6 m) → data/03_gold/composites_<L>m + reports/compositos.md
	uv run python -m minetwin.drillholes.compositing_io

variography:  ## Variografía por dominio → data/03_gold/variogram_* + reports/variografia.md (requiere make composites)
	uv run python -m minetwin.geostats.variography_io

variography-views:  ## Variogramas por azimut y mapas verticales para la web → data/03_gold/variogram_{fan,sections}.parquet (requiere make variography)
	uv run python -m minetwin.geostats.variography_views

kriging:  ## Modelo de bloques por OK y SK → data/03_gold/block_model* + reports/estimacion.md (requiere make solids y make variography)
	uv run python -m minetwin.geostats.kriging_io

validation:  ## Validación del modelo de bloques → data/03_gold/validation_* + reports/validation.md (requiere make kriging)
	uv run python -m minetwin.geostats.validation_io

ik:  ## Kriging de indicadores de la mediana → data/03_gold/{ik_*,block_model_ik}.parquet + reports/ik.md (requiere make kriging)
	uv run python -m minetwin.geostats.ik_io

sgs:  ## SGS por dominio (100 realizaciones) → data/03_gold/block_model_sgs.zarr + resúmenes + reports/sgs.md (requiere make kriging)
	uv run python -m minetwin.geostats.sgs_io

sgs-validation:  ## Validación de la SGS (histograma y variograma a soporte de nodo) → data/03_gold/sgs_validation_* + reports/sgs_validation.md
	uv run python -m minetwin.geostats.sgs_validation_io

resources:  ## Clasificación y curvas tonelaje-ley con bandas → data/03_gold/{block_class,grade_tonnage*}.parquet + reports/recursos.md (requiere make sgs)
	uv run python -m minetwin.block_model.resources_io

geomet:  ## As por bloque, recuperación de Au y penalidad → data/03_gold/{arsenic_models,block_geomet,geomet_*}.parquet + reports/geometalurgia.md (requiere make resources)
	uv run python -m minetwin.geomet.geomet_io

pit:  ## Valor de bloque y rajo óptimo por pseudoflow → data/03_gold/{block_value,pit_*}.parquet + reports/rajo.md (requiere make geomet y make viewer)
	uv run python -m minetwin.economics.pit_io

plan:  ## Rajos anidados, plan minero y VAN → data/03_gold/{nested_pits,mine_plan,plan_*,npv_distribution}.parquet + reports/plan_minero.md (requiere make geomet, make viewer y make prices)
	uv run python -m minetwin.economics.plan_io

ml:  ## Casos de machine learning con validación espacial → data/03_gold/ml_*.parquet + reports/ml.md (requiere make variography y make viewer)
	uv run python -m minetwin.ml.ml_io

# `.env` puede cambiar los puertos (`make up` lo crea).
-include .env
MLFLOW_TRACKING_URI ?= http://127.0.0.1:$(or $(MLFLOW_PORT),5000)

ml-track:  ## Como make ml, y registra la corrida y el modelo de ley en MLflow (requiere make up)
	uv run python -m minetwin.ml.tracking --tracking-uri $(MLFLOW_TRACKING_URI)

plant:  ## Planta de flotación (datos públicos de Kaggle) → data/03_gold/plant_*.parquet + reports/planta.md (la primera vez usa la red)
	uv run python -m minetwin.plant.plant_io download
	uv run python -m minetwin.plant.plant_io build

grinding:  ## Molienda y recuperación (planta de oro pública) → data/03_gold/grinding_*.parquet + reports/molienda.md (la primera vez usa la red)
	uv run python -m minetwin.grinding.grinding_io download
	uv run python -m minetwin.grinding.grinding_io build

load-postgis: env  ## Carga gold en PostgreSQL + PostGIS, de donde lee la API (requiere make up y las tablas gold)
	POSTGRES_HOST=$(or $(POSTGRES_HOST),127.0.0.1) uv run --env-file .env python -m minetwin.serving.load

publish-data:  ## Sube los datos y el modelo de ley a la base publicada (requiere .env.publicar y make up, por MLflow)
	uv run --env-file .env.publicar python -m minetwin.serving.load
	uv run --env-file .env.publicar python -m minetwin.serving.published_model --tracking-uri $(MLFLOW_TRACKING_URI)

# Publicar deja las máquinas apagadas: esta visita hace el arranque en frío para que no le toque a nadie.
WAKE := curl --silent --show-error --output /dev/null --max-time 90 --write-out "despierta: %{http_code} en %{time_total} s\n" https://minetwin.fly.dev/recorrido

deploy-secrets:  ## Entrega a la API de Fly.io la dirección de la base (.env.publicar)
	flyctl secrets import --app minetwin-api --stage < .env.publicar

deploy-api:  ## Publica la API en Fly.io, solo en la red interna (requiere flyctl auth login)
	flyctl deploy . --config deploy/api.toml --dockerfile docker/api/Dockerfile --flycast --no-public-ips --ha=false --remote-only
	$(WAKE)

deploy-web:  ## Publica la web en Fly.io (requiere flyctl auth login)
	cd frontend && flyctl deploy . --config ../deploy/web.toml --dockerfile ../docker/frontend/Dockerfile --ha=false --remote-only
	$(WAKE)

api: env  ## Levanta la API sin Docker en http://127.0.0.1:8081/docs, para desarrollo (make up ya la deja en el 8080)
	POSTGRES_HOST=$(or $(POSTGRES_HOST),127.0.0.1) MLFLOW_TRACKING_URI=$(MLFLOW_TRACKING_URI) uv run --env-file .env uvicorn --factory api.app:from_environment --host 127.0.0.1 --port 8081 --reload

pipeline:  ## Materializa todos los assets Dagster en local (raw → bronze → silver → DuckDB → reporte → gold → dbt)
	uv run dagster job execute -m orchestration.definitions -j pipeline

# DVC corre aislado: en el mismo entorno obligaría a Dagster a usar un antlr4 más viejo (ADR-035).
DVC_VERSION := 3.67.1
DVC := uvx --python 3.12 --exclude-newer 2026-12-20 --from dvc==$(DVC_VERSION) dvc
export DVC_NO_ANALYTICS := 1

repro: verify-raw  ## Rehace con DVC solo lo que cambió, de raw a gold (todo desde cero: ~20 min)
	PYTHONUTF8=1 $(DVC) repro

dvc:  ## Corre un comando de DVC: make dvc ARGS="status" (o "push", "pull", "commit kriging", "dag")
	PYTHONUTF8=1 $(DVC) $(ARGS)

dvc-yaml:  ## Regenera dvc.yaml desde src/minetwin/io/dvc_pipeline.py
	uv run python -m minetwin.io.dvc_pipeline

dvc-smoke:  ## Corre dvc repro de verdad sobre un proyecto sintético (descarga DVC la primera vez)
	MINETWIN_DVC="$(DVC)" uv run pytest -m dvc --no-cov
