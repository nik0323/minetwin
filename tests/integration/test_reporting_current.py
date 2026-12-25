"""Las cifras de la documentación son las de gold (tarea 11.1).

`data/` no se versiona: en CI se omite. En local, si un recálculo cambia una cifra, falla hasta
correr `make cifras` y volver a leer los textos que la citan.
"""

from pathlib import Path

import pytest

from minetwin.config import find_project_root
from minetwin.reporting.key_figures import key_figures, read_figures

ROOT = find_project_root(Path(__file__).parent)
GOLD = ROOT / "data" / "03_gold"


@pytest.mark.skipif(not (GOLD / "plan_summary.parquet").is_file(), reason="sin tablas gold")
def test_documented_figures_match_gold() -> None:
    written = read_figures(ROOT / "docs" / "cifras.json")
    current = key_figures(ROOT)
    changed = {k for k in current.keys() | written.keys() if current.get(k) != written.get(k)}
    assert not changed, f"corre `make cifras` y revisa los textos: {sorted(changed)[:10]}"
