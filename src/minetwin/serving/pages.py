"""Parámetros que necesitan las páginas de la web, leídos una vez al arrancar."""

from dataclasses import dataclass
from pathlib import Path

from minetwin.config import (
    GrindingConfig,
    MlConfig,
    PlantConfig,
    VariographyConfig,
    load_contrast_config,
    load_economics_config,
    load_grinding_config,
    load_ml_config,
    load_plant_config,
    load_variography_config,
)


@dataclass(frozen=True)
class PagesConfig:
    """Configuraciones de las páginas.

    Attributes:
        cutoff_gpt: ley de corte de los recursos (g/t Au), de `contrast.yaml`.
        price_usd_oz: precio del oro del caso base (USD/oz), de `economics.yaml`.
        variography: `variography.yaml`.
        ml: `ml.yaml`.
        plant: `plant.yaml`.
        grinding: `grinding.yaml`.
    """

    cutoff_gpt: float
    price_usd_oz: float
    variography: VariographyConfig
    ml: MlConfig
    plant: PlantConfig
    grinding: GrindingConfig


def load_pages_config(configs: Path) -> PagesConfig:
    """Lee los archivos.

    Args:
        configs: carpeta `configs/`.

    Returns:
        Las configuraciones.
    """
    return PagesConfig(
        load_contrast_config(configs / "contrast.yaml").cutoff_gpt,
        load_economics_config(configs / "economics.yaml").revenue.price_usd_oz,
        load_variography_config(configs / "variography.yaml"),
        load_ml_config(configs / "ml.yaml"),
        load_plant_config(configs / "plant.yaml"),
        load_grinding_config(configs / "grinding.yaml"),
    )
