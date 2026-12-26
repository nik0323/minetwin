"""Parámetros que necesitan las páginas de la web, leídos una vez al arrancar."""

from dataclasses import dataclass
from pathlib import Path

from minetwin.config import (
    MlConfig,
    PlantConfig,
    VariographyConfig,
    load_contrast_config,
    load_ml_config,
    load_plant_config,
    load_variography_config,
)


@dataclass(frozen=True)
class PagesConfig:
    """Configuraciones de las páginas.

    Attributes:
        cutoff_gpt: ley de corte de los recursos (g/t Au), de `contrast.yaml`.
        variography: `variography.yaml`.
        ml: `ml.yaml`.
        plant: `plant.yaml`.
    """

    cutoff_gpt: float
    variography: VariographyConfig
    ml: MlConfig
    plant: PlantConfig


def load_pages_config(configs: Path) -> PagesConfig:
    """Lee los archivos.

    Args:
        configs: carpeta `configs/`.

    Returns:
        Las configuraciones.
    """
    return PagesConfig(
        load_contrast_config(configs / "contrast.yaml").cutoff_gpt,
        load_variography_config(configs / "variography.yaml"),
        load_ml_config(configs / "ml.yaml"),
        load_plant_config(configs / "plant.yaml"),
    )
