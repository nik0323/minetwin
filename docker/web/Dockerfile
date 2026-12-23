# Web de la plataforma (Streamlit, tarea 2.6). Instala `minetwin` y el grupo `web` desde `uv.lock`;
# copia `web/` y `configs/`. Los datos no entran a la imagen: `data/` se monta como volumen
# (docker-compose.yml) y la web lee `data/03_gold/`; cada página dice qué comando le falta.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv

ENV PIP_NO_CACHE_DIR=1 \
    UV_NO_CACHE=1 \
    UV_SYSTEM_PYTHON=1 \
    PYTHONUNBUFFERED=1 \
    MINETWIN_ROOT=/opt/minetwin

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
CMD ["streamlit", "run", "app.py", "--server.address", "0.0.0.0", "--server.port", "8501"]
