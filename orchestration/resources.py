"""Recursos Dagster: dónde está el proyecto y su configuración.

Solo orquesta: lee `configs/*.yaml` con `minetwin.config` y resuelve rutas de las capas.
"""

from pathlib import Path

import dagster as dg

from minetwin.config import (
    DataLayer,
    EconomicsConfig,
    EdaConfig,
    GrindingConfig,
    IngestConfig,
    PlantConfig,
    PricesConfig,
    ProjectConfig,
    SilverConfig,
    VariographyConfig,
    find_project_root,
    load_economics_config,
    load_eda_config,
    load_grinding_config,
    load_ingest_config,
    load_plant_config,
    load_prices_config,
    load_project_config,
    load_silver_config,
    load_variography_config,
)
from minetwin.io.external import http_get


class ProjectPaths(dg.ConfigurableResource):
    """Raíz del proyecto (con `pyproject.toml` y `configs/`) y rutas de sus capas de datos.

    Attributes:
        root: ruta absoluta de la raíz; vacío = buscarla hacia arriba desde el directorio actual
            (en el contenedor de Dagster es `/opt/minetwin`).
    """

    root: str = ""

    def root_path(self) -> Path:
        """Raíz del proyecto."""
        return Path(self.root) if self.root else find_project_root(Path.cwd())

    def project(self) -> ProjectConfig:
        """`configs/project.yaml`."""
        return load_project_config(self.root_path() / "configs" / "project.yaml")

    def ingest(self) -> IngestConfig:
        """`configs/ingest.yaml`."""
        return load_ingest_config(self.root_path() / "configs" / "ingest.yaml")

    def silver(self) -> SilverConfig:
        """`configs/silver.yaml`."""
        return load_silver_config(self.root_path() / "configs" / "silver.yaml")

    def eda(self) -> EdaConfig:
        """`configs/eda.yaml`."""
        return load_eda_config(self.root_path() / "configs" / "eda.yaml")

    def variography(self) -> VariographyConfig:
        """`configs/variography.yaml`."""
        return load_variography_config(self.root_path() / "configs" / "variography.yaml")

    def prices(self) -> PricesConfig:
        """`configs/prices.yaml`."""
        return load_prices_config(self.root_path() / "configs" / "prices.yaml")

    def plant(self) -> PlantConfig:
        """`configs/plant.yaml`."""
        return load_plant_config(self.root_path() / "configs" / "plant.yaml")

    def grinding(self) -> GrindingConfig:
        """`configs/grinding.yaml`."""
        return load_grinding_config(self.root_path() / "configs" / "grinding.yaml")

    def economics(self) -> EconomicsConfig:
        """`configs/economics.yaml`."""
        return load_economics_config(self.root_path() / "configs" / "economics.yaml")

    def layer(self, name: DataLayer) -> Path:
        """Ruta absoluta de una capa de datos (`raw`, `bronze`, `silver`, …)."""
        return self.project().paths.resolve(name, self.root_path())


class HttpClient(dg.ConfigurableResource):
    """Acceso a la red; en los tests se reemplaza por páginas en memoria."""

    def get(self, url: str) -> bytes:
        """Contenido completo de una URL."""
        return http_get(url)
