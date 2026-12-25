"""La web arranca sin las librerías de cálculo (ADR-043)."""

import ast
import subprocess
import sys

from tests.fixtures.pipeline import ROOT

COMPUTE = (
    *("scipy.interpolate", "scipy.optimize", "scipy.sparse", "scipy.spatial", "scipy.stats"),
    *("sklearn", "skimage", "lightgbm", "xarray", "zarr", "duckdb"),
)
"""Solo las usa quien calcula: sumaban ~100 MB y más de la mitad de la primera visita.

La raíz de scipy sí se carga, y es liviana: la importa numba."""


def _web_modules() -> list[str]:
    """Módulos de `minetwin` que importan las páginas."""
    found = {"ui"}
    for path in (ROOT / "web" / "views").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and str(node.module).startswith("minetwin"):
                found.add(str(node.module))
    return sorted(found)


def test_the_web_does_not_load_the_compute_libraries() -> None:
    script = (
        "import importlib, sys\n"
        f"sys.path.insert(0, {str(ROOT / 'web')!r})\n"
        f"for name in {_web_modules()!r}: importlib.import_module(name)\n"
        f"print(*[name for name in {COMPUTE!r} if name in sys.modules])\n"
    )
    done = subprocess.run(  # un proceso aparte: aquí ya están cargadas
        [sys.executable, "-c", script], capture_output=True, text=True, check=True, cwd=ROOT
    )
    assert done.stdout.split() == []
