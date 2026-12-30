# Imagen compartida por dagster-webserver y dagster-daemon (ADR-001).
# Instala el paquete `minetwin` y sus dependencias desde `uv.lock` (mismas versiones que en local,
# incluido el grupo `orchestration` con Dagster y el grupo `viz`, porque el registro del modelo dibuja
# una figura con Plotly; `mlops` trae el cliente de MLflow y `serving` el de Postgres). `orchestration/`, `configs/`,
# `pyproject.toml`, `data/` y `reports/` se montan como volúmenes (docker-compose.yml); los datos nunca entran a la
# imagen (.dockerignore).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv

ENV PIP_NO_CACHE_DIR=1 \
    UV_NO_CACHE=1 \
    UV_SYSTEM_PYTHON=1 \
    PYTHONUNBUFFERED=1 \
    DAGSTER_HOME=/opt/dagster/home \
    PYTHONPATH=/opt/minetwin

# LightGBM usa OpenMP y la imagen slim no lo trae.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /tmp/build
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
# Dependencias exactas del lock (sin dev/docs) + el propio paquete; luego el webserver y el
# almacenamiento en Postgres, que no son dependencias del proyecto.
RUN uv export --frozen --no-dev --no-default-groups --group orchestration --group viz --group mlops \
        --group serving \
        --no-emit-project --format requirements-txt -o requirements.txt \
    && uv pip install -r requirements.txt \
    && uv pip install --no-deps . \
    && uv pip install "dagster-webserver==1.13.33" "dagster-postgres==0.29.33" \
    && rm -rf /tmp/build

RUN useradd --create-home --uid 1000 dagster \
    && mkdir -p /opt/dagster/home /opt/dagster/storage /opt/minetwin \
    && chown -R dagster:dagster /opt/dagster /opt/minetwin
COPY --chown=dagster:dagster docker/dagster/dagster.yaml docker/dagster/workspace.yaml /opt/dagster/home/
USER dagster
WORKDIR /opt/minetwin

EXPOSE 3000
