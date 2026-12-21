"""Configuración común de pytest.

Los núcleos numba (kriging, 4.2) corren sin compilar en la suite para que la cobertura vea su
código; `tests/unit/test_kriging.py` los compila en un subproceso y compara los resultados.
Debe fijarse antes de que se importe numba.
"""

import os

os.environ.setdefault("NUMBA_DISABLE_JIT", "1")
