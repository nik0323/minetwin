# Web de la plataforma (Streamlit, tarea 2.6). Instala `minetwin` y el grupo `web` desde `uv.lock`;
# copia `web/` y `configs/`. No lleva datos: los pide a la API (`MINETWIN_API_URL`, tarea 8.2).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv

ENV PIP_NO_CACHE_DIR=1 \
    UV_NO_CACHE=1 \
    UV_SYSTEM_PYTHON=1 \
    PYTHONUNBUFFERED=1 \
    MINETWIN_ROOT=/opt/minetwin

# Devuelve al sistema la memoria que se libera: sin esto, cada tabla grande y cada escena dejan
# su hueco y la web se queda con cientos de MB que no usa (ADR-043).
ENV MALLOC_ARENA_MAX=2 \
    MALLOC_TRIM_THRESHOLD_=16777216 \
    ARROW_DEFAULT_MEMORY_POOL=system

# LightGBM usa OpenMP y la imagen slim no lo trae.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /tmp/build
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv export --frozen --no-dev --no-default-groups --group web \
        --no-emit-project --format requirements-txt -o requirements.txt \
    && uv pip install -r requirements.txt \
    && uv pip install --no-deps . \
    && rm -rf /tmp/build

RUN useradd --create-home --uid 1000 web && mkdir -p /opt/minetwin && chown web:web /opt/minetwin
COPY --chown=web:web configs /opt/minetwin/configs
COPY --chown=web:web web /opt/minetwin/web
USER web
WORKDIR /opt/minetwin/web

EXPOSE 8501
CMD ["python", "serve.py", "--server.address", "0.0.0.0", "--server.port", "8501"]
