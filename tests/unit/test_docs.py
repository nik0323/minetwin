"""Contrato de la documentación (tarea 0.4): ADRs según la plantilla (PLAN §11) y nav."""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from minetwin.config import find_project_root

ROOT = find_project_root(Path(__file__).parent)
DOCS = ROOT / "docs"
ADR_DIR = DOCS / "adr"
ADR_FILE = re.compile(r"^(\d{3})-[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
TITLE = re.compile(r"^# ADR-(\d{3}): \S.*$")
STATUS = re.compile(
    r"^Fecha: \d{4}-\d{2}-\d{2} {3}Estado: (propuesto|aceptado|reemplazado por ADR-\d{3})$"
)
SECTIONS = (
    "## Contexto",
    "## Decisión",
    "## Alternativas consideradas",
    "## Consecuencias (positivas / negativas)",
)


def adr_files() -> list[Path]:
    return sorted(p for p in ADR_DIR.glob("*.md") if ADR_FILE.match(p.name))


def nav_paths(node: Any) -> set[str]:
    """Rutas .md referenciadas en el `nav` de mkdocs.yml (recursivo)."""
    if isinstance(node, str):
        return {node} if node.endswith(".md") else set()
    if isinstance(node, list):
        return set().union(*(nav_paths(n) for n in node)) if node else set()
    if isinstance(node, dict):
        return set().union(*(nav_paths(v) for v in node.values())) if node else set()
    return set()


@pytest.fixture(scope="module")
def mkdocs() -> dict[str, Any]:
    data = yaml.safe_load((ROOT / "mkdocs.yml").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_only_adr_files_or_known_pages_in_adr_dir() -> None:
    allowed = {"index.md", "plantilla.md"}
    stray = [
        p.name for p in ADR_DIR.glob("*.md") if p.name not in allowed and not ADR_FILE.match(p.name)
    ]
    assert not stray, f"Nombres de ADR inválidos (usar NNN-titulo.md): {stray}"


def test_adr_numbers_are_contiguous_from_001() -> None:
    numbers = [int(ADR_FILE.match(p.name).group(1)) for p in adr_files()]  # type: ignore[union-attr]
    assert numbers == list(range(1, len(numbers) + 1))


@pytest.mark.parametrize("path", adr_files(), ids=lambda p: p.name)
def test_adr_follows_template(path: Path) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    title = TITLE.match(lines[0])
    assert title, f"título inválido: {lines[0]!r}"
    assert title.group(1) == path.name[:3], "el número del título no coincide con el archivo"
    assert STATUS.match(lines[1]), f"línea de fecha/estado inválida: {lines[1]!r}"
    positions = [lines.index(s) for s in SECTIONS]
    assert positions == sorted(positions), "secciones fuera de orden"


def test_every_adr_in_nav_and_index(mkdocs: dict[str, Any]) -> None:
    in_nav = nav_paths(mkdocs["nav"])
    index = (ADR_DIR / "index.md").read_text(encoding="utf-8")
    for path in adr_files():
        assert f"adr/{path.name}" in in_nav, f"{path.name} falta en el nav de mkdocs.yml"
        assert f"({path.name})" in index, f"{path.name} falta en docs/adr/index.md"


def test_nav_targets_exist(mkdocs: dict[str, Any]) -> None:
    missing = [p for p in nav_paths(mkdocs["nav"]) if not (DOCS / p).is_file()]
    assert not missing


def test_docs_config_follows_plan(mkdocs: dict[str, Any]) -> None:
    assert mkdocs["docs_dir"] == "docs"
    assert mkdocs["theme"]["name"] == "material"
    assert mkdocs["strict"] is True
