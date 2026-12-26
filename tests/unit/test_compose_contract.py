"""Contrato estático del stack docker (no requiere Docker; corre en CI).

Verifica que `docker-compose.yml` declare los servicios de la tarea 0.3 y que toda variable
que interpola esté documentada en `.env.example`.
"""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from minetwin.config import find_project_root

ROOT = find_project_root(Path(__file__).parent)
EXPECTED_SERVICES = {
    "db",
    "mlflow",
    "dagster-webserver",
    "dagster-daemon",
    "web",
    "api",
    "frontend",
}
VAR_PATTERN = re.compile(r"\$\{([A-Z0-9_]+)")


@pytest.fixture(scope="module")
def compose() -> dict[str, Any]:
    data = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def env_example_keys() -> set[str]:
    keys = set()
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            keys.add(stripped.split("=", 1)[0])
    return keys


def test_declares_expected_services(compose: dict[str, Any]) -> None:
    assert set(compose["services"]) >= EXPECTED_SERVICES


def test_every_interpolated_variable_is_documented() -> None:
    text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    used = set(VAR_PATTERN.findall(text))
    missing = used - env_example_keys()
    assert not missing, f"Variables sin documentar en .env.example: {sorted(missing)}"


def test_every_service_has_healthcheck(compose: dict[str, Any]) -> None:
    # `make up` usa `docker compose up --wait`, que depende de los healthchecks.
    sin_healthcheck = [n for n, s in compose["services"].items() if "healthcheck" not in s]
    assert not sin_healthcheck


def test_published_ports_bind_to_localhost(compose: dict[str, Any]) -> None:
    for name, service in compose["services"].items():
        for port in service.get("ports", []):
            assert str(port).startswith("127.0.0.1:"), f"{name} expone {port} fuera de localhost"


def test_a_missing_port_falls_back_to_the_documented_one() -> None:
    """Un `.env` anterior a un servicio nuevo no debe publicarlo en un puerto al azar."""
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    compose_text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    documented = dict(re.findall(r"^(\w+_PORT)=(\d+)$", example, re.M))
    published = dict(re.findall(r"\$\{(\w+_PORT)(?::-(\d*))?\}", compose_text))
    assert published == documented


def test_images_are_pinned(compose: dict[str, Any]) -> None:
    for name, service in compose["services"].items():
        image = service.get("image")
        if image is not None and "build" not in service:
            assert ":" in image, f"{name}: imagen sin versión"
            assert not image.endswith(":latest"), f"{name}: imagen con tag latest"


def test_initdb_mount_does_not_shadow_postgis_script(compose: dict[str, Any]) -> None:
    # Montar un directorio en /docker-entrypoint-initdb.d tapa `10_postgis.sh` de la imagen
    # y la base de servicio queda sin la extensión postgis.
    for volume in compose["services"]["db"].get("volumes", []):
        target = str(volume).split(":")[1].rstrip("/")
        assert target != "/docker-entrypoint-initdb.d", "montar archivos .sql individuales"


@pytest.mark.parametrize("service", ["dagster-webserver", "dagster-daemon"])
def test_dagster_mounts_project_and_data(compose: dict[str, Any], service: str) -> None:
    volumes = set(compose["services"][service]["volumes"])
    assert {
        "./orchestration:/opt/minetwin/orchestration:ro",
        "./configs:/opt/minetwin/configs:ro",
        "./pyproject.toml:/opt/minetwin/pyproject.toml:ro",
        "./data:/opt/minetwin/data",
        "./reports:/opt/minetwin/reports",
    } <= volumes


def test_the_web_gets_its_data_only_from_the_api(compose: dict[str, Any]) -> None:
    web = compose["services"]["web"]
    assert "volumes" not in web
    assert web["environment"] == {
        "MINETWIN_ROOT": "/opt/minetwin",
        "MINETWIN_API_URL": "http://api:8000",
    }
    assert web["depends_on"]["api"]["condition"] == "service_healthy"


def test_the_frontend_gets_its_data_only_from_the_api(compose: dict[str, Any]) -> None:
    frontend = compose["services"]["frontend"]
    assert "volumes" not in frontend
    assert frontend["environment"] == {
        "API_URL": "http://api:8000",
        "AUTHOR_EMAIL": "${AUTHOR_EMAIL:-}",
    }
    assert frontend["depends_on"]["api"]["condition"] == "service_healthy"


def test_dagster_image_installs_groups_its_assets_import() -> None:
    # Los assets importan minetwin.viz (Plotly, grupo `web`): sin ese grupo la code location no
    # carga dentro del contenedor (la CI lo detectó en la tarea 2.6).
    dockerfile = (ROOT / "docker" / "dagster" / "Dockerfile").read_text(encoding="utf-8")
    assert "--group orchestration" in dockerfile
    assert "--group web" in dockerfile
    assert "--group mlops" in dockerfile


def test_mlflow_client_and_server_have_the_same_version_and_report_nothing(
    compose: dict[str, Any],
) -> None:
    server = (ROOT / "docker" / "mlflow" / "Dockerfile").read_text(encoding="utf-8")
    client = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    version = re.search(r"mlflow==([\d.]+)", server)
    assert version is not None
    assert f"mlflow-skinny=={version[1]}" in client
    for name in ("mlflow", "dagster-daemon"):
        environment = compose["services"][name]["environment"]
        assert environment["MLFLOW_DISABLE_TELEMETRY"] == "true"
    api = (ROOT / "docker" / "api" / "Dockerfile").read_text(encoding="utf-8")
    assert "MLFLOW_DISABLE_TELEMETRY=true" in api


def test_every_client_of_the_registry_uses_an_allowed_host(compose: dict[str, Any]) -> None:
    services = compose["services"]
    command = services["mlflow"]["command"]
    allowed = command[command.index("--allowed-hosts") + 1].split(",")
    for name in ("api", "dagster-daemon", "dagster-webserver"):
        host = services[name]["environment"]["MLFLOW_TRACKING_URI"].split("//")[1].split(":")[0]
        assert f"{host}:*" in allowed


def test_mlflow_runs_only_what_the_project_uses(compose: dict[str, Any]) -> None:
    # Por defecto levanta 4 procesos web y un ejecutor de trabajos: 2.5 GB en vez de 0.4.
    mlflow = compose["services"]["mlflow"]
    assert mlflow["command"][mlflow["command"].index("--workers") + 1] == "1"
    assert mlflow["environment"]["MLFLOW_SERVER_ENABLE_JOB_EXECUTION"] == "false"
