"""Semillas reproducibles (PLAN §9.2).

Hay una única semilla global en `configs/project.yaml`. Cada proceso aleatorio (p. ej. la
realización `r` de una SGS) deriva la suya con `derive_seed(global_seed, "sgs", r)`, de modo
que agregar o reordenar procesos no cambia los resultados de los demás.
"""

import hashlib
import random

import numpy as np

_UINT32 = 2**32


def _key_to_words(key: str | int) -> list[int]:
    """Convierte una clave en palabras de 32 bits, distinguiendo `"1"` de `1`."""
    digest = hashlib.sha256(f"{type(key).__name__}:{key}".encode()).digest()
    return [int.from_bytes(digest[i : i + 4], "little") for i in range(0, 16, 4)]


def _entropy(base_seed: int, keys: tuple[str | int, ...]) -> list[int]:
    words = [base_seed % _UINT32, base_seed // _UINT32 % _UINT32]
    for key in keys:
        words.extend(_key_to_words(key))
    return words


def derive_seed(base_seed: int, *keys: str | int) -> int:
    """Deriva una semilla determinista a partir de la semilla global y claves de contexto.

    Args:
        base_seed: semilla global (entero ≥ 0, adimensional).
        *keys: claves que identifican el proceso, p. ej. `("sgs", "BX", 17)`.

    Returns:
        Entero en [0, 2³²), válido para cualquier librería que acepte semillas de 32 bits.
    """
    sequence = np.random.SeedSequence(_entropy(base_seed, keys))
    return int(sequence.generate_state(1, dtype=np.uint32)[0])


def make_rng(base_seed: int, *keys: str | int) -> np.random.Generator:
    """Crea un generador NumPy independiente para un proceso.

    Args:
        base_seed: semilla global (entero ≥ 0, adimensional).
        *keys: claves que identifican el proceso.

    Returns:
        `numpy.random.Generator` (PCG64) reproducible para esas claves.
    """
    return np.random.default_rng(np.random.SeedSequence(_entropy(base_seed, keys)))


def set_global_seeds(seed: int) -> None:
    """Fija el estado global de `random` y de `numpy.random` (API heredada).

    Solo para librerías de terceros que usan el estado global; el código propio debe
    recibir un `Generator` de `make_rng`.

    Args:
        seed: semilla (entero ≥ 0, adimensional); se reduce a 32 bits para NumPy.
    """
    random.seed(seed)
    np.random.seed(seed % _UINT32)  # noqa: NPY002
