"""ML con validación espacial (GroupKFold por sondaje o bloques espaciales)."""

import os

# MLflow informa su uso a sus autores por defecto: aquí queda apagado antes de importarlo.
os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
# No copiar `pyproject.toml` ni `uv.lock` junto a cada modelo.
os.environ.setdefault("MLFLOW_UV_AUTO_DETECT", "false")
os.environ.setdefault("MLFLOW_LOG_UV_FILES", "false")
# Al cerrar una corrida MLflow imprime un emoji: en una consola cp1252 (Windows) eso es un error.
os.environ.setdefault("MLFLOW_SUPPRESS_PRINTING_URL_TO_STDOUT", "true")
