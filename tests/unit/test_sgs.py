"""Pruebas de la simulación gaussiana secuencial (`minetwin.geostats.sgs`)."""

import json
import os
import subprocess
import sys

import numpy as np
import pytest

from minetwin.geostats.sgs import (
    TAIL_Y,
    back_transform,
    block_average,
    node_grid,
    normal_score_transform,
    relocate_data,
    search_template,
    simulate,
    unit_sill,
)
from minetwin.geostats.variography import Structure, VariogramModel

MODEL = VariogramModel(0.1, (Structure(0.9, 30.0, 30.0, 15.0),))


def small_blocks(nx: int = 8, ny: int = 8, nz: int = 2) -> tuple[np.ndarray, np.ndarray]:
    ijk = np.stack(
        np.meshgrid(np.arange(nx), np.arange(ny), np.arange(nz), indexing="ij"), axis=-1
    ).reshape(-1, 3)
    xyz = ijk * np.array([10.0, 10.0, 5.0]) + np.array([5.0, 5.0, 2.5])
    return ijk, xyz


def test_normal_scores_are_standard_and_round_trip() -> None:
    rng = np.random.default_rng(0)
    values = rng.lognormal(0.0, 1.0, 2000)
    y, table = normal_score_transform(values, np.ones(2000), rng, 0.0, values.max() * 1.2)
    assert abs(y.mean()) < 0.01
    assert y.std() == pytest.approx(1.0, abs=0.02)
    np.testing.assert_allclose(back_transform(y, table), values, rtol=1e-10)
    assert np.all(np.diff(table.y) > 0)
    assert table.y[0] == -TAIL_Y
    assert table.z[0] == 0.0
    assert table.z[-1] == pytest.approx(values.max() * 1.2)


def test_normal_scores_break_ties_and_respect_weights() -> None:
    rng = np.random.default_rng(1)
    values = np.r_[np.full(600, 2.5), np.linspace(10, 100, 400)]
    y, _ = normal_score_transform(values, np.ones(1000), rng, 0.0, 120.0)
    assert len(np.unique(y[:600])) == 600  # despiking: los empates no colapsan
    assert y.std() == pytest.approx(1.0, abs=0.02)
    # Un dato con mucho peso ocupa más probabilidad: su normal score se aleja de su rango.
    heavy, _ = normal_score_transform(
        np.array([1.0, 2.0, 3.0]), np.array([1.0, 1.0, 10.0]), rng, 0.0, 4.0
    )
    assert heavy[2] < 1.0
    assert heavy[0] < heavy[1] < heavy[2]


def test_back_transform_tails_are_linear_and_clipped() -> None:
    rng = np.random.default_rng(2)
    values = np.array([1.0, 2.0, 3.0])
    _, table = normal_score_transform(values, np.ones(3), rng, 0.0, 6.0)
    out = back_transform(np.array([-9.0, -TAIL_Y, TAIL_Y, 9.0]), table)
    np.testing.assert_allclose(out, [0.0, 0.0, 6.0, 6.0])


def test_search_template_is_sorted_and_inside_the_ellipsoid() -> None:
    model = VariogramModel(0.0, (Structure(1.0, 30.0, 10.0, 10.0),), 90.0)  # mayor al este
    offsets = search_template(model, (5.0, 5.0, 5.0), np.array([30.0, 10.0, 10.0]), 10_000)
    assert not np.any(np.all(offsets == 0, axis=1))
    assert offsets[:, 0].max() == 6  # 30 m / 5 m al este
    assert np.abs(offsets[:, 1]).max() == 2  # 10 m / 5 m al norte
    local = offsets * 5.0 / np.array([30.0, 10.0, 10.0])
    distance = np.linalg.norm(local, axis=1)
    assert np.all(np.diff(distance) >= -1e-12)
    assert len(search_template(model, (5, 5, 5), np.array([30.0, 10.0, 10.0]), 7)) == 7


def test_node_grid_splits_blocks_into_consecutive_nodes() -> None:
    ijk, xyz = small_blocks(2, 1, 1)
    nodes = node_grid(ijk, xyz, (10.0, 10.0, 5.0), (2, 2, 1))
    assert len(nodes.xyz) == 8
    assert list(nodes.block) == [0, 0, 0, 0, 1, 1, 1, 1]
    np.testing.assert_allclose(nodes.node_size_m, [5.0, 5.0, 5.0])
    np.testing.assert_allclose(nodes.xyz[:4].mean(axis=0), xyz[0])
    assert nodes.grid.shape == (4, 2, 1)
    assert sorted(nodes.grid.ravel()) == list(range(8))


def test_relocate_data_keeps_the_closest_datum_per_node() -> None:
    ijk, xyz = small_blocks(2, 1, 1)
    nodes = node_grid(ijk, xyz, (10.0, 10.0, 5.0), (1, 1, 1))
    data = np.array([[4.0, 5.0, 2.5], [5.5, 5.0, 2.5], [15.0, 5.0, 2.5], [500.0, 0.0, 0.0]])
    known, fixed, used = relocate_data(nodes, data, np.array([1.0, 2.0, 3.0, 9.0]))
    assert used == 2  # el lejano no cae en ningún nodo (la grilla no se armó con los datos)
    np.testing.assert_array_equal(known, [True, True])
    np.testing.assert_allclose(fixed, [2.0, 3.0])  # en el nodo 0 gana el más cercano (0.5 m)
    empty = relocate_data(nodes, np.zeros((0, 3)), np.zeros(0))
    assert empty[2] == 0


def test_data_outside_the_blocks_condition_the_simulation() -> None:
    """Un compósito en una celda de otro dominio (fuera de los bloques) también informa."""
    ijk, xyz = small_blocks(3, 1, 1)
    outside = np.array([[-5.0, 5.0, 2.5], [-5.0, 15.0, 2.5]])  # al oeste, sin bloque
    nodes = node_grid(ijk, xyz, (10.0, 10.0, 5.0), (1, 1, 1), outside)
    assert len(nodes.xyz) == 3 + 2
    assert list(nodes.block) == [0, 1, 2, -1, -1]
    np.testing.assert_allclose(nodes.xyz[:3], xyz)
    np.testing.assert_allclose(nodes.xyz[3:], outside)
    known, fixed, used = relocate_data(nodes, outside, np.array([2.0, 2.0]))
    assert used == 2
    np.testing.assert_array_equal(known, [False, False, False, True, True])
    with_data = simulate(nodes, known, fixed, MODEL, 300, 8, 500, 200.0, rng_of(8))
    assert with_data[:, 0].mean() > 0.8  # el bloque vecino sigue al dato alto
    # El promedio a bloque ignora los nodos que no son de ningún bloque.
    out = block_average(with_data, nodes.block, 3)
    np.testing.assert_allclose(out, with_data[:, :3], rtol=1e-6)


def test_data_inside_the_blocks_add_no_extra_nodes() -> None:
    ijk, xyz = small_blocks(2, 1, 1)
    nodes = node_grid(ijk, xyz, (10.0, 10.0, 5.0), (2, 2, 1), np.array([[3.0, 3.0, 1.0]]))
    assert len(nodes.xyz) == 8
    assert (nodes.block >= 0).all()


def test_simulation_honours_data_and_reproduces_the_standard_normal() -> None:
    ijk, xyz = small_blocks()
    nodes = node_grid(ijk, xyz, (10.0, 10.0, 5.0), (1, 1, 1))
    known = np.zeros(len(xyz), dtype=bool)
    known[[0, 37, 100]] = True
    fixed = np.zeros(len(xyz))
    fixed[[0, 37, 100]] = [1.5, -0.5, 2.0]
    rng = np.random.default_rng(3)
    out = simulate(nodes, known, fixed, MODEL, 40, 12, 2000, 200.0, rng)
    assert out.shape == (40, len(xyz))
    np.testing.assert_allclose(out[:, 0], 1.5, rtol=1e-6)
    np.testing.assert_allclose(out[:, 37], -0.5, rtol=1e-6)
    free = ~known
    assert abs(float(out[:, free].mean())) < 0.25
    assert float(out[:, free].std()) == pytest.approx(1.0, abs=0.2)
    # Cerca de un dato alto, las realizaciones lo siguen en promedio.
    neighbour = int(nodes.grid[0, 1, 0])
    assert out[:, neighbour].mean() > 0.4


def test_unconditional_simulation_and_singular_fallback() -> None:
    ijk, xyz = small_blocks(4, 4, 1)
    nodes = node_grid(ijk, xyz, (10.0, 10.0, 5.0), (1, 1, 1))
    known = np.zeros(len(xyz), dtype=bool)
    out = simulate(nodes, known, np.zeros(len(xyz)), MODEL, 5, 8, 500, 200.0, rng_of(4))
    assert np.isfinite(out).all()
    # Con alcances enormes todas las covarianzas son 1: el sistema es singular y el nodo se
    # simula sin condicionar, con la varianza completa.
    flat = VariogramModel(0.0, (Structure(1.0, 1e30, 1e30, 1e30),))
    out = simulate(nodes, known, np.zeros(len(xyz)), flat, 400, 8, 500, 200.0, rng_of(5))
    assert np.isfinite(out).all()
    assert float(out[:, -1].std()) > 0.5


def test_unit_sill_keeps_proportions_and_ranges() -> None:
    model = VariogramModel(0.2, (Structure(0.6, 30.0, 20.0, 10.0),), 45.0)
    unit = unit_sill(model)
    assert unit.total_sill == pytest.approx(1.0)
    assert unit.nugget == pytest.approx(0.25)
    assert unit.structures[0].range_major_m == 30.0
    assert unit.azimuth_deg == 45.0
    with pytest.raises(ValueError, match="meseta"):
        unit_sill(VariogramModel(0.0))


@pytest.mark.parametrize("sill", [0.8, 1.2])
def test_simulated_scores_have_unit_variance_whatever_the_fitted_sill(sill: float) -> None:
    """La transformación inversa supone N(0, 1); el ajuste de la 4.1 deja la meseta en 0.8–1.2."""
    ijk, xyz = small_blocks(12, 12, 1)
    nodes = node_grid(ijk, xyz, (10.0, 10.0, 5.0), (1, 1, 1))
    model = VariogramModel(0.3 * sill, (Structure(0.7 * sill, 15.0, 15.0, 15.0),))
    known = np.zeros(len(xyz), dtype=bool)
    out = simulate(nodes, known, np.zeros(len(xyz)), model, 200, 8, 500, 200.0, rng_of(9))
    assert float(out.var()) == pytest.approx(1.0, abs=0.04)


def rng_of(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)


def test_block_average_per_realization() -> None:
    values = np.array([[1, 3, 5, 7], [0, 0, 2, 2]], dtype=np.float32)
    out = block_average(values, np.array([0, 0, 1, 1]), 2)
    np.testing.assert_allclose(out, [[2.0, 6.0], [0.0, 2.0]])


@pytest.mark.slow
def test_compiled_kernel_matches_the_python_kernel() -> None:
    """Compila el núcleo SGS en un subproceso y compara con la versión sin compilar."""
    ijk, xyz = small_blocks(5, 5, 2)
    nodes = node_grid(ijk, xyz, (10.0, 10.0, 5.0), (2, 2, 1))
    known, fixed, _ = relocate_data(
        nodes, np.array([[12.0, 13.0, 2.5], [33.0, 41.0, 7.5]]), np.array([1.0, -1.0])
    )
    expected = simulate(nodes, known, fixed, MODEL, 3, 10, 800, 200.0, rng_of(6))
    script = (
        "import json, sys, numpy as np\n"
        "from minetwin.geostats.sgs import node_grid, relocate_data, simulate\n"
        "from minetwin.geostats.variography import VariogramModel\n"
        "a = json.loads(sys.stdin.read())\n"
        "nodes = node_grid(np.array(a['ijk']), np.array(a['xyz']), (10.0, 10.0, 5.0), (2, 2, 1))\n"
        "known, fixed, _ = relocate_data(nodes, np.array(a['d']), np.array([1.0, -1.0]))\n"
        "out = simulate(nodes, known, fixed, VariogramModel.from_dict(a['m']), 3, 10, 800, 200.0,\n"
        "    np.random.default_rng(6))\n"
        "print(json.dumps(out.astype(float).tolist()))\n"
    )
    payload = json.dumps(
        {
            "ijk": ijk.tolist(),
            "xyz": xyz.tolist(),
            "d": [[12.0, 13.0, 2.5], [33.0, 41.0, 7.5]],
            "m": MODEL.to_dict(),
        }
    )
    env = {k: v for k, v in os.environ.items() if k != "NUMBA_DISABLE_JIT"}
    done = subprocess.run(
        [sys.executable, "-c", script],
        input=payload,
        capture_output=True,
        text=True,
        env=env,
        check=True,
        timeout=600,
    )
    compiled = np.array(json.loads(done.stdout))
    np.testing.assert_allclose(compiled, expected, rtol=1e-5, atol=1e-6)
