"""Pruebas de semillas reproducibles (PLAN §9.2)."""

import random

import numpy as np
from hypothesis import given
from hypothesis import strategies as st

from minetwin.utils.seeds import derive_seed, make_rng, set_global_seeds


def test_derive_seed_is_deterministic() -> None:
    assert derive_seed(42, "sgs", 7) == derive_seed(42, "sgs", 7)


def test_derive_seed_depends_on_keys_and_base() -> None:
    base = derive_seed(42, "sgs", 7)
    assert derive_seed(42, "sgs", 8) != base
    assert derive_seed(43, "sgs", 7) != base
    assert derive_seed(42, "ml", 7) != base


def test_derive_seed_distinguishes_str_and_int_keys() -> None:
    assert derive_seed(42, "1") != derive_seed(42, 1)


@given(st.integers(min_value=0, max_value=2**63), st.lists(st.text() | st.integers(min_value=0)))
def test_derive_seed_is_uint32(base: int, keys: list[str | int]) -> None:
    seed = derive_seed(base, *keys)
    assert 0 <= seed < 2**32


def test_make_rng_reproducible_and_independent() -> None:
    a = make_rng(42, "sgs", 0).random(5)
    b = make_rng(42, "sgs", 0).random(5)
    c = make_rng(42, "sgs", 1).random(5)
    np.testing.assert_array_equal(a, b)
    assert not np.array_equal(a, c)


def test_set_global_seeds_fixes_stdlib_and_numpy_legacy() -> None:
    set_global_seeds(123)
    first = (random.random(), np.random.random())  # noqa: NPY002
    set_global_seeds(123)
    second = (random.random(), np.random.random())  # noqa: NPY002
    assert first == second
