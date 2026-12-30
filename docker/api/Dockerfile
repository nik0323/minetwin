# API de la plataforma (FastAPI, tarea 7.2). Instala `minetwin` y el grupo `api` desde `uv.lock`;
# copia `api/` y `configs/`. No lleva datos ni modelos: el modelo se lee del registro de MLflow.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv

ENV PIP_NO_CACHE_DIR=1 \
    UV_NO_CACHE=1 \
    UV_SYSTEM_PYTHON=1 \
    PYTHONUNBUFFERED=1 \
    MINETWIN_ROOT=/opt/minetwin \
    MLFLOW_DISABLE_TELEMETRY=true

# LightGBM usa OpenMP y la imagen slim no lo trae.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /tmp/build
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
RUN uv export --frozen --no-dev --no-default-groups --group api \
        --no-emit-project --format requirements-txt -o requirements.txt \
    && uv pip install -r requirements.txt \
    && uv pip install --no-deps . \
    && rm -rf /tmp/build

RUN useradd --create-home --uid 1000 api && mkdir -p /opt/minetwin && chown api:api /opt/minetwin
COPY --chown=api:api configs /opt/minetwin/configs
COPY --chown=api:api api /opt/minetwin/api
USER api
WORKDIR /opt/minetwin

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "--factory", "api.app:from_environment", "--host", "0.0.0.0", "--port", "8000"]
