"""API de verdad en un puerto local, con los conjuntos de un proyecto temporal en vez de PostGIS.

Reemplaza solo la conexión y las dos consultas de la web; rutas, esquemas y cliente son los
reales. El contrato contra PostGIS se prueba en `tests/integration/test_serving_db.py`.
"""

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from api.app import create_app
from sqlalchemy import make_url

from minetwin.config import load_api_config, load_sources_config, load_variography_config
from minetwin.ml.serving import ChampionModel
from minetwin.serving import queries
from minetwin.serving.database import connect_engine
from minetwin.viz.datasets import Dataset, build_datasets
from tests.fixtures.pipeline import ROOT
from tests.unit.test_ml_io import config as ml_config


class WebApi:
    """Lo que la API sirve en cada test.

    Attributes:
        url: dirección del servidor.
        root: proyecto cuyos datos se sirven.
        downloads: tablas pedidas, como `conjunto/tabla`.
        absent: tablas que faltan en la base, con el mismo formato.
    """

    def __init__(self, url: str) -> None:
        self.url = url
        self.root = Path()
        self.downloads: list[str] = []
        self.absent: set[str] = set()
        self._loaded: dict[str, Dataset] = {}

    def catalog(self, connection: object) -> list[dict[str, Any]]:
        """Arma los conjuntos otra vez: los tests cambian los archivos."""
        del connection
        self._loaded = {d.name: d for d in build_datasets(self.root)}
        return [
            {
                "name": d.name,
                "missing": d.missing,
                "tables": [
                    {
                        "name": t.name,
                        "version": t.version,
                        "rows": t.rows,
                        "bytes": len(t.content),
                    }
                    for t in d.tables
                    if f"{d.name}/{t.name}" not in self.absent
                ],
            }
            for d in self._loaded.values()
        ]

    def content(self, connection: object, dataset: str, name: str) -> queries.WebContent:
        """Tabla del último catálogo."""
        del connection
        self.downloads.append(f"{dataset}/{name}")
        table = next(t for t in self._loaded[dataset].tables if t.name == name)
        return queries.WebContent(table.version, table.content)


@contextmanager
def serve() -> Iterator[str]:
    """API en un puerto libre; sin base ni MLflow."""
    engine = connect_engine(make_url("postgresql+psycopg://u:p@127.0.0.1:1/nada"))
    champion = ChampionModel("http://127.0.0.1:9", ml_config().registry)
    sources = load_sources_config(ROOT / "configs" / "sources.yaml")
    variography = load_variography_config(ROOT / "configs" / "variography.yaml")
    app = create_app(
        champion, engine, load_api_config(ROOT / "configs" / "api.yaml"), sources, 0.5, variography
    )
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    limit = time.monotonic() + 20
    while not server.started:
        assert time.monotonic() < limit, "la API de prueba no arrancó"
        time.sleep(0.02)
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join(10)


def install(url: str, monkeypatch: pytest.MonkeyPatch) -> WebApi:
    """Conecta las rutas de la web con los datos de un test."""
    fake = WebApi(url)

    @contextmanager
    def reading(*_: object) -> Iterator[None]:
        yield None

    monkeypatch.setattr("api.data.reading", reading)
    monkeypatch.setattr(queries, "datasets", fake.catalog)
    monkeypatch.setattr(queries, "web_content", fake.content)
    monkeypatch.setenv("MINETWIN_API_URL", url)
    # Como en `api.app.from_environment`: sin esto, MLflow reintenta por minutos.
    monkeypatch.setenv("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "0")
    monkeypatch.setenv("MLFLOW_HTTP_REQUEST_TIMEOUT", "3")
    return fake
