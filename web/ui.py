"""Piezas comunes de la web: raíz del proyecto, carga de datos en caché, estilos y aviso.

La web solo orquesta (CLAUDE.md): la lógica está en `minetwin.viz`. La raíz del proyecto se toma
de `MINETWIN_ROOT` o se busca hacia arriba desde este archivo.
"""

import os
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
    PricesConfig,
    ResourcesConfig,
    VariographyConfig,
    find_project_root,
    load_composites_config,
    load_contrast_config,
    load_domains_config,
    load_economics_config,
    load_geomet_config,
    load_kriging_config,
    load_mine_plan_config,
    load_ml_config,
    load_prices_config,
    load_project_config,
    load_resources_config,
    load_silver_config,
    load_solids_config,
    load_variography_config,
)
from minetwin.economics.prices_io import PriceResult
from minetwin.io import api_client
from minetwin.io.api_client import ApiError
from minetwin.viz.block_model3d import (
    BlockLayer,
    available_block_layers,
    block_traces,
    parent_cells,
)
from minetwin.viz.domains import load_domain_tables
from minetwin.viz.drillholes3d import (
    ColorBy,
    ViewerFilter,
    drillhole_figure,
    filter_segments,
    focus_bounds,
)
from minetwin.viz.estimation import estimation_stamp, load_estimation
from minetwin.viz.geomet import geomet_stamp, load_geomet
from minetwin.viz.ml import load_ml, ml_stamp
from minetwin.viz.pit import load_pit, pit_stamp
from minetwin.viz.plan import load_plan, pit_layer, plan_stamp
from minetwin.viz.prices import load_prices, prices_stamp
from minetwin.viz.resources import load_resources, resources_stamp
from minetwin.viz.simulation import load_simulation, simulation_stamp
from minetwin.viz.solids import Solid, estimation_colors, load_solids, solid_traces, solids_stamp
from minetwin.viz.validation import load_validation, validation_stamp
from minetwin.viz.variography import load_variography, variography_stamp
from minetwin.viz.viewer_data import ViewerData, load_viewer_data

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
</style>
"""


def project_root() -> Path:
    """Raíz del proyecto (`MINETWIN_ROOT` o la primera carpeta con `pyproject.toml`)."""
    env = os.environ.get("MINETWIN_ROOT")
    return Path(env) if env else find_project_root(Path(__file__).parent)


@st.cache_data(show_spinner="Cargando sondajes…")
def viewer_data(root: str) -> ViewerData:
    """Tablas del visor, en caché por raíz del proyecto."""
    base = Path(root)
    gold = load_project_config(base / "configs" / "project.yaml").paths.resolve("gold", base)
    mapping = load_silver_config(base / "configs" / "silver.yaml").domain_mapping_path(base)
    return load_viewer_data(gold, mapping)


def _gold(root: str) -> Path:
    base = Path(root)
    return load_project_config(base / "configs" / "project.yaml").paths.resolve("gold", base)


def solids_version(root: str) -> float:
    """Versión de los sólidos en disco: cambia al correr `make solids` con la web levantada."""
    return solids_stamp(_gold(root))


@st.cache_resource(max_entries=2, show_spinner="Cargando sólidos…")
def solids(root: str, version: float) -> dict[str, Solid]:
    """Sólidos de dominio (`make solids`), en caché por versión; vacío si no se generaron."""
    del version  # solo forma parte de la clave de la caché
    return load_solids(_gold(root))


@st.cache_resource(max_entries=24, show_spinner="Dibujando la escena…")
def scene_figure(
    root: str,
    color_by: ColorBy,
    campaigns: tuple[int, ...] | None,
    domains: tuple[str, ...] | None,
    min_au_gpt: float,
    focus: bool,
    solid_domains: tuple[str, ...] = (),
    solids_version: float = 0.0,
    block_layer: BlockLayer | None = None,
    block_threshold: float = 0.0,
    blocks_version: float = 0.0,
    pit_scenario: str | None = None,
    plan_version: float = 0.0,
) -> go.Figure:
    """Escena 3D en caché por filtros y sólidos (no se copia: la figura no se modifica después)."""
    data = viewer_data(root)
    viewer_filter = ViewerFilter(
        campaigns=None if campaigns is None else frozenset(campaigns),
        domains=None if domains is None else frozenset(domains),
        min_au_gpt=min_au_gpt,
    )
    selected = filter_segments(data.segments, viewer_filter)
    bounds = focus_bounds(data.collars, data.traces) if focus else None
    colors = estimation_colors(domains_config(root), data.colors)
    layers = solid_traces(solids(root, solids_version), solid_domains, colors)
    if block_layer is not None:
        cells = block_cells(root, blocks_version)
        layers = [*layers, *block_traces(cells, block_layer, block_threshold)]
    if pit_scenario is not None:
        layers = [*layers, pit_layer(plan_tables(root, plan_version)["surface"], pit_scenario)]
    return drillhole_figure(
        selected, data.traces, data.collars, color_by, data.colors, bounds, layers
    )


@st.cache_data(show_spinner="Cargando dominios…")
def domain_tables(root: str) -> dict[str, pd.DataFrame]:
    """Tablas de la validación de dominios, en caché por raíz del proyecto."""
    base = Path(root)
    gold = load_project_config(base / "configs" / "project.yaml").paths.resolve("gold", base)
    return load_domain_tables(gold)


def variography_version(root: str) -> float:
    """Versión de la variografía en disco: cambia al correr `make variography`."""
    return variography_stamp(_gold(root))


@st.cache_data(max_entries=2, show_spinner="Cargando variogramas…")
def variography_tables(root: str, version: float) -> dict[str, pd.DataFrame]:
    """Tablas de la variografía, en caché por raíz y versión."""
    del version  # solo forma parte de la clave de la caché
    return load_variography(_gold(root))


@st.cache_data
def variography_config(root: str) -> VariographyConfig:
    """`configs/variography.yaml`."""
    return load_variography_config(Path(root) / "configs" / "variography.yaml")


@st.cache_data(max_entries=2, show_spinner="Agrupando el modelo de bloques…")
def block_cells(root: str, version: float) -> pd.DataFrame:
    """Bloques agrupados en las celdas de los sólidos, para el visor 3D (caché por versión)."""
    base = Path(root)
    cell_m = load_solids_config(base / "configs" / "solids.yaml").cell_m
    size = kriging_config(root).block_size_m
    factor = tuple(round(cell_m / s) for s in size)
    return parent_cells(estimation_tables(root, version)["blocks"], factor)


def block_layers(root: str, version: float) -> list[BlockLayer]:
    """Propiedades de los bloques disponibles para el visor (vacío sin modelo de bloques)."""
    return available_block_layers(estimation_tables(root, version)["blocks"]) if version else []


def estimation_version(root: str) -> float:
    """Versión del modelo de bloques y sus capas (IK, SGS, categorías) en disco."""
    return estimation_stamp(_gold(root))


@st.cache_data
def kriging_config(root: str) -> KrigingConfig:
    """`configs/kriging.yaml`."""
    return load_kriging_config(Path(root) / "configs" / "kriging.yaml")


@st.cache_data(max_entries=2, show_spinner="Cargando el modelo de bloques…")
def estimation_tables(root: str, version: float) -> dict[str, pd.DataFrame]:
    """Modelo de bloques, resumen y compósitos, en caché por raíz y versión."""
    del version  # solo forma parte de la clave de la caché
    composites = load_composites_config(Path(root) / "configs" / "composites.yaml")
    table = composites.table_name(composites.default_length_m)
    return load_estimation(_gold(root), table, kriging_config(root).variable)


def validation_version(root: str) -> float:
    """Versión de la validación en disco: cambia al correr `make validation`."""
    return validation_stamp(_gold(root))


@st.cache_data(max_entries=2, show_spinner="Cargando la validación…")
def validation_tables(root: str, version: float) -> dict[str, pd.DataFrame]:
    """Tablas de la validación del modelo, en caché por raíz y versión."""
    del version  # solo forma parte de la clave de la caché
    return load_validation(_gold(root))


def simulation_version(root: str) -> float:
    """Versión de la validación de la SGS en disco: cambia al correr `make sgs-validation`."""
    return simulation_stamp(_gold(root))


@st.cache_data(max_entries=2, show_spinner="Cargando la validación de la simulación…")
def simulation_tables(root: str, version: float) -> dict[str, pd.DataFrame]:
    """Tablas de la validación de la SGS, en caché por raíz y versión."""
    del version  # solo forma parte de la clave de la caché
    return load_simulation(_gold(root))


@st.cache_data
def resources_config(root: str) -> ResourcesConfig:
    """`configs/resources.yaml`."""
    return load_resources_config(Path(root) / "configs" / "resources.yaml")


def resources_version(root: str) -> float:
    """Versión de los recursos en disco: cambia al correr `make resources`."""
    return resources_stamp(_gold(root))


@st.cache_data(max_entries=2, show_spinner="Cargando recursos…")
def resources_tables(root: str, version: float) -> dict[str, pd.DataFrame]:
    """Curvas tonelaje-ley y tonelaje por certeza, en caché por raíz y versión."""
    del version  # solo forma parte de la clave de la caché
    return load_resources(_gold(root))


@st.cache_data
def geomet_config(root: str) -> GeometConfig:
    """`configs/geomet.yaml`."""
    return load_geomet_config(Path(root) / "configs" / "geomet.yaml")


def geomet_version(root: str) -> float:
    """Versión de la geometalurgia en disco: cambia al correr `make geomet`."""
    return geomet_stamp(_gold(root))


@st.cache_data(max_entries=2, show_spinner="Cargando geometalurgia…")
def geomet_tables(root: str, version: float) -> dict[str, pd.DataFrame]:
    """Resumen, clases de As y sensibilidad, en caché por raíz y versión."""
    del version  # solo forma parte de la clave de la caché
    return load_geomet(_gold(root))


@st.cache_data
def economics_config(root: str) -> EconomicsConfig:
    """`configs/economics.yaml`."""
    return load_economics_config(Path(root) / "configs" / "economics.yaml")


def pit_version(root: str) -> float:
    """Versión del rajo en disco: cambia al correr `make pit`."""
    return pit_stamp(_gold(root))


@st.cache_data(max_entries=2, show_spinner="Cargando rajo…")
def pit_tables(root: str, version: float) -> dict[str, pd.DataFrame]:
    """Escenarios, sensibilidad y superficie del rajo, en caché por raíz y versión."""
    del version  # solo forma parte de la clave de la caché
    return load_pit(_gold(root))


@st.cache_data
def mine_plan_config(root: str) -> MinePlanConfig:
    """`configs/mine_plan.yaml`."""
    return load_mine_plan_config(Path(root) / "configs" / "mine_plan.yaml")


def plan_version(root: str) -> float:
    """Versión del plan en disco: cambia al correr `make plan`."""
    return plan_stamp(_gold(root))


@st.cache_data(max_entries=2, show_spinner="Cargando plan…")
def plan_tables(root: str, version: float) -> dict[str, pd.DataFrame]:
    """Tablas del plan minero, en caché por raíz y versión."""
    del version  # solo forma parte de la clave de la caché
    return load_plan(_gold(root))


@st.cache_data
def prices_config(root: str) -> PricesConfig:
    """`configs/prices.yaml`."""
    return load_prices_config(Path(root) / "configs" / "prices.yaml")


def prices_version(root: str) -> float:
    """Versión de los precios en disco: cambia al correr `make prices` o el job `precios`."""
    return prices_stamp(_gold(root))


@st.cache_data(max_entries=2, show_spinner="Cargando precios…")
def price_tables(root: str, version: float) -> PriceResult:
    """Tablas de precios, en caché por raíz y versión."""
    del version  # solo forma parte de la clave de la caché
    return load_prices(_gold(root))


@st.cache_data
def ml_config(root: str) -> MlConfig:
    """`configs/ml.yaml`."""
    return load_ml_config(Path(root) / "configs" / "ml.yaml")


def ml_version(root: str) -> float:
    """Versión de los casos de ML en disco: cambia al correr `make ml`."""
    return ml_stamp(_gold(root))


@st.cache_data(max_entries=2, show_spinner="Cargando machine learning…")
def ml_tables(root: str, version: float) -> dict[str, pd.DataFrame]:
    """Tablas `ml_*`, en caché por raíz y versión."""
    del version  # solo forma parte de la clave de la caché
    return load_ml(_gold(root))


@st.cache_data
def domains_config(root: str) -> DomainsConfig:
    """`configs/domains.yaml`."""
    return load_domains_config(Path(root) / "configs" / "domains.yaml")


@st.cache_data
def cutoff_gpt(root: str) -> float:
    """Ley de corte del proyecto (g/t Au, `configs/contrast.yaml`)."""
    return load_contrast_config(Path(root) / "configs" / "contrast.yaml").cutoff_gpt


def apply_style() -> None:
    """Inyecta los ajustes de estilo de la página."""
    st.html(_CSS)


def api_url() -> str:
    """Dirección de la API (`MINETWIN_API_URL`; en Docker es `http://api:8000`)."""
    return os.environ.get("MINETWIN_API_URL", "http://127.0.0.1:8080")


@st.cache_data(ttl=15, show_spinner=False)
def served_models(url: str) -> tuple[dict[str, Any] | None, str]:
    """Modelos que ofrece la API, o `None` y el motivo.

    Se guarda 15 s también si falla: una API caída no debe frenar cada clic de la página.
    """
    try:
        return api_client.request_json(url, "/ml/models", timeout_s=8), ""
    except ApiError as exc:
        return None, str(exc)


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
