"""Límite óptimo del rajo por pseudoflow (tarea 6.2, PLAN §6 M8, ADR-013 y ADR-029).

Sacar un bloque obliga a sacar antes los que tiene encima dentro del cono del talud. El rajo óptimo
es el **cierre de peso máximo** de ese grafo (Lerchs y Grossmann, 1965): el conjunto de bloques de
mayor valor total que respeta todas las precedencias.

Se resuelve con el pseudoflow de etiqueta más alta de Hochbaum (2008, *Operations Research* 56(4)),
especializado a este problema: los arcos de precedencia no tienen capacidad máxima, así que solo
los del árbol llevan flujo y basta guardar un flujo por bloque.

- Cada árbol tiene una raíz con el saldo de valor del grupo. Si es positivo, el grupo es *fuerte*:
  paga su propio desmonte.
- Un grupo fuerte que necesita un bloque de otro grupo se une a él y le traspasa su saldo.
- Al terminar, los grupos fuertes que no necesitan nada de los demás son el rajo.
"""

from collections.abc import Sequence
from typing import Final

import numpy as np
from numba import njit
from numpy.typing import NDArray

BoolArray = NDArray[np.bool_]
IntArray = NDArray[np.int64]

_NONE: Final = -1


def precedence_offsets(block_size_m: Sequence[float], slope_deg: float, benches: int) -> IntArray:
    """Precedencias de un bloque para un talud, sin las que ya implican otras.

    Un bloque a `n` bancos de altura es precedente si su centro cae dentro del cono de radio
    `n · alto / tan(talud)`. Se omite el que se alcanza encadenando precedencias más cortas.

    Encadenar precedencias reproduce el cono exacto solo hasta `benches`: más arriba sale un
    polígono inscrito en el círculo, es decir, un talud más parado que el pedido. Por eso `benches`
    debe cubrir la altura del modelo.

    Args:
        block_size_m: tamaño del bloque en x, y, z (m).
        slope_deg: talud global (grados desde la horizontal, entre 0 y 90 sin incluirlos).
        benches: bancos hacia arriba en que el cono es exacto.

    Returns:
        Desplazamientos `(di, dj, dk)`, con `dk ≥ 1` hacia arriba.

    Raises:
        ValueError: si el talud está fuera de rango.
    """
    if not 0 < slope_deg < 90:
        raise ValueError(f"el talud debe estar entre 0 y 90 grados: {slope_deg:g}")
    dx, dy, dz = block_size_m
    run = dz / float(np.tan(np.radians(slope_deg)))
    ni, nj = int((benches * run + 1e-6) // dx), int((benches * run + 1e-6) // dy)
    distance = np.hypot(np.arange(-ni, ni + 1)[:, None] * dx, np.arange(-nj, nj + 1)[None, :] * dy)
    cones = [distance <= bench * run + 1e-6 for bench in range(benches + 1)]
    offsets: list[tuple[int, int, int]] = []
    for bench in range(1, benches + 1):
        implied = np.zeros_like(cones[0])
        for di, dj, dk in offsets:
            implied |= _shifted(cones[bench - dk], di, dj)
        offsets += [
            (int(i) - ni, int(j) - nj, bench) for i, j in np.argwhere(cones[bench] & ~implied)
        ]
    return np.array(offsets, dtype=np.int64)


def _shifted(mask: BoolArray, di: int, dj: int) -> BoolArray:
    """`mask` desplazada `(di, dj)`; lo que sale se pierde y lo que entra es falso."""
    ni, nj = mask.shape
    out = np.zeros_like(mask)
    out[max(di, 0) : ni + min(di, 0), max(dj, 0) : nj + min(dj, 0)] = mask[
        max(-di, 0) : ni + min(-di, 0), max(-dj, 0) : nj + min(-dj, 0)
    ]
    return out


@njit(cache=True)
def _solve(values: IntArray, indptr: IntArray, indices: NDArray[np.int32]) -> BoolArray:
    """Pseudoflow de etiqueta más alta; `True` en los bloques del cierre óptimo mínimo."""
    n = len(values)
    excess = values.copy()
    label = np.zeros(n, np.int32)
    count = np.zeros(n + 2, np.int64)
    parent = np.full(n, _NONE, np.int32)
    flow = np.zeros(n, np.int64)  # flujo del arco entre el bloque y su padre
    upward = np.zeros(n, np.bool_)  # el arco va del bloque al padre: capacidad ilimitada
    child = np.full(n, _NONE, np.int32)  # primer hijo
    after = np.full(n, _NONE, np.int32)  # hermano siguiente
    before = np.full(n, _NONE, np.int32)  # hermano anterior
    scan = np.full(n, _NONE, np.int32)  # próximo hijo por visitar
    arc = indptr[:-1].copy()  # próximo arco por examinar
    bucket = np.full(n + 2, _NONE, np.int32)  # raíces fuertes por etiqueta
    link = np.full(n, _NONE, np.int32)

    def_top = 0
    for u in range(n):
        if values[u] > 0:
            label[u] = 1
            link[u], bucket[1] = bucket[1], u
            def_top = 1
        count[label[u]] += 1
    top = def_top

    while True:
        # Raíz fuerte de mayor etiqueta. Las de etiqueta 0 (recién separadas) suben a 1.
        while top > 0 and bucket[top] == _NONE:
            top -= 1
        if top == 0:
            if bucket[0] == _NONE:
                break
            while bucket[0] != _NONE:
                u = bucket[0]
                bucket[0] = link[u]
                label[u] = 1
                arc[u] = indptr[u]
                count[0] -= 1
                count[1] += 1
                link[u], bucket[1] = bucket[1], u
            top = 1
        root = bucket[top]
        bucket[top] = link[root]
        if count[top - 1] == 0:
            # Nadie queda en la etiqueta anterior: el grupo no puede necesitar más. Es rajo.
            u = root
            scan[u] = child[u]
            while u != _NONE:
                if scan[u] != _NONE:
                    v = scan[u]
                    scan[u] = after[v]
                    u = v
                    scan[u] = child[u]
                else:
                    count[label[u]] -= 1
                    label[u] = n + 1
                    count[n + 1] += 1
                    u = _NONE if u == root else parent[u]
            continue

        # Recorre los bloques del grupo con la etiqueta de la raíz y busca un precedente un nivel
        # más abajo; los que no tienen suben de etiqueta.
        strong, weak = root, _NONE
        scan[strong] = child[strong]
        while True:
            for a in range(arc[strong], indptr[strong + 1]):
                if label[indices[a]] == top - 1:
                    weak = indices[a]
                    arc[strong] = a
                    break
            if weak != _NONE:
                break
            arc[strong] = indptr[strong + 1]
            while True:
                while scan[strong] != _NONE and label[scan[strong]] != label[strong]:
                    scan[strong] = after[scan[strong]]
                if scan[strong] != _NONE:
                    v = scan[strong]
                    scan[strong] = after[v]
                    strong = v
                    scan[strong] = child[strong]
                    break
                count[label[strong]] -= 1
                label[strong] += 1
                count[label[strong]] += 1
                arc[strong] = indptr[strong]
                if strong == root:
                    strong = _NONE
                    break
                strong = parent[strong]
            if strong == _NONE:
                break
        if weak == _NONE:
            link[root], bucket[label[root]] = bucket[label[root]], root
            top = label[root]
            continue

        # Une el grupo: `strong` pasa a ser su raíz y cuelga de `weak`.
        node, new_parent, new_flow, new_up = strong, weak, np.int64(0), True
        while node != _NONE:
            old_parent, old_flow, old_up = parent[node], flow[node], upward[node]
            if old_parent != _NONE:
                if before[node] == _NONE:
                    child[old_parent] = after[node]
                else:
                    after[before[node]] = after[node]
                if after[node] != _NONE:
                    before[after[node]] = before[node]
            parent[node], flow[node], upward[node] = new_parent, new_flow, new_up
            before[node], after[node] = _NONE, child[new_parent]
            if child[new_parent] != _NONE:
                before[child[new_parent]] = node
            child[new_parent] = node
            new_parent, new_flow, new_up = node, old_flow, not old_up
            node = old_parent

        # Empuja el saldo hacia la raíz débil. Un arco en contra solo devuelve el flujo que lleva:
        # si no alcanza, el grupo se separa ahí y queda como raíz fuerte.
        node, previous = root, np.int64(1)
        while excess[node] != 0 and parent[node] != _NONE:
            up = parent[node]
            previous = excess[up]
            if upward[node]:
                flow[node] += excess[node]
                excess[up] += excess[node]
                excess[node] = 0
            elif flow[node] >= excess[node]:
                flow[node] -= excess[node]
                excess[up] += excess[node]
                excess[node] = 0
            else:
                excess[up] += flow[node]
                excess[node] -= flow[node]
                flow[node] = 0
                if before[node] == _NONE:
                    child[up] = after[node]
                else:
                    after[before[node]] = after[node]
                if after[node] != _NONE:
                    before[after[node]] = before[node]
                parent[node] = _NONE
                before[node] = after[node] = _NONE
                link[node], bucket[label[node]] = bucket[label[node]], node
                top = max(top, label[node])
            node = up
        if excess[node] > 0 and previous <= 0:
            link[node], bucket[label[node]] = bucket[label[node]], node
            top = max(top, label[node])
    mined: BoolArray = label == n + 1
    return mined


def max_closure(values: IntArray, indptr: IntArray, indices: NDArray[np.int32]) -> BoolArray:
    """Cierre de peso máximo de un grafo de precedencias.

    Args:
        values: valor de cada nodo, entero (p. ej. USD): el resultado es exacto.
        indptr: inicio de los arcos de cada nodo en `indices` (CSR, largo `n + 1`).
        indices: nodos que hay que sacar antes que cada nodo.

    Returns:
        `True` en los nodos del cierre. Entre cierres de igual valor, el más chico: un grupo que
        solo empata no se saca.
    """
    result: BoolArray = _solve(
        np.asarray(values, dtype=np.int64),
        np.asarray(indptr, dtype=np.int64),
        np.asarray(indices, dtype=np.int32),
    )
    return result


@njit(cache=True)
def _reach(positive: BoolArray, rock: BoolArray, offsets: IntArray) -> tuple[BoolArray, bool]:
    """Bloques en los conos de los de valor positivo que son o tienen roca encima.

    El segundo valor indica si algún cono se sale por los lados.
    """
    nx, ny, nz = positive.shape
    keep = positive.copy()
    outside = False
    for k in range(nz):
        for i in range(nx):
            for j in range(ny):
                if keep[i, j, k]:
                    for di, dj, dk in offsets:
                        a, b, c = i + di, j + dj, k + dk
                        if c >= nz:
                            continue
                        if a < 0 or b < 0 or a >= nx or b >= ny:
                            outside = True
                            continue
                        keep[a, b, c] = True
    for k in range(nz - 1, -1, -1):
        for i in range(nx):
            for j in range(ny):
                if keep[i, j, k] and not rock[i, j, k]:
                    useful = False
                    for di, dj, dk in offsets:
                        a, b, c = i + di, j + dj, k + dk
                        if c < nz and 0 <= a < nx and 0 <= b < ny and keep[a, b, c]:
                            useful = True
                            break
                    keep[i, j, k] = useful
    return keep, outside


@njit(cache=True)
def _arcs(
    node: NDArray[np.int32], cells: IntArray, offsets: IntArray
) -> tuple[IntArray, NDArray[np.int32]]:
    """Grafo CSR de los bloques numerados en `node` (−1 = fuera)."""
    nx, ny, nz = node.shape
    indptr = np.zeros(len(cells) + 1, np.int64)
    for fill in (False, True):
        if fill:
            indices = np.empty(indptr[-1], np.int32)
        total = 0
        for u in range(len(cells)):
            i, j, k = cells[u]
            for di, dj, dk in offsets:
                a, b, c = i + di, j + dj, k + dk
                if c < nz and 0 <= a < nx and 0 <= b < ny and node[a, b, c] >= 0:
                    if fill:
                        indices[total] = node[a, b, c]
                    total += 1
            indptr[u + 1] = total
    return indptr, indices


def optimal_pit(
    values: IntArray, rock: BoolArray, offsets: IntArray, margin: bool = False
) -> BoolArray:
    """Rajo de mayor valor sobre una grilla regular.

    Solo entran al grafo los bloques dentro del cono de algún bloque de valor positivo. El aire
    participa sin valor, para que el talud se propague a través de él en una ladera.

    Args:
        values: valor de cada bloque `(x, y, z)`, con z hacia arriba (entero, p. ej. USD; 0 en el
            aire).
        rock: bloques con roca; el resto es aire.
        offsets: precedencias de `precedence_offsets`.
        margin: exige que ningún cono se salga por los lados de la grilla (el talud quedaría sin
            representar en el borde).

    Returns:
        `True` en los bloques con roca del rajo.

    Raises:
        ValueError: con `margin`, si un cono se sale de la grilla.
    """
    keep, outside = _reach(values > 0, rock, offsets)
    if margin and outside:
        raise ValueError("el cono de un bloque con valor se sale del modelo: agranda el margen")
    cells = np.argwhere(keep)
    node = np.full(values.shape, _NONE, dtype=np.int32)
    node[keep] = np.arange(len(cells), dtype=np.int32)
    indptr, indices = _arcs(node, cells, offsets)
    pit = np.zeros(values.shape, dtype=np.bool_)
    pit[keep] = max_closure(values[keep], indptr, indices)
    return pit & rock
