"""Kriging ordinario (OK) y simple (SK) de bloques con núcleo numba (tarea 4.2).

PLAN §6 M5 y ADR-011. Diseño en `docs/superpowers/specs/2026-12-21-kriging-design.md`.

Covarianza `C(h) = meseta − γ(h)` del modelo de la 4.1 (`variogram_value`, misma rotación GSLIB).
Para cada bloque:

1. candidatos: los `candidates` compósitos más cercanos en el espacio del elipsoide de búsqueda
   (rotado como el variograma y escalado por sus radios; dentro si la distancia es ≤ 1);
2. selección en orden de distancia: a lo sumo `max_per_octant` por octante del elipsoide,
   `max_per_hole` por sondaje y `max_samples` en total; con menos de `min_samples` no se estima;
3. sistemas de kriging de bloque: la covarianza dato-bloque es el promedio sobre los puntos de
   discretización y `C̄(V,V)` el promedio sobre sus pares (como `kt3d` de GSLIB).

OK: `[C 1; 1ᵀ 0] [λ; μ] = [c̄; 1]`, `σ²_OK = C̄(V,V) − λᵀc̄ − μ`.
SK: `C λ = c̄`, `z* = m + λᵀ(z − m)`, `σ²_SK = C̄(V,V) − λᵀc̄`.
Eficiencia de kriging `(C̄(V,V) − σ²_OK) / C̄(V,V)` y pendiente de regresión
`λᵀc̄ / (λᵀc̄ − μ)` = `(C̄(V,V) − σ²_OK + |μ|) / (C̄(V,V) − σ²_OK + 2|μ|)` con μ ≤ 0
(insumos del QKNA, 4.3).
"""

from collections.abc import Callable, Sequence
from typing import Final, cast

import numba
import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import SearchConfig
from minetwin.geostats.variography import VariogramModel, rotation_axes, variogram_value

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]

KRIGING_COLUMNS: Final = (
    "ok",
    "ok_var",
    "sk",
    "sk_var",
    "n_samples",
    "n_octants",
    "n_holes",
    "mean_distance_m",
    "lagrange",
    "efficiency",
    "slope",
)
"""Columnas de `krige`: estimaciones y varianzas (unidad de los datos y su cuadrado), muestras,
octantes y sondajes usados, distancia media al centro (m), multiplicador de Lagrange del OK,
eficiencia de kriging y pendiente de regresión (adimensionales)."""

_N_OUT: Final = len(KRIGING_COLUMNS)
_ZERO: Final = 1e-12


def _jit[F: Callable[..., object]](fn: F) -> F:
    """`numba.njit` con caché que conserva la firma para mypy."""
    return cast(F, numba.njit(cache=True)(fn))


def _jit_parallel[F: Callable[..., object]](fn: F) -> F:
    """`numba.njit(parallel=True)` con caché que conserva la firma para mypy."""
    return cast(F, numba.njit(cache=True, parallel=True)(fn))


def discretization_offsets(
    block_size_m: Sequence[float], discretization: Sequence[int]
) -> FloatArray:
    """Puntos de discretización de un bloque, relativos a su centro.

    Args:
        block_size_m: tamaño del bloque en x, y, z (m).
        discretization: puntos por eje.

    Returns:
        Desplazamientos `(nx·ny·nz, 3)` (m), centrados en las subceldas regulares del bloque.
    """
    axes = [
        size * ((np.arange(n) + 0.5) / n - 0.5)
        for size, n in zip(block_size_m, discretization, strict=True)
    ]
    mesh = np.meshgrid(*axes, indexing="ij")
    return np.stack(mesh, axis=-1).reshape(-1, 3).astype(np.float64)


def search_radii(model: VariogramModel, max_radius_m: float) -> FloatArray:
    """Radios del elipsoide de búsqueda: alcances de la estructura más larga, con un tope.

    Args:
        model: modelo de variograma (la búsqueda toma su orientación).
        max_radius_m: radio máximo en cualquier eje (m).

    Returns:
        Radios mayor, menor y vertical (m); el máximo de cada eje entre las estructuras.
    """
    ranges = np.array(
        [[s.range_major_m, s.range_minor_m, s.range_vertical_m] for s in model.structures]
        or [[max_radius_m] * 3],
        dtype=np.float64,
    )
    return np.minimum(ranges.max(axis=0), max_radius_m)


def find_candidates(
    data: FloatArray, targets: FloatArray, model: VariogramModel, radii: FloatArray, k: int
) -> tuple[IntArray, FloatArray]:
    """Candidatos más cercanos de cada objetivo dentro del elipsoide de búsqueda.

    Args:
        data: coordenadas de los datos `(n, 3)` (m).
        targets: centros de los objetivos `(t, 3)` (m).
        model: modelo de variograma (orientación del elipsoide).
        radii: radios mayor, menor y vertical (m).
        k: candidatos por objetivo.

    Returns:
        `(índices, distancias)` de forma `(t, k)`, ordenados por distancia anisótropa
        (adimensional, ≤ 1 dentro del elipsoide); sin candidato, índice −1 y distancia ∞.
    """
    from scipy.spatial import KDTree

    rotation = rotation_axes(model.azimuth_deg, model.dip_deg, model.rake_deg)
    scale = rotation.T / radii
    k = min(k, len(data))
    if k == 0:
        empty = np.full((len(targets), 0), -1, dtype=np.int64)
        return empty, np.zeros((len(targets), 0))
    dist, idx = KDTree(data @ scale).query(targets @ scale, k=k, distance_upper_bound=1.0 + 1e-9)
    dist = np.asarray(dist, dtype=np.float64).reshape(len(targets), k)
    idx = np.asarray(idx, dtype=np.int64).reshape(len(targets), k)
    idx[~np.isfinite(dist)] = -1
    return idx, dist


def block_variance(model: VariogramModel, offsets: FloatArray) -> float:
    """Covarianza media del bloque consigo mismo, `C̄(V,V)`.

    Args:
        model: modelo de variograma.
        offsets: puntos de discretización `(d, 3)` (m).

    Returns:
        Promedio de `C` sobre todos los pares de puntos, incluidos los iguales (unidad²).
    """
    h = (offsets[:, None, :] - offsets[None, :, :]).reshape(-1, 3)
    return float(model.total_sill - variogram_value(model, h).mean())


@_jit
def _covariance(
    dx: float,
    dy: float,
    dz: float,
    rotation: FloatArray,
    nugget: float,
    sills: FloatArray,
    ranges: FloatArray,
    total: float,
) -> float:
    """`C(h) = meseta − γ(h)` para un vector (m), con las estructuras esféricas del modelo."""
    gamma = 0.0
    if dx * dx + dy * dy + dz * dz > _ZERO * _ZERO:
        gamma = nugget
    lx = rotation[0, 0] * dx + rotation[0, 1] * dy + rotation[0, 2] * dz
    ly = rotation[1, 0] * dx + rotation[1, 1] * dy + rotation[1, 2] * dz
    lz = rotation[2, 0] * dx + rotation[2, 1] * dy + rotation[2, 2] * dz
    for s in range(sills.shape[0]):
        r = np.sqrt((lx / ranges[s, 0]) ** 2 + (ly / ranges[s, 1]) ** 2 + (lz / ranges[s, 2]) ** 2)
        r = min(r, 1.0)
        gamma += sills[s] * (1.5 * r - 0.5 * r**3)
    return total - gamma


@_jit
def _solve(a: FloatArray, b: FloatArray, out: FloatArray) -> bool:
    """Resuelve `a x = b` en `out`; False si el sistema es singular.

    El `try` vive aquí y no en los bucles `prange`: numba no paraleliza un bucle con más de una
    salida, y una excepción capturada cuenta como salida.
    """
    try:
        out[:] = np.linalg.solve(a, b)
    except Exception:  # sistema singular (p. ej. datos duplicados)
        return False
    return True


@_jit_parallel
def _krige_kernel(
    data: FloatArray,
    values: FloatArray,
    holes: IntArray,
    targets: FloatArray,
    cand_idx: IntArray,
    offsets: FloatArray,
    rotation: FloatArray,
    nugget: float,
    sills: FloatArray,
    ranges: FloatArray,
    total: float,
    cvv: float,
    mean: float,
    min_samples: int,
    max_samples: int,
    max_per_octant: int,
    max_per_hole: int,
    out: FloatArray,
    extra: FloatArray,
    extra_out: FloatArray,
) -> None:
    """Selección de vecinos y sistemas OK / SK por objetivo; escribe `out[t, :]`.

    `extra` `(n, m)` son columnas adicionales que se estiman con los mismos pesos OK
    (`extra_out[t, :]`, NaN donde no se estima).
    """
    n_disc = offsets.shape[0]
    for t in numba.prange(targets.shape[0]):
        cx, cy, cz = targets[t, 0], targets[t, 1], targets[t, 2]
        chosen = np.empty(max_samples, dtype=np.int64)
        chosen_holes = np.empty(max_samples, dtype=np.int64)
        per_octant = np.zeros(8, dtype=np.int64)
        n = 0
        for c in range(cand_idx.shape[1]):
            i = cand_idx[t, c]
            if i < 0 or n >= max_samples:
                break
            dx, dy, dz = data[i, 0] - cx, data[i, 1] - cy, data[i, 2] - cz
            lx = rotation[0, 0] * dx + rotation[0, 1] * dy + rotation[0, 2] * dz
            ly = rotation[1, 0] * dx + rotation[1, 1] * dy + rotation[1, 2] * dz
            lz = rotation[2, 0] * dx + rotation[2, 1] * dy + rotation[2, 2] * dz
            octant = (lx >= 0.0) * 1 + (ly >= 0.0) * 2 + (lz >= 0.0) * 4
            if per_octant[octant] >= max_per_octant:
                continue
            same_hole = 0
            for j in range(n):
                if chosen_holes[j] == holes[i]:
                    same_hole += 1
            if same_hole >= max_per_hole:
                continue
            per_octant[octant] += 1
            chosen[n] = i
            chosen_holes[n] = holes[i]
            n += 1
        out[t, 4] = n
        n_oct = 0
        for o in range(8):
            if per_octant[o] > 0:
                n_oct += 1
        out[t, 5] = n_oct
        n_holes = 0
        for j in range(n):
            first = True
            for q in range(j):
                if chosen_holes[q] == chosen_holes[j]:
                    first = False
            if first:
                n_holes += 1
        out[t, 6] = n_holes
        for col in (0, 1, 2, 3, 7, 8, 9, 10):
            out[t, col] = np.nan
        for col in range(extra.shape[1]):
            extra_out[t, col] = np.nan
        if n < min_samples or n == 0:
            continue
        distance = 0.0
        for j in range(n):
            i = chosen[j]
            distance += np.sqrt(
                (data[i, 0] - cx) ** 2 + (data[i, 1] - cy) ** 2 + (data[i, 2] - cz) ** 2
            )
        out[t, 7] = distance / n
        a_ok = np.zeros((n + 1, n + 1))
        b_ok = np.zeros(n + 1)
        for j in range(n):
            i = chosen[j]
            for q in range(j, n):
                k = chosen[q]
                cov = _covariance(
                    data[i, 0] - data[k, 0],
                    data[i, 1] - data[k, 1],
                    data[i, 2] - data[k, 2],
                    rotation,
                    nugget,
                    sills,
                    ranges,
                    total,
                )
                a_ok[j, q] = cov
                a_ok[q, j] = cov
            acc = 0.0
            for d in range(n_disc):
                acc += _covariance(
                    data[i, 0] - (cx + offsets[d, 0]),
                    data[i, 1] - (cy + offsets[d, 1]),
                    data[i, 2] - (cz + offsets[d, 2]),
                    rotation,
                    nugget,
                    sills,
                    ranges,
                    total,
                )
            b_ok[j] = acc / n_disc
            a_ok[j, n] = 1.0
            a_ok[n, j] = 1.0
        b_ok[n] = 1.0
        w_ok = np.empty(n + 1)
        w_sk = np.empty(n)
        if not _solve(a_ok, b_ok, w_ok) or not _solve(a_ok[:n, :n].copy(), b_ok[:n].copy(), w_sk):
            continue
        ok = 0.0
        sk = mean
        ok_reduction = 0.0
        sk_reduction = 0.0
        for j in range(n):
            z = values[chosen[j]]
            ok += w_ok[j] * z
            sk += w_sk[j] * (z - mean)
            ok_reduction += w_ok[j] * b_ok[j]
            sk_reduction += w_sk[j] * b_ok[j]
        for col in range(extra.shape[1]):
            acc_extra = 0.0
            for j in range(n):
                acc_extra += w_ok[j] * extra[chosen[j], col]
            extra_out[t, col] = acc_extra
        mu = w_ok[n]
        ok_var = cvv - ok_reduction - mu
        out[t, 0] = ok
        out[t, 1] = ok_var
        out[t, 2] = sk
        out[t, 3] = cvv - sk_reduction
        out[t, 8] = mu
        out[t, 9] = (cvv - ok_var) / cvv if cvv > _ZERO else np.nan
        # Pendiente de la regresión de la ley real sobre la estimada: cov(Z_V, Z*) / var(Z*),
        # con cov = λᵀc̄ y var(Z*) = λᵀCλ = λᵀc̄ − μ.
        denominator = ok_reduction - mu
        out[t, 10] = ok_reduction / denominator if abs(denominator) > _ZERO else np.nan


def krige(
    data: FloatArray,
    values: FloatArray,
    holes: IntArray,
    targets: FloatArray,
    model: VariogramModel,
    offsets: FloatArray,
    search: SearchConfig,
    mean: float,
    batch: int = 20000,
) -> pd.DataFrame:
    """Kriging ordinario y simple de bloques (o puntos, con `offsets` = un punto en 0).

    Args:
        data: coordenadas de los datos `(n, 3)` (m, m, msnm).
        values: valores de los datos `(n,)` (unidad de la ley, p. ej. ppb).
        holes: código entero del sondaje de cada dato `(n,)`.
        targets: centros de los bloques `(t, 3)` (m, m, msnm).
        model: modelo de variograma (unidad²).
        offsets: puntos de discretización relativos al centro `(d, 3)` (m).
        search: vecindario de búsqueda (`configs/kriging.yaml`).
        mean: media del SK (unidad de la ley).
        batch: objetivos por lote de búsqueda.

    Returns:
        Una fila por objetivo con `KRIGING_COLUMNS`; sin vecinos suficientes o con sistema
        singular, estimaciones y diagnósticos en NaN (los conteos se guardan igual).
    """
    frame, _ = _krige(
        data,
        values,
        np.zeros((len(values), 0)),
        holes,
        targets,
        model,
        offsets,
        search,
        mean,
        batch,
    )
    return frame


def krige_columns(
    data: FloatArray,
    columns: FloatArray,
    holes: IntArray,
    targets: FloatArray,
    model: VariogramModel,
    offsets: FloatArray,
    search: SearchConfig,
    batch: int = 20000,
) -> tuple[pd.DataFrame, FloatArray]:
    """Kriging ordinario de varias columnas con los mismos pesos (p. ej. indicadores del IK).

    Args:
        data: coordenadas de los datos `(n, 3)` (m, m, msnm).
        columns: valores `(n, m)`; la primera columna también va a `KRIGING_COLUMNS`.
        holes: código entero del sondaje de cada dato `(n,)`.
        targets: centros de los bloques `(t, 3)` (m, m, msnm).
        model: modelo de variograma común.
        offsets: puntos de discretización relativos al centro `(d, 3)` (m).
        search: vecindario de búsqueda.
        batch: objetivos por lote de búsqueda.

    Returns:
        `(diagnósticos, estimaciones)`: la tabla de `krige` para la primera columna (media del
        SK 0) y las estimaciones OK `(t, m)` de todas (NaN donde no se estima).
    """
    columns = np.ascontiguousarray(np.atleast_2d(columns.T).T, dtype=np.float64)
    return _krige(data, columns[:, 0], columns, holes, targets, model, offsets, search, 0.0, batch)


def _krige(
    data: FloatArray,
    values: FloatArray,
    extra: FloatArray,
    holes: IntArray,
    targets: FloatArray,
    model: VariogramModel,
    offsets: FloatArray,
    search: SearchConfig,
    mean: float,
    batch: int,
) -> tuple[pd.DataFrame, FloatArray]:
    """Núcleo común de `krige` y `krige_columns`."""
    data = np.ascontiguousarray(data, dtype=np.float64)
    values = np.ascontiguousarray(values, dtype=np.float64)
    extra = np.ascontiguousarray(extra, dtype=np.float64)
    holes = np.ascontiguousarray(holes, dtype=np.int64)
    targets = np.ascontiguousarray(np.atleast_2d(targets), dtype=np.float64)
    offsets = np.ascontiguousarray(np.atleast_2d(offsets), dtype=np.float64)
    rotation = np.ascontiguousarray(rotation_axes(model.azimuth_deg, model.dip_deg, model.rake_deg))
    sills = np.array([s.sill for s in model.structures], dtype=np.float64)
    ranges = np.array(
        [[s.range_major_m, s.range_minor_m, s.range_vertical_m] for s in model.structures],
        dtype=np.float64,
    ).reshape(-1, 3)
    radii = search_radii(model, search.max_radius_m)
    cvv = block_variance(model, offsets)
    out = np.empty((len(targets), _N_OUT), dtype=np.float64)
    extra_out = np.empty((len(targets), extra.shape[1]), dtype=np.float64)
    for start in range(0, len(targets), batch):
        chunk = targets[start : start + batch]
        idx, _ = find_candidates(data, chunk, model, radii, search.candidates)
        part = np.empty((len(chunk), _N_OUT), dtype=np.float64)
        part_extra = np.empty((len(chunk), extra.shape[1]), dtype=np.float64)
        _krige_kernel(
            data,
            values,
            holes,
            chunk,
            np.ascontiguousarray(idx),
            offsets,
            rotation,
            float(model.nugget),
            sills,
            ranges,
            float(model.total_sill),
            cvv,
            float(mean),
            search.min_samples,
            search.max_samples,
            search.max_per_octant,
            search.max_per_hole,
            part,
            extra,
            part_extra,
        )
        out[start : start + len(chunk)] = part
        extra_out[start : start + len(chunk)] = part_extra
    frame = pd.DataFrame(out, columns=list(KRIGING_COLUMNS))
    for column in ("n_samples", "n_octants", "n_holes"):
        frame[column] = frame[column].astype(np.int64)
    return frame, extra_out
