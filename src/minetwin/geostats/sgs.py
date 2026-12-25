"""Simulación gaussiana secuencial (SGS) por dominio, con núcleo numba (tarea 5.1).

PLAN §6 M5 y ADR-011. Diseño en `docs/superpowers/specs/2026-12-21-sgs-design.md`.

Esquema (como `sgsim` de GSLIB, con reubicación de datos en nodos):

1. Normal scores desagrupados de las leyes del dominio y tabla de transformación inversa.
2. Nodos de simulación en una grilla regular (los bloques del modelo, subdivididos); cada dato
   se reubica en el nodo que lo contiene, que queda fijo con su valor. Los datos del dominio que
   caen fuera de sus bloques agregan un nodo propio: condicionan, pero no se promedian.
3. Por realización, un camino aleatorio por los nodos sin dato. En cada nodo se buscan los
   nodos ya conocidos (datos o simulados) recorriendo una plantilla de desplazamientos ordenada
   por distancia anisótropa, hasta `max_neighbors`; kriging simple con media 0 y el variograma de
   normal scores; el valor simulado es media + σ_SK · N(0, 1).
4. Transformación inversa a la ley y promedio de los nodos de cada bloque (cambio de soporte).

Las realizaciones son independientes: corren en paralelo (una por hilo).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Final, cast

import numba
import numpy as np
from numpy.typing import NDArray

from minetwin.geostats.kriging import _covariance, _solve, search_radii
from minetwin.geostats.variography import VariogramModel, rotation_axes

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]

TAIL_Y: Final = 5.0
"""Normal score de los extremos de la tabla de transformación inversa (colas lineales)."""


def _jit_parallel[F: Callable[..., object]](fn: F) -> F:
    """`numba.njit(parallel=True)` sin caché, que conserva la firma para mypy.

    El núcleo llama a funciones de `kriging.py`, y numba solo rehace la caché si cambia el archivo
    propio: con caché seguiría usando las versiones viejas.
    """
    return cast(F, numba.njit(parallel=True)(fn))


def unit_sill(model: VariogramModel) -> VariogramModel:
    """Modelo reescalado a meseta total 1, con las mismas proporciones y alcances.

    La SGS supone que los normal scores tienen varianza 1: la transformación inversa parte de
    N(0, 1). El ajuste de la 4.1 deja la meseta entre 0.8 y 1.2 veces la varianza; usarla tal cual
    comprime (o infla) la distribución simulada lejos de los datos.

    Args:
        model: variograma de normal scores.

    Returns:
        El modelo con pepita y mesetas divididas por la meseta total.

    Raises:
        ValueError: si la meseta total no es positiva.
    """
    total = model.total_sill
    if total <= 0:
        raise ValueError("el variograma de normal scores no tiene meseta")
    return replace(
        model,
        nugget=model.nugget / total,
        structures=tuple(replace(s, sill=s.sill / total) for s in model.structures),
    )


@dataclass(frozen=True)
class NormalScoreTable:
    """Tabla de la transformación normal y su inversa.

    Attributes:
        z: leyes ordenadas, con los extremos de las colas (unidad de la ley).
        y: normal scores correspondientes (crecientes; −`TAIL_Y` y `TAIL_Y` en las colas).
    """

    z: FloatArray
    y: FloatArray


def normal_score_transform(
    values: FloatArray,
    weights: FloatArray,
    rng: np.random.Generator,
    z_lower: float,
    z_upper: float,
) -> tuple[FloatArray, NormalScoreTable]:
    """Normal scores desagrupados de los datos y tabla para la transformación inversa.

    Los empates se ordenan al azar (despiking) y cada dato toma el cuantil normal del punto medio
    de su peso en la distribución acumulada ponderada.

    Args:
        values: leyes `(n,)`.
        weights: pesos de desagrupamiento `(n,)`, positivos.
        rng: generador (desempate).
        z_lower: ley de la cola inferior (normal score −`TAIL_Y`), ≤ mínimo de los datos.
        z_upper: ley de la cola superior (normal score `TAIL_Y`), ≥ máximo de los datos.

    Returns:
        `(y, tabla)`: normal scores de los datos en su orden y la tabla de la inversa.
    """
    from scipy.stats import norm

    order = np.lexsort((rng.random(len(values)), values))
    w = weights[order]
    cum = (np.cumsum(w) - w / 2) / w.sum()
    y_sorted = norm.ppf(cum)
    y = np.empty(len(values))
    y[order] = y_sorted
    table = NormalScoreTable(
        z=np.r_[min(z_lower, values.min()), values[order], max(z_upper, values.max())],
        y=np.r_[-TAIL_Y, y_sorted, TAIL_Y],
    )
    return y, table


def back_transform(y: FloatArray, table: NormalScoreTable) -> FloatArray:
    """Normal scores → leyes, interpolando linealmente la tabla (colas lineales a los extremos).

    Args:
        y: normal scores.
        table: tabla de `normal_score_transform`.

    Returns:
        Leyes (unidad de los datos); fuera de ±`TAIL_Y` se recorta a los extremos.
    """
    return np.asarray(np.interp(y, table.y, table.z), dtype=np.float64)


def search_template(
    model: VariogramModel,
    node_size_m: Sequence[float] | FloatArray,
    radii_m: FloatArray,
    max_offsets: int,
) -> IntArray:
    """Desplazamientos de la grilla de nodos dentro del elipsoide, del más cercano al más lejano.

    Args:
        model: modelo de variograma (orientación del elipsoide).
        node_size_m: tamaño del nodo en x, y, z (m).
        radii_m: radios mayor, menor y vertical (m).
        max_offsets: desplazamientos máximos (los más cercanos en distancia anisótropa).

    Returns:
        Desplazamientos enteros `(m, 3)` sin el `(0, 0, 0)`, ordenados por distancia anisótropa.
    """
    size = np.asarray(node_size_m, dtype=np.float64)
    reach = np.ceil(radii_m.max() / size).astype(np.int64)
    axes = [np.arange(-r, r + 1) for r in reach]
    offsets = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1).reshape(-1, 3)
    rotation = rotation_axes(model.azimuth_deg, model.dip_deg, model.rake_deg)
    local = (offsets * size) @ rotation.T / radii_m
    distance = np.linalg.norm(local, axis=1)
    keep = (distance <= 1.0) & np.any(offsets != 0, axis=1)
    offsets, distance = offsets[keep], distance[keep]
    order = np.lexsort((offsets[:, 2], offsets[:, 1], offsets[:, 0], distance))
    return np.ascontiguousarray(offsets[order][:max_offsets], dtype=np.int64)


@_jit_parallel
def _sgs_kernel(
    grid: NDArray[np.int32],
    node_ijk: IntArray,
    known_init: NDArray[np.bool_],
    values_init: FloatArray,
    paths: IntArray,
    normals: FloatArray,
    offsets: IntArray,
    node_size: FloatArray,
    rotation: FloatArray,
    nugget: float,
    sills: FloatArray,
    ranges: FloatArray,
    total: float,
    max_neighbors: int,
    out: NDArray[np.float32],
) -> None:
    """Una realización por fila de `paths`; escribe los normal scores de todos los nodos."""
    n_real = paths.shape[0]
    n_path = paths.shape[1]
    nx, ny, nz = grid.shape[0], grid.shape[1], grid.shape[2]
    for r in numba.prange(n_real):
        values = values_init.copy()
        known = known_init.copy()
        neighbors = np.empty(max_neighbors, dtype=np.int64)
        for p in range(n_path):
            node = paths[r, p]
            ci, cj, ck = node_ijk[node, 0], node_ijk[node, 1], node_ijk[node, 2]
            n = 0
            for o in range(offsets.shape[0]):
                ii, jj, kk = ci + offsets[o, 0], cj + offsets[o, 1], ck + offsets[o, 2]
                if ii < 0 or jj < 0 or kk < 0 or ii >= nx or jj >= ny or kk >= nz:
                    continue
                other = grid[ii, jj, kk]
                if other >= 0 and known[other]:
                    neighbors[n] = other
                    n += 1
                    if n == max_neighbors:
                        break
            mean = 0.0
            variance = total
            if n > 0:
                a = np.empty((n, n))
                b = np.empty(n)
                for j in range(n):
                    nj = neighbors[j]
                    for q in range(j, n):
                        nq = neighbors[q]
                        cov = _covariance(
                            (node_ijk[nj, 0] - node_ijk[nq, 0]) * node_size[0],
                            (node_ijk[nj, 1] - node_ijk[nq, 1]) * node_size[1],
                            (node_ijk[nj, 2] - node_ijk[nq, 2]) * node_size[2],
                            rotation,
                            nugget,
                            sills,
                            ranges,
                            total,
                        )
                        a[j, q] = cov
                        a[q, j] = cov
                    b[j] = _covariance(
                        (node_ijk[nj, 0] - ci) * node_size[0],
                        (node_ijk[nj, 1] - cj) * node_size[1],
                        (node_ijk[nj, 2] - ck) * node_size[2],
                        rotation,
                        nugget,
                        sills,
                        ranges,
                        total,
                    )
                w = np.empty(n)
                if _solve(a, b, w):  # si es singular, se simula sin condicionar
                    reduction = 0.0
                    for j in range(n):
                        mean += w[j] * values[neighbors[j]]
                        reduction += w[j] * b[j]
                    variance = total - reduction
            values[node] = mean + np.sqrt(max(variance, 0.0)) * normals[r, p]
            known[node] = True
        for i in range(values.shape[0]):
            out[r, i] = values[i]


@dataclass(frozen=True)
class NodeGrid:
    """Nodos de simulación de un dominio en una grilla regular.

    Attributes:
        ijk: índices enteros de cada nodo `(n, 3)` (desde 0 en la caja del dominio).
        xyz: centro de cada nodo `(n, 3)` (m, m, msnm).
        block: bloque (fila del modelo) al que pertenece cada nodo `(n,)`; −1 en los nodos que
            solo llevan un dato fuera de los bloques (condicionan, no se simulan ni promedian).
        grid: índice de nodo por celda de la caja, −1 sin nodo.
        node_size_m: tamaño del nodo (m).
        corner: esquina mínima de la celda `(0, 0, 0)` de la caja (m, m, msnm).
    """

    ijk: IntArray
    xyz: FloatArray
    block: IntArray
    grid: NDArray[np.int32]
    node_size_m: FloatArray
    corner: FloatArray


def node_grid(
    block_ijk: IntArray,
    block_xyz: FloatArray,
    block_size_m: Sequence[float],
    nodes_per_block: Sequence[int],
    data_xyz: FloatArray | None = None,
) -> NodeGrid:
    """Subdivide los bloques de un dominio en nodos de simulación.

    Los sólidos no respetan todas las muestras: parte de los compósitos de un dominio cae en
    celdas asignadas a otro. El kriging los usa igual; con `data_xyz` la SGS también, porque cada
    uno agrega un nodo propio fuera de los bloques.

    Args:
        block_ijk: índices `(i, j, k)` de los bloques `(b, 3)`.
        block_xyz: centros de los bloques `(b, 3)` (m, m, msnm).
        block_size_m: tamaño del bloque (m).
        nodes_per_block: nodos por bloque en x, y, z.
        data_xyz: coordenadas de los datos `(n, 3)` (m); `None` = solo los nodos de los bloques.

    Returns:
        La grilla de nodos: primero los de los bloques (los de un bloque son consecutivos) y
        después los de los datos que caen fuera (`block` = −1).
    """
    size = np.asarray(block_size_m, dtype=np.float64)
    split = np.asarray(nodes_per_block, dtype=np.int64)
    node_size = size / split
    sub = np.stack(np.meshgrid(*(np.arange(s) for s in split), indexing="ij"), axis=-1)
    sub = sub.reshape(-1, 3)
    ijk = (block_ijk[:, None, :] * split + sub[None, :, :]).reshape(-1, 3)
    offset = (sub + 0.5) * node_size - size / 2
    xyz = (block_xyz[:, None, :] + offset[None, :, :]).reshape(-1, 3)
    block = np.repeat(np.arange(len(block_ijk), dtype=np.int64), len(sub))
    first = block_xyz[0] - size / 2 - block_ijk[0] * size  # esquina del nodo (0, 0, 0) global
    low, high = ijk.min(axis=0), ijk.max(axis=0)
    extra = np.zeros((0, 3), dtype=np.int64)
    if data_xyz is not None and len(data_xyz):
        extra = np.unique(np.floor((data_xyz - first) / node_size).astype(np.int64), axis=0)
        low = np.minimum(low, extra.min(axis=0))
        high = np.maximum(high, extra.max(axis=0))
    grid = np.full(tuple(int(v) for v in high - low + 1), -1, dtype=np.int32)
    ijk = ijk - low
    grid[ijk[:, 0], ijk[:, 1], ijk[:, 2]] = np.arange(len(ijk), dtype=np.int32)
    extra = extra - low
    extra = extra[grid[extra[:, 0], extra[:, 1], extra[:, 2]] < 0]  # los que no tienen bloque
    grid[extra[:, 0], extra[:, 1], extra[:, 2]] = len(ijk) + np.arange(len(extra), dtype=np.int32)
    corner = first + low * node_size
    return NodeGrid(
        np.vstack([ijk, extra]).astype(np.int64),
        np.vstack([xyz, corner + (extra + 0.5) * node_size]),
        np.r_[block, np.full(len(extra), -1, dtype=np.int64)],
        grid,
        node_size,
        corner,
    )


def relocate_data(
    nodes: NodeGrid, data_xyz: FloatArray, values: FloatArray
) -> tuple[NDArray[np.bool_], FloatArray, int]:
    """Reubica cada dato en el nodo que lo contiene; si dos caen en el mismo, gana el más cercano.

    Args:
        nodes: grilla de nodos.
        data_xyz: coordenadas de los datos `(n, 3)` (m).
        values: valores de los datos (normal scores).

    Returns:
        `(conocido, valor, datos usados)` por nodo: si el nodo tiene dato, su valor (0 si no) y
        cuántos datos quedaron fijados.
    """
    known = np.zeros(len(nodes.xyz), dtype=bool)
    fixed = np.zeros(len(nodes.xyz))
    cell = np.floor((data_xyz - nodes.corner) / nodes.node_size_m).astype(np.int64)
    inside = np.all((cell >= 0) & (cell < np.array(nodes.grid.shape)), axis=1)
    idx = np.full(len(data_xyz), -1, dtype=np.int64)
    idx[inside] = nodes.grid[cell[inside, 0], cell[inside, 1], cell[inside, 2]]
    rows = np.flatnonzero(idx >= 0)
    distance = np.linalg.norm(data_xyz[rows] - nodes.xyz[idx[rows]], axis=1)
    rows = rows[np.argsort(-distance, kind="stable")]  # el más cercano escribe al final y gana
    fixed[idx[rows]] = values[rows]
    known[idx[rows]] = True
    return known, fixed, int(known.sum())


def simulate(
    nodes: NodeGrid,
    known: NDArray[np.bool_],
    fixed: FloatArray,
    model: VariogramModel,
    realizations: int,
    max_neighbors: int,
    max_offsets: int,
    max_radius_m: float,
    rng: np.random.Generator,
) -> NDArray[np.float32]:
    """Realizaciones SGS (normal scores) en los nodos de un dominio.

    Args:
        nodes: grilla de nodos.
        known: nodos con dato.
        fixed: normal score del dato en cada nodo con dato.
        model: variograma de normal scores; se usa reescalado a meseta 1 (`unit_sill`).
        realizations: cantidad de realizaciones.
        max_neighbors: nodos conocidos máximos por kriging.
        max_offsets: tamaño máximo de la plantilla de búsqueda.
        max_radius_m: radio máximo de búsqueda (m).
        rng: generador (caminos y desvíos normales).

    Returns:
        Normal scores `(realizaciones, nodos)`; los nodos con dato conservan su valor.
    """
    model = unit_sill(model)
    free = np.flatnonzero(~known)
    paths = np.stack([rng.permutation(free) for _ in range(realizations)]).astype(np.int64)
    normals = rng.standard_normal(paths.shape)
    offsets = search_template(
        model, nodes.node_size_m, search_radii(model, max_radius_m), max_offsets
    )
    sills = np.array([s.sill for s in model.structures], dtype=np.float64)
    ranges = np.array(
        [[s.range_major_m, s.range_minor_m, s.range_vertical_m] for s in model.structures],
        dtype=np.float64,
    ).reshape(-1, 3)
    rotation = np.ascontiguousarray(rotation_axes(model.azimuth_deg, model.dip_deg, model.rake_deg))
    out = np.empty((realizations, len(nodes.xyz)), dtype=np.float32)
    _sgs_kernel(
        nodes.grid,
        np.ascontiguousarray(nodes.ijk),
        np.ascontiguousarray(known),
        np.ascontiguousarray(fixed, dtype=np.float64),
        np.ascontiguousarray(paths),
        np.ascontiguousarray(normals),
        offsets,
        np.ascontiguousarray(nodes.node_size_m),
        rotation,
        float(model.nugget),
        sills,
        ranges,
        float(model.total_sill),
        max_neighbors,
        out,
    )
    return out


def block_average(node_values: NDArray[np.float32], block: IntArray, n_blocks: int) -> FloatArray:
    """Promedio de los nodos de cada bloque (cambio de soporte), por realización.

    Args:
        node_values: valores `(realizaciones, nodos)` (unidad de la ley).
        block: bloque de cada nodo (−1 = de ninguno; no se promedia).
        n_blocks: cantidad de bloques.

    Returns:
        Valores de bloque `(realizaciones, bloques)`.
    """
    mine = block >= 0
    owner = block[mine]
    counts = np.bincount(owner, minlength=n_blocks).astype(np.float64)
    out = np.empty((node_values.shape[0], n_blocks))
    for r in range(node_values.shape[0]):
        out[r] = np.bincount(owner, weights=node_values[r][mine], minlength=n_blocks) / counts
    return out
