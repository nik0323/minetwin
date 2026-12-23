"""Los notebooks se versionan sin salidas: derivan de datos sin permiso de publicar (§3.4)."""

import json
from pathlib import Path

import pytest

from minetwin.config import find_project_root

NOTEBOOKS = sorted((find_project_root(Path(__file__).parent) / "notebooks").glob("*.ipynb"))


def test_there_is_at_least_one_notebook() -> None:
    assert NOTEBOOKS


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_has_no_outputs(path: Path) -> None:
    cells = json.loads(path.read_text(encoding="utf-8"))["cells"]
    code = [c for c in cells if c["cell_type"] == "code"]
    assert all(not c["outputs"] and c["execution_count"] is None for c in code)


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_is_numbered(path: Path) -> None:
    assert path.name[:2].isdigit()
    assert path.name[2] == "_"


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_uses_the_same_samples_as_the_pipeline(path: Path) -> None:
    """Quien lee `intervals_merged` deja fuera los sondajes de posición dudosa (ADR-033)."""
    text = path.read_text(encoding="utf-8")
    assert "intervals_merged.parquet" not in text or "estimation_intervals(" in text
