"""Prueba de humo del stack docker (tarea 0.3).

Requiere el stack levantado (`make up`). Se excluye de `make check`; se ejecuta con `make smoke`.
"""

import json
import os
import subprocess
import urllib.error
import urllib.request

import pytest

pytestmark = pytest.mark.docker

SERVICES = ("db", "mlflow", "dagster-webserver", "dagster-daemon", "web", "api", "frontend")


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


def test_web_health() -> None:
    port = os.environ.get("WEB_PORT", "8501")
    assert http_status(f"http://127.0.0.1:{port}/_stcore/health") == 200


def test_the_frontend_answers() -> None:
    # Con o sin datos cargados, la página abre y explica qué hacer.
    port = os.environ.get("FRONTEND_PORT", "3001")
    assert http_status(f"http://127.0.0.1:{port}/economia") == 200


def test_the_api_reads_the_mlflow_registry() -> None:
    port = os.environ.get("API_PORT", "8080")
    assert http_status(f"http://127.0.0.1:{port}/health") == 200
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/ml/models", timeout=60) as response:
        body = json.loads(response.read())
    # Con o sin modelos: la API llegó a MLflow por la red interna.
    assert body["registry_available"] is True
    assert {"versions", "serving"} <= set(body)


def test_the_web_reaches_the_api_and_has_no_data_folder() -> None:
    """Desde el contenedor de la web: ve la API por la red interna y no tiene archivos."""
    script = (
        "import os, pathlib, urllib.request as u;"
        "print(u.urlopen(os.environ['MINETWIN_API_URL'] + '/health', timeout=10).status,"
        " pathlib.Path('/opt/minetwin/data').exists())"
    )
    assert compose("exec", "-T", "web", "python", "-c", script).split() == ["200", "False"]


def test_dagster_webserver_responds() -> None:
    port = os.environ.get("DAGSTER_PORT", "3000")
    assert http_status(f"http://127.0.0.1:{port}/server_info") == 200


def test_dagster_code_location_loads_phase1_assets() -> None:
    port = os.environ.get("DAGSTER_PORT", "3000")
    query = """
    { workspaceOrError { ... on Workspace { locationEntries { name locationOrLoadError {
        __typename
        ... on RepositoryLocation { repositories { assetNodes { assetKey { path } } } }
        ... on PythonError { message }
    } } } } }
    """
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/graphql",
        data=json.dumps({"query": query}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read())
    entries = payload["data"]["workspaceOrError"]["locationEntries"]
    location = next(e for e in entries if e["name"] == "minetwin")["locationOrLoadError"]
    assert location["__typename"] == "RepositoryLocation", location.get("message")
    keys = {
        "/".join(node["assetKey"]["path"])
        for repo in location["repositories"]
        for node in repo["assetNodes"]
    }
    assert {
        "raw_files",
        "silver_assay",
        "silver_duckdb",
        "data_quality_report",
        "drillhole_summary",
    } <= keys


def test_api_reaches_the_database() -> None:
    """Responde con datos o, si nadie los ha cargado, dice cómo hacerlo."""
    port = os.environ.get("API_PORT", "8080")
    try:
        status, detail = http_status(f"http://127.0.0.1:{port}/drillholes?limit=1"), ""
    except urllib.error.HTTPError as error:
        status, detail = error.code, json.load(error)["detail"]
    assert status == 200 or (status == 503 and "make load-postgis" in detail)
