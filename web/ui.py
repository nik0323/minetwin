"""Piezas comunes de la web: raíz del proyecto, carga de datos en caché, estilos y aviso.

La web solo orquesta (CLAUDE.md): la lógica está en `minetwin.viz`. Los datos se piden a la API
(ADR-037); la web no lee `data/`. De la raíz del proyecto (`MINETWIN_ROOT`, o hacia arriba desde
este archivo) solo usa `configs/`.
"""

import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from minetwin.config import (
    DomainsConfig,
    EconomicsConfig,
    GeometConfig,
    KrigingConfig,
    MinePlanConfig,
    MlConfig,
    PlantConfig,
    PricesConfig,
    ResourcesConfig,
    VariographyConfig,
    find_project_root,
    load_api_config,
    load_contrast_config,
    load_domains_config,
    load_economics_config,
    load_geomet_config,
    load_kriging_config,
    load_mine_plan_config,
    load_ml_config,
    load_plant_config,
    load_prices_config,
    load_resources_config,
    load_variography_config,
)
from minetwin.io import api_client
from minetwin.io.api_client import ApiError
from minetwin.viz.block_model3d import (
    BlockLayer,
    available_cell_layers,
    block_traces,
)
from minetwin.viz.datasets import from_parquet, solids_from, viewer_from
from minetwin.viz.drillholes3d import (
    ColorBy,
    ViewerFilter,
    drillhole_figure,
    filter_segments,
    focus_bounds,
)
from minetwin.viz.plan import pit_layer
from minetwin.viz.solids import Solid, estimation_colors, solid_traces
from minetwin.viz.viewer_data import ViewerData

DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"

# Ajustes que el tema de Streamlit no cubre: cifras tabulares, la franja de cifras y el
# espaciado del encabezado. Los colores salen de minetwin.viz.theme (mismos hex que config.toml).
_CSS: Final = """
<style>
  .block-container { padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1480px; }
  h1, h2, h3 { letter-spacing: -0.005em; }
  h1 { font-weight: 600; font-size: 2.1rem; margin-bottom: 0.1rem; }
  .mt-lede { color: #A3ABAD; font-size: 1.02rem; max-width: 72ch; margin: 0 0 1.1rem 0; }
  .mt-figures { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
    border-top: 1px solid #3A464B; border-bottom: 1px solid #3A464B; margin: 0.6rem 0 1.6rem 0; }
  .mt-figure { padding: 0.75rem 1rem 0.8rem 0; }
  .mt-figure + .mt-figure { padding-left: 1rem; border-left: 1px solid #3A464B; }
  .mt-value { font-family: BarlowSemiCondensed, Barlow, sans-serif; font-weight: 600;
    font-size: 1.75rem; line-height: 1.1; font-variant-numeric: tabular-nums; color: #E8E3D6; }
  .mt-unit { font-size: 1rem; font-weight: 500; color: #A3ABAD; margin-left: 0.2rem; }
  .mt-label { color: #A3ABAD; font-size: 0.88rem; margin-top: 0.15rem; }
  .mt-note { color: #A3ABAD; font-size: 0.85rem; line-height: 1.45; }
  .mt-footer { margin-top: 2.5rem; }
  .mt-callout { border-left: 3px solid #D19A3B; padding: 0.2rem 0 0.2rem 1rem; color: #E8E3D6;
    max-width: 60ch; }
  .mt-hole { color: #A3ABAD; font-size: 0.95rem; margin: -0.3rem 0 0.4rem 0; }
  @media (max-width: 760px) {
    .mt-figures { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .mt-figure:nth-child(3) { padding-left: 0; border-left: 0; }
  }
  /* Sin mouse, las barras de herramientas quedan fijas y tapan leyendas y textos: de la de
     los gráficos se deja solo "pantalla completa". */
  @media (max-width: 760px) and (hover: none) {
    .modebar-group:not(:last-child), [data-testid="stElementToolbar"] { display: none !important; }
  }
</style>
"""


def project_root() -> Path:
    """Raíz del proyecto (`MINETWIN_ROOT` o la primera carpeta con `pyproject.toml`)."""
    env = os.environ.get("MINETWIN_ROOT")
    return Path(env) if env else find_project_root(Path(__file__).parent)


def api_url() -> str:
    """Dirección de la API (`MINETWIN_API_URL`; en Docker es `http://api:8000`)."""
    return os.environ.get("MINETWIN_API_URL", "http://127.0.0.1:8080")


RELOAD: Final = "Los datos se acaban de actualizar: recarga la página."


class NoDataError(RuntimeError):
    """Faltan los datos de una página; el mensaje dice qué hacer y se puede mostrar."""


class OldDataError(NoDataError):
    """La base se cargó antes de que existiera la tabla."""


@st.cache_data(ttl=15, show_spinner=False)
def _catalog(url: str) -> tuple[dict[str, dict[str, Any]] | None, str]:
    """Conjuntos cargados en la API, o `None` y el motivo.

    Se guarda 15 s también si falla: una API caída no debe frenar cada clic.
    """
    try:
        found = api_client.request_json(url, "/datasets")
    except ApiError as exc:
        return None, str(exc)
    return {str(d["name"]): d for d in found["items"]}, ""


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:]


def _entry(name: str) -> dict[str, Any]:
    """Ficha de un conjunto en el catálogo."""
    found, error = _catalog(api_url())
    if found is None:
        raise NoDataError(
            f"{_sentence(error)}. La web lee sus datos de la API: `make up` la levanta y "
            "`make load-postgis` carga los datos."
        )
    if name not in found:
        raise NoDataError("Los datos cargados son de una versión anterior: `make load-postgis`.")
    if missing := found[name]["missing"]:
        raise NoDataError(f"{_sentence(missing)} y después `make load-postgis`.")
    return found[name]


@dataclass
class _Slot:
    """Última versión bajada de una tabla."""

    lock: threading.Lock = field(default_factory=threading.Lock)
    version: str = ""
    frame: pd.DataFrame = field(default_factory=pd.DataFrame)


@st.cache_resource(show_spinner=False)
def _slot(url: str, name: str, table: str) -> _Slot:
    """Lugar de una tabla, común a todas las visitas."""
    del url, name, table  # solo forman parte de la clave de la caché
    return _Slot()


def _table(url: str, name: str, table: str, version: str) -> pd.DataFrame:
    """Tabla de un conjunto; se baja solo si cambió su contenido.

    Todas las visitas comparten la misma tabla, sin copiarla, y solo queda en memoria la última
    versión: el modelo de bloques ocupa unos 60 MB. Las páginas no las modifican.
    """
    slot = _slot(url, name, table)
    with slot.lock:
        if slot.version != version:
            try:
                with st.spinner("Cargando datos…"):
                    content, found = api_client.request_bytes(url, f"/datasets/{name}/{table}")
            except ApiError as exc:
                raise NoDataError(f"No se pudieron bajar los datos: {exc}.") from exc
            if found != version:
                _catalog.clear()  # hubo una carga después de leer el catálogo
                raise NoDataError(RELOAD)
            slot.frame, slot.version = from_parquet(content), version
        return slot.frame


def load(name: str) -> dict[str, pd.DataFrame]:
    """Tablas de un conjunto de `minetwin.viz.datasets`.

    Raises:
        NoDataError: si la API no responde o el conjunto no está cargado.
    """
    url = api_url()
    return {
        str(t["name"]): _table(url, name, str(t["name"]), str(t["version"]))
        for t in _entry(name)["tables"]
    }


def load_table(name: str, table: str) -> pd.DataFrame:
    """Una sola tabla de un conjunto, sin bajar las demás.

    Raises:
        NoDataError: como `load`.
        OldDataError: si el conjunto está cargado sin esa tabla.
    """
    versions = {str(t["name"]): str(t["version"]) for t in _entry(name)["tables"]}
    if table not in versions:
        raise OldDataError("Los datos cargados son de una versión anterior: `make load-postgis`.")
    return _table(api_url(), name, table, versions[table])


def require(name: str) -> dict[str, pd.DataFrame]:
    """Como `load`, pero sin datos muestra qué falta y detiene la página."""
    try:
        return load(name)
    except NoDataError as exc:
        st.error(str(exc))
        st.stop()


def version(name: str, fresh: bool = False) -> str:
    """Huella de un conjunto, para las cachés que dependen de él; vacía si no hay datos.

    Args:
        name: conjunto.
        fresh: vuelve a preguntar a la API en vez de usar el catálogo guardado (hasta 15 s).
    """
    if fresh:
        _catalog.clear()
    try:
        return "-".join(str(t["version"]) for t in _entry(name)["tables"])
    except NoDataError:
        return ""


def viewer_data() -> ViewerData:
    """Sondajes del visor; detiene la página si no hay."""
    return viewer_from(require("viewer"))


@st.cache_resource(max_entries=2, show_spinner="Cargando sólidos…")
def solids(version: str) -> dict[str, Solid]:
    """Sólidos de dominio, en caché por versión; vacío si no se generaron."""
    return solids_from(load("solids")) if version else {}


# Cada escena ocupa varios MB: se guardan las últimas.
@st.cache_resource(max_entries=8, show_spinner="Dibujando la escena…")
def scene_figure(
    root: str,
    color_by: ColorBy,
    campaigns: tuple[int, ...] | None,
    domains: tuple[str, ...] | None,
    min_au_gpt: float,
    focus: bool,
    solid_domains: tuple[str, ...] = (),
    block_layer: BlockLayer | None = None,
    block_threshold: float = 0.0,
    pit_scenario: str | None = None,
    versions: tuple[str, ...] = (),
) -> go.Figure:
    """Escena 3D en caché por filtros y versiones de sus datos (no se copia: nadie la modifica)."""
    del versions  # solo forma parte de la clave de la caché
    data = viewer_from(load("viewer"))
    viewer_filter = ViewerFilter(
        campaigns=None if campaigns is None else frozenset(campaigns),
        domains=None if domains is None else frozenset(domains),
        min_au_gpt=min_au_gpt,
    )
    selected = filter_segments(data.segments, viewer_filter)
    bounds = focus_bounds(data.collars, data.traces) if focus else None
    colors = estimation_colors(domains_config(root), data.colors)
    layers = solid_traces(solids(version("solids")), solid_domains, colors)
    if block_layer is not None:
        cells = load_table("estimation", "cells")
        layers = [*layers, *block_traces(cells, block_layer, block_threshold)]
    if pit_scenario is not None:
        layers = [*layers, pit_layer(load_table("plan", "surface"), pit_scenario)]
    return drillhole_figure(
        selected, data.traces, data.collars, color_by, data.colors, bounds, layers
    )


@st.cache_data
def variography_config(root: str) -> VariographyConfig:
    """`configs/variography.yaml`."""
    return load_variography_config(Path(root) / "configs" / "variography.yaml")


def block_layers() -> list[BlockLayer]:
    """Propiedades de los bloques disponibles para el visor (vacío sin modelo de bloques).

    Los bloques son opcionales: si la base es anterior a las celdas, avisa y el visor sigue.
    """
    if not version("estimation"):
        return []
    try:
        return available_cell_layers(load_table("estimation", "cells"))
    except OldDataError as exc:
        st.warning(f"Sin modelo de bloques. {exc}")
        return []


@st.cache_data
def kriging_config(root: str) -> KrigingConfig:
    """`configs/kriging.yaml`."""
    return load_kriging_config(Path(root) / "configs" / "kriging.yaml")


@st.cache_data
def resources_config(root: str) -> ResourcesConfig:
    """`configs/resources.yaml`."""
    return load_resources_config(Path(root) / "configs" / "resources.yaml")


@st.cache_data
def geomet_config(root: str) -> GeometConfig:
    """`configs/geomet.yaml`."""
    return load_geomet_config(Path(root) / "configs" / "geomet.yaml")


@st.cache_data
def economics_config(root: str) -> EconomicsConfig:
    """`configs/economics.yaml`."""
    return load_economics_config(Path(root) / "configs" / "economics.yaml")


@st.cache_data
def mine_plan_config(root: str) -> MinePlanConfig:
    """`configs/mine_plan.yaml`."""
    return load_mine_plan_config(Path(root) / "configs" / "mine_plan.yaml")


@st.cache_data
def plant_config(root: str) -> PlantConfig:
    """`configs/plant.yaml`."""
    return load_plant_config(Path(root) / "configs" / "plant.yaml")


@st.cache_data
def prices_config(root: str) -> PricesConfig:
    """`configs/prices.yaml`."""
    return load_prices_config(Path(root) / "configs" / "prices.yaml")


@st.cache_data
def ml_config(root: str) -> MlConfig:
    """`configs/ml.yaml`."""
    return load_ml_config(Path(root) / "configs" / "ml.yaml")


@st.cache_data
def domains_config(root: str) -> DomainsConfig:
    """`configs/domains.yaml`."""
    return load_domains_config(Path(root) / "configs" / "domains.yaml")


@st.cache_data
def case_limits(root: str) -> dict[str, tuple[float, float]]:
    """Rango de cada supuesto que acepta un caso económico (`configs/api.yaml`)."""
    ranges = load_api_config(Path(root) / "configs" / "api.yaml").economics.ranges
    return {name: (float(low), float(high)) for name, (low, high) in ranges.items()}


@st.cache_data
def cutoff_gpt(root: str) -> float:
    """Ley de corte del proyecto (g/t Au, `configs/contrast.yaml`)."""
    return load_contrast_config(Path(root) / "configs" / "contrast.yaml").cutoff_gpt


def apply_style() -> None:
    """Inyecta los ajustes de estilo de la página."""
    st.html(_CSS)


@st.cache_data(ttl=15, show_spinner=False)
def served_models(url: str) -> tuple[dict[str, Any] | None, str]:
    """Modelos que ofrece la API, o `None` y el motivo.

    Se guarda 15 s también si falla: una API caída no debe frenar cada clic de la página.
    """
    try:
        return api_client.request_json(url, "/ml/models", timeout_s=8), ""
    except ApiError as exc:
        return None, str(exc)


def solve_case(changes: dict[str, float], timeout_s: float = 60.0) -> dict[str, Any]:
    """Pide un caso económico a la API y espera su resultado.

    Args:
        changes: supuestos distintos de los vigentes, con los nombres de la API.
        timeout_s: espera máxima (s).

    Returns:
        `result` del caso (`feasible`, `npv_usd`, `years`, …).

    Raises:
        ApiError: si la API no responde, rechaza el caso o no lo termina a tiempo.
    """
    url, limit = api_url(), time.monotonic() + timeout_s
    run = api_client.request_json(url, "/economics/run", changes)
    while run["status"] in ("queued", "running"):
        if time.monotonic() > limit:
            raise ApiError("el caso está tardando demasiado: vuelve a pedirlo en un momento")
        time.sleep(0.3)
        run = api_client.request_json(url, f"/economics/runs/{run['id']}")
    if run["status"] == "failed":
        raise ApiError(str(run["error"]))
    result: dict[str, Any] = run["result"]
    return result


def page_footer() -> None:
    """Aviso académico al pie del contenido (visible aunque la barra lateral esté cerrada)."""
    st.html(f'<p class="mt-note mt-footer">{DISCLAIMER}.</p>')


def figures(items: list[tuple[str, str, str]]) -> None:
    """Franja de cifras: `(valor, unidad, rótulo)` por celda."""
    cells = "".join(
        f'<div class="mt-figure"><div class="mt-value">{value}'
        f'<span class="mt-unit">{unit}</span></div><div class="mt-label">{label}</div></div>'
        for value, unit, label in items
    )
    st.html(f'<div class="mt-figures">{cells}</div>')
