# Imagen compartida por dagster-webserver y dagster-daemon (ADR-001).
# Las definiciones (`orchestration/`) se montan como volumen; en fases posteriores
# esta imagen instalará también el paquete `minetwin`.
FROM python:3.12-slim

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONUNBUFFERED=1 \
    DAGSTER_HOME=/opt/dagster/home \
    PYTHONPATH=/opt/minetwin

RUN pip install \
    "dagster==1.13.33" \
    "dagster-webserver==1.13.33" \
    "dagster-postgres==0.29.33"

RUN useradd --create-home --uid 1000 dagster \
    && mkdir -p /opt/dagster/home /opt/dagster/storage /opt/minetwin \
    && chown -R dagster:dagster /opt/dagster /opt/minetwin
COPY --chown=dagster:dagster docker/dagster/dagster.yaml docker/dagster/workspace.yaml /opt/dagster/home/
USER dagster
WORKDIR /opt/minetwin

EXPOSE 3000
