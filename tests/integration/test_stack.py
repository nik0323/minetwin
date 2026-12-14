"""Prueba de humo del stack docker (tarea 0.3).

Requiere el stack levantado (`make up`). Se excluye de `make check`; se ejecuta con `make smoke`.
"""

import json
import os
import subprocess
import urllib.request

import pytest

pytestmark = pytest.mark.docker

SERVICES = ("db", "mlflow", "dagster-webserver", "dagster-daemon")


def compose(*args: str) -> str:
    result = subprocess.run(
        ["docker", "compose", *args], capture_output=True, text=True, check=True, timeout=60
    )
    return result.stdout


def psql(sql: str, database: str = "") -> str:
    user = os.environ.get("POSTGRES_USER", "minetwin")
    db = database or os.environ.get("POSTGRES_DB", "minetwin")
    return compose("exec", "-T", "db", "psql", "-U", user, "-d", db, "-tAc", sql).strip()


def http_status(url: str) -> int:
    with urllib.request.urlopen(url, timeout=10) as response:
        return int(response.status)


def test_all_services_running_and_healthy() -> None:
    rows = [json.loads(line) for line in compose("ps", "--format", "json").splitlines() if line]
    state = {row["Service"]: (row["State"], row.get("Health", "")) for row in rows}
    for service in SERVICES:
        assert state.get(service) == ("running", "healthy"), f"{service}: {state.get(service)}"


def test_postgis_extension_available() -> None:
    assert psql("SELECT extname FROM pg_extension WHERE extname = 'postgis'") == "postgis"


def test_service_databases_exist() -> None:
    names = set(psql("SELECT datname FROM pg_database").split())
    assert {"mlflow", "dagster"} <= names


def test_mlflow_health() -> None:
    port = os.environ.get("MLFLOW_PORT", "5000")
    assert http_status(f"http://127.0.0.1:{port}/health") == 200


def test_dagster_webserver_responds() -> None:
    port = os.environ.get("DAGSTER_PORT", "3000")
    assert http_status(f"http://127.0.0.1:{port}/server_info") == 200
