"""Pseudoflow y precedencias del rajo (tarea 6.2, PLAN §6 M8)."""

from itertools import product

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy.sparse import csr_array
from scipy.sparse.csgraph import maximum_flow

from minetwin.economics.pit_optimization import (
    max_closure,
    optimal_pit,
    precedence_offsets,
)


def csr(n: int, arcs: list[tuple[int, int]]) -> tuple[np.ndarray, np.ndarray]:
    """Arcos `(bloque, bloque que hay que sacar antes)` en formato CSR."""
    ordered = sorted(arcs)
    counts = np.bincount([a for a, _ in ordered], minlength=n)
    indptr = np.concatenate([[0], np.cumsum(counts)]).astype(np.int64)
    return indptr, np.array([b for _, b in ordered], dtype=np.int32)


def is_closed(mask: np.ndarray, arcs: list[tuple[int, int]]) -> bool:
    return all(mask[b] for a, b in arcs if mask[a])


def brute_force(values: np.ndarray, arcs: list[tuple[int, int]]) -> int:
    best = 0
    for choice in product([False, True], repeat=len(values)):
        mask = np.array(choice)
        if is_closed(mask, arcs):
            best = max(best, int(values[mask].sum()))
    return best


def min_cut_value(values: np.ndarray, indptr: np.ndarray, indices: np.ndarray) -> int:
    """Valor óptimo con el flujo máximo de scipy, como referencia independiente."""
    n = len(values)
    source, sink = n, n + 1
    tail = np.repeat(np.arange(n), np.diff(indptr))
    ore, waste = np.flatnonzero(values > 0), np.flatnonzero(values < 0)
    rows = np.concatenate([tail, np.full(len(ore), source), waste])
    cols = np.concatenate([indices, ore, np.full(len(waste), sink)])
    unlimited = int(values[ore].sum()) + 1
    caps = np.concatenate([np.full(len(tail), unlimited), values[ore], -values[waste]])
    graph = csr_array((caps.astype(np.int32), (rows, cols)), shape=(n + 2, n + 2))
    return int(values[ore].sum()) - int(maximum_flow(graph, source, sink).flow_value)


def test_textbook_section_with_one_ore_block() -> None:
    # Sección 2D con talud 1:1. El mineral (+10) pide sacar 3 bloques de −1 arriba: neto +7.
    values = np.array([-1, -1, -1, -1, -1, -5, 10, -5], dtype=np.int64)
    arcs = [(5, 0), (5, 1), (5, 2), (6, 1), (6, 2), (6, 3), (7, 2), (7, 3), (7, 4)]
    mask = max_closure(values, *csr(8, arcs))
    assert np.flatnonzero(mask).tolist() == [1, 2, 3, 6]
    assert values[mask].sum() == 7


def test_ore_that_does_not_pay_its_stripping_stays() -> None:
    mask = max_closure(
        np.array([-4, -4, -4, 11], dtype=np.int64), *csr(4, [(3, 0), (3, 1), (3, 2)])
    )
    assert not mask.any()


def test_two_ore_blocks_share_the_stripping() -> None:
    # Ninguno paga solo el estéril (−10); juntos sí. Un cono flotante bloque a bloque no lo ve.
    mask = max_closure(np.array([-10, 6, 6], dtype=np.int64), *csr(3, [(1, 0), (2, 0)]))
    assert mask.all()


def test_a_break_even_pit_is_not_mined() -> None:
    assert not max_closure(np.array([-5, 5], dtype=np.int64), *csr(2, [(1, 0)])).any()


def test_empty_problem() -> None:
    mask = max_closure(np.zeros(0, dtype=np.int64), np.zeros(1, np.int64), np.zeros(0, np.int32))
    assert mask.shape == (0,)


@settings(max_examples=150, deadline=None)
@given(st.data())
def test_matches_brute_force_on_small_graphs(data: st.DataObject) -> None:
    n = data.draw(st.integers(1, 9))
    values = np.array(data.draw(st.lists(st.integers(-9, 9), min_size=n, max_size=n)), np.int64)
    pairs = [(a, b) for a in range(n) for b in range(a)]
    arcs = data.draw(st.lists(st.sampled_from(pairs), unique=True)) if pairs else []
    mask = max_closure(values, *csr(n, arcs))
    assert is_closed(mask, arcs)
    assert values[mask].sum() == brute_force(values, arcs)


@pytest.mark.parametrize("seed", range(6))
def test_matches_scipy_max_flow_on_block_models(seed: int) -> None:
    rng = np.random.default_rng(seed)
    shape = (12, 11, 7)
    values = rng.integers(-60, -5, shape)
    ore = rng.random(shape) < 0.12
    values[ore] = rng.integers(50, 900, int(ore.sum()))
    offsets = precedence_offsets((20.0, 20.0, 10.0), 45.0, 6)
    pit = optimal_pit(values, np.ones(shape, dtype=np.bool_), offsets)
    index = np.arange(values.size).reshape(shape)
    arcs = []
    for (i, j, k), (di, dj, dk) in product(np.ndindex(shape), offsets.tolist()):
        a, b, c = i + di, j + dj, k + dk
        if 0 <= a < shape[0] and 0 <= b < shape[1] and c < shape[2]:
            arcs.append((int(index[i, j, k]), int(index[a, b, c])))
    assert is_closed(pit.ravel(), arcs)
    reference = min_cut_value(values.ravel(), *csr(values.size, arcs))
    assert reference > 0
    assert values[pit].sum() == reference


def test_cubic_blocks_at_45_degrees_need_five_then_nine_blocks() -> None:
    offsets = precedence_offsets((10.0, 10.0, 10.0), 45.0, 2)
    first = {(i, j) for i, j, k in offsets.tolist() if k == 1}
    assert first == {(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)}
    # A dos bancos el radio es 20 m: (1, 1) y (2, 0) ya salen de repetir el primer banco.
    assert not [o for o in offsets.tolist() if o[2] == 2]


@pytest.mark.parametrize("slope", [35.0, 45.0, 52.0])
def test_offsets_reproduce_the_slope_cone_without_redundancy(slope: float) -> None:
    # A la altura de un rajo real: con pocos bancos el cono parece exacto y arriba no lo es.
    size, benches = (20.0, 20.0, 10.0), 40
    offsets = [tuple(o) for o in precedence_offsets(size, slope, benches).tolist()]
    reached: set[tuple[int, int, int]] = {(0, 0, 0)}
    frontier = [(0, 0, 0)]
    while frontier:
        i, j, k = frontier.pop()
        for di, dj, dk in offsets:
            step = (i + di, j + dj, k + dk)
            if step[2] <= benches and step not in reached:
                reached.add(step)
                frontier.append(step)
    reach = int(benches * 10 / np.tan(np.radians(slope)) / 20) + 1
    cone = {
        (i, j, k)
        for k in range(1, benches + 1)
        for i, j in product(range(-reach, reach + 1), repeat=2)
        if np.hypot(20 * i, 20 * j) <= k * 10 / np.tan(np.radians(slope)) + 1e-6
    }
    assert reached - {(0, 0, 0)} == cone


def test_slope_goes_through_air_on_steep_ground() -> None:
    # Mineral bajo una ladera: entre él y la roca de arriba al lado hay aire, y el cono la alcanza.
    values = np.full((3, 1, 3), -1, dtype=np.int64)
    values[1, 0, 0] = 20
    rock = np.ones((3, 1, 3), dtype=np.bool_)
    rock[1, 0, 1:] = False
    rock[0, 0, 1:] = False
    values[~rock] = 0
    offsets = np.array([[0, 0, 1], [1, 0, 2]])
    pit = optimal_pit(values, rock, offsets)
    assert pit[2, 0, 2]  # se alcanza a dos bancos
    offsets = np.array([[0, 0, 1], [1, 0, 1]])
    pit = optimal_pit(values, rock, offsets)
    assert pit[1, 0, 0]
    assert pit[2, 0, 1]
    assert pit[2, 0, 2]
    assert not pit[~rock].any()


def test_a_cone_that_leaves_the_model_is_rejected() -> None:
    values = np.full((2, 1, 2), -1, dtype=np.int64)
    values[1, 0, 0] = 20
    offsets = np.array([[0, 0, 1], [1, 0, 1]])
    with pytest.raises(ValueError, match="se sale del modelo"):
        optimal_pit(values, np.ones(values.shape, dtype=np.bool_), offsets, margin=True)


def test_without_ore_there_is_no_pit() -> None:
    values = np.full((3, 3, 2), -1, dtype=np.int64)
    pit = optimal_pit(values, np.ones(values.shape, dtype=np.bool_), np.array([[0, 0, 1]]))
    assert not pit.any()


def test_slope_must_be_between_0_and_90() -> None:
    with pytest.raises(ValueError, match="talud"):
        precedence_offsets((10.0, 10.0, 10.0), 90.0, 3)
