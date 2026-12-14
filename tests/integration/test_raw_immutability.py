"""Inmutabilidad de `data/00_raw/` contra `data/raw_manifest.json` (tarea 1.1, PLAN §3.4).

`data/` no se versiona: en CI (sin datos) la prueba se omite. En local, si el manifiesto existe,
cualquier archivo faltante, sobrante o modificado en `data/00_raw/` hace fallar `make check`.
"""

from pathlib import Path

import pytest

from minetwin.config import find_project_root, load_project_config
from minetwin.io.manifest import read_manifest, verify_raw

ROOT = find_project_root(Path(__file__).parent)
CONFIG = load_project_config(ROOT / "configs" / "project.yaml")
MANIFEST = CONFIG.paths.resolve("raw_manifest", ROOT)
RAW = CONFIG.paths.resolve("raw", ROOT)


@pytest.mark.skipif(
    not MANIFEST.is_file(), reason="sin data/raw_manifest.json (datos no versionados)"
)
def test_raw_data_matches_manifest() -> None:
    diff = verify_raw(RAW, read_manifest(MANIFEST))
    assert diff.ok, diff.describe()
