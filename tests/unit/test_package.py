"""Pruebas de humo: el paquete se instala, se importa y respeta la estructura del PLAN §4."""

import importlib
from importlib.metadata import version

import pytest

import minetwin

# Subpaquetes de src/minetwin/ definidos en PLAN_MAESTRO §4.
SUBPACKAGES = [
    "io",
    "schemas",
    "drillholes",
    "geology",
    "geostats",
    "block_model",
    "geomet",
    "economics",
    "ml",
    "plant",
    "maintenance",
    "geotech",
    "exploration",
    "viz",
    "reporting",
    "utils",
]


def test_version_matches_installed_metadata() -> None:
    assert minetwin.__version__ == version("minetwin")


@pytest.mark.parametrize("name", SUBPACKAGES)
def test_subpackage_is_importable(name: str) -> None:
    module = importlib.import_module(f"minetwin.{name}")
    assert module.__doc__, f"minetwin.{name} debe tener docstring que describa su alcance"
