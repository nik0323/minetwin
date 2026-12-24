"""La caché de numba no puede dejar en uso un núcleo compilado con código viejo."""

import json
import os
import subprocess
import sys

from tests.fixtures.pipeline import ROOT

_LIST = """
import importlib, json, pathlib, sys
from numba.core.caching import NullCache
from numba.core.dispatcher import Dispatcher

src = pathlib.Path(sys.argv[1])
found = []
for path in sorted(src.rglob("*.py")):
    if "jit" not in path.read_text(encoding="utf-8"):
        continue
    module = importlib.import_module(".".join(path.relative_to(src).with_suffix("").parts))
    for name, fn in vars(module).items():
        if isinstance(fn, Dispatcher) and fn.py_func.__module__ == module.__name__:
            called = [module.__dict__.get(n) for n in fn.py_func.__code__.co_names]
            foreign = [
                f.py_func.__name__
                for f in called
                if isinstance(f, Dispatcher) and f.py_func.__module__ != module.__name__
            ]
            found.append([name, not isinstance(fn._cache, NullCache), foreign])
print(json.dumps(found))
"""


def test_a_cached_kernel_calls_only_kernels_of_its_own_file() -> None:
    # numba rehace la caché de una función si cambia su archivo, no los de las que llama.
    done = subprocess.run(
        [sys.executable, "-c", _LIST, str(ROOT / "src")],
        env=os.environ | {"NUMBA_DISABLE_JIT": "0"},
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    kernels = {name: (cached, foreign) for name, cached, foreign in json.loads(done.stdout)}
    assert kernels["_sgs_kernel"][1] == ["_covariance", "_solve"]
    stale = [name for name, (cached, foreign) in kernels.items() if cached and foreign]
    assert not stale
