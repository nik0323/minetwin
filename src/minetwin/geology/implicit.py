"""Modelamiento implícito de sólidos de dominio (tarea 3.2, PLAN §6 M2).

Método (diseño en `docs/superpowers/specs/2026-12-20-solidos-dominio-design.md`):

1. **Distancia con signo a lo largo del sondaje** (`signed_distances`): por muestra y dominio,
   negativa adentro y positiva afuera, truncada en ±`cap_m`.
2. **Interpolación RBF local** (`fit_fields`) de cada campo en una grilla regular (`make_grid`).
3. **Partición** (`partition_level`): en cada celda gana el dominio de menor distancia; el sólido
   de `d` es la isosuperficie 0 de `f_d − min_{o≠d} f_o`. Fuera del volumen modelado (celdas a más
   de `mask_m` de una muestra) no hay sólido.
4. **Superficies** por marching cubes (`extract_solid`), cerradas con un borde de relleno y
   suavizadas por Taubin (`smooth_mesh`, solo visual).
5. **Validación por sondajes** (`cross_validate`): GroupKFold por sondaje frente a la línea base de
   vecino más cercano.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.interpolate import RBFInterpolator
from scipy.sparse import coo_matrix, diags
from scipy.spatial import KDTree
from skimage.measure import marching_cubes

from minetwin.config import SolidsConfig
from minetwin.io.vtk import TriangleMesh

COORDS: Final = ("x_mid", "y_mid", "z_mid")
SUMMARY_COLUMNS: Final = (
    "domain",
    "volume_m3",
    "cells",
    "vertices",
    "faces",
    "samples",
    "sample_m",
    "cv_accuracy",
    "nn_accuracy",
)

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]


def signed_distances(samples: pd.DataFrame, domains: Sequence[str], cap_m: float) -> FloatArray:
    """Distancia con signo de cada muestra a cada dominio, a lo largo del sondaje.

    El contacto es el punto medio entre dos muestras contiguas (en profundidad) de dominio
    distinto. Para el dominio `d`, la distancia es la del punto medio de la muestra al contacto de
    `d` más cercano en el mismo sondaje: negativa si la muestra está en `d`, positiva si no.
    Se trunca en ±`cap_m`; sin contactos de `d` en el sondaje vale ±`cap_m`.

    Args:
        samples: `hole_id`, `depth_from`, `depth_to` (m) y `domain` (código, no nulo).
        domains: dominios a modelar, en el orden de las columnas de salida.
        cap_m: truncamiento (m).

    Returns:
        Matriz `(len(samples), len(domains))` en m, en el orden de las filas de `samples`.

    Raises:
        ValueError: si hay dominios nulos o fuera de `domains`.
    """
    if samples["domain"].isna().any():
        raise ValueError("hay muestras con dominio nulo: se excluyen antes de modelar")
    unknown = sorted(set(samples["domain"].astype(str)) - set(domains))
    if unknown:
        raise ValueError(f"dominios de las muestras que no se modelan: {unknown}")
    out = np.full((len(samples), len(domains)), cap_m, dtype=np.float64)
    position = np.arange(len(samples))
    ordered = samples.assign(_pos=position).sort_values(["hole_id", "depth_from"], kind="stable")
    for _, one in ordered.groupby("hole_id", sort=False):
        rows = one["_pos"].to_numpy()
        tops = one["depth_from"].to_numpy(dtype=np.float64)
        bottoms = one["depth_to"].to_numpy(dtype=np.float64)
        mids = (tops + bottoms) / 2
        codes = one["domain"].astype(str).to_numpy()
        for j, domain in enumerate(domains):
            inside = codes == domain
            if not inside.any():
                continue  # todo afuera: +cap (ya puesto)
            change = np.flatnonzero(inside[1:] != inside[:-1])
            if change.size == 0:
                out[rows, j] = -cap_m
                continue
            contacts = (bottoms[change] + tops[change + 1]) / 2
            distance = np.abs(mids[:, None] - contacts[None, :]).min(axis=1)
            out[rows, j] = np.clip(np.where(inside, -distance, distance), -cap_m, cap_m)
    return out


@dataclass(frozen=True)
class Grid:
    """Grilla regular de celdas cúbicas.

    Attributes:
        origin: centro de la primera celda (m, m, msnm).
        cell_m: lado de la celda (m).
        shape: número de celdas en x, y, z.
    """

    origin: FloatArray
    cell_m: float
    shape: tuple[int, int, int]

    def axes(self) -> tuple[FloatArray, FloatArray, FloatArray]:
        """Coordenadas de los centros de celda por eje (m, m, msnm)."""
        x, y, z = (self.origin[k] + self.cell_m * np.arange(self.shape[k]) for k in range(3))
        return x, y, z

    def points(self) -> FloatArray:
        """Centros de celda `(nx·ny·nz, 3)` en orden 'ij' (z varía más rápido)."""
        mesh = np.meshgrid(*self.axes(), indexing="ij")
        return np.stack(mesh, axis=-1).reshape(-1, 3)


def make_grid(points: FloatArray, cell_m: float, pad_m: float) -> Grid:
    """Grilla que cubre los puntos con un margen.

    Args:
        points: coordenadas `(n, 3)` (m, m, msnm).
        cell_m: lado de la celda (m).
        pad_m: margen a cada lado (m).

    Returns:
        Grilla con centros desde `min − pad_m` hasta al menos `max + pad_m`.
    """
    low = points.min(axis=0) - pad_m
    span = points.max(axis=0) + pad_m - low
    counts = np.floor(span / cell_m + 1e-9).astype(int) + 1
    shape = (int(counts[0]), int(counts[1]), int(counts[2]))
    return Grid(origin=low.astype(np.float64), cell_m=cell_m, shape=shape)


def fit_fields(
    points: FloatArray, values: FloatArray, targets: FloatArray, config: SolidsConfig
) -> FloatArray:
    """Interpola cada columna de `values` en `targets` con una RBF local.

    Args:
        points: coordenadas de las muestras `(n, 3)` (m).
        values: campos en las muestras `(n, k)` (m).
        targets: puntos donde evaluar `(t, 3)` (m).
        config: núcleo, vecinos y suavizado (`configs/solids.yaml`).

    Returns:
        Campos interpolados `(t, k)` (m).
    """
    rbf = RBFInterpolator(
        points,
        values,
        neighbors=min(config.neighbors, len(points)),
        smoothing=config.smoothing,
        kernel=config.kernel,
    )
    return np.asarray(rbf(targets), dtype=np.float64)


def partition_level(
    fields: FloatArray, j: int, mask: NDArray[np.bool_], cap_m: float
) -> FloatArray:
    """Campo cuya isosuperficie 0 es el borde del dominio `j` en la partición.

    Args:
        fields: distancias interpoladas `(n, k)` (m).
        j: columna del dominio.
        mask: celdas dentro del volumen modelado `(n,)`.
        cap_m: valor positivo (afuera) para las celdas fuera del volumen (m).

    Returns:
        `f_j − min_{o≠j} f_o` (negativo donde gana `j`), `cap_m` fuera de `mask`.
    """
    others = np.delete(fields, j, axis=1)
    rival = others.min(axis=1) if others.shape[1] else np.full(len(fields), cap_m)
    level = fields[:, j] - rival
    return np.where(mask, level, cap_m)


def extract_solid(level: FloatArray, grid: Grid) -> TriangleMesh:
    """Superficie cerrada `level = 0` por marching cubes, con normales hacia afuera.

    Args:
        level: campo `grid.shape` (negativo adentro).
        grid: grilla del campo.

    Returns:
        Malla en coordenadas del proyecto; vacía si no hay celdas adentro.
    """
    if not (level < 0).any():
        return TriangleMesh(np.empty((0, 3)), np.empty((0, 3), dtype=np.int64))
    outside = max(float(np.abs(level).max()), 1.0)
    padded = np.pad(level, 1, constant_values=outside)
    vertices, faces, _, _ = marching_cubes(padded, level=0.0, spacing=(grid.cell_m,) * 3)
    vertices = vertices + grid.origin - grid.cell_m
    # Con el campo negativo adentro, el gradiente apunta hacia afuera y marching cubes
    # ("descent") orienta los triángulos con la normal hacia afuera (volumen positivo).
    return TriangleMesh(vertices.astype(np.float64), faces.astype(np.int64))


def smooth_mesh(
    mesh: TriangleMesh, iterations: int, lam: float = 0.5, mu: float = -0.53
) -> TriangleMesh:
    """Suavizado de Taubin: alterna un paso que encoge (`lam`) y uno que expande (`mu`).

    Quita el escalonado de marching cubes sin el encogimiento del suavizado laplaciano simple.
    No cambia la conectividad.

    Args:
        mesh: malla a suavizar (m).
        iterations: pasadas (cada una = un paso `lam` y un paso `mu`).
        lam: factor del paso que encoge (adimensional, 0–1).
        mu: factor del paso que expande (adimensional, negativo, `|mu| > lam`).

    Returns:
        Malla con los vértices movidos.
    """
    if iterations == 0 or mesh.n_faces == 0:
        return mesh
    n = mesh.n_vertices
    a, b, c = mesh.faces.T
    rows = np.concatenate([a, b, b, c, c, a])
    cols = np.concatenate([b, a, c, b, a, c])
    adjacency = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(n, n)).tocsr()
    adjacency.data[:] = 1.0  # aristas compartidas por dos triángulos cuentan una vez
    degree = np.asarray(adjacency.sum(axis=1)).ravel()
    average = diags(1.0 / np.maximum(degree, 1.0)) @ adjacency
    vertices = mesh.vertices.copy()
    for _ in range(iterations):
        for factor in (lam, mu):
            vertices = vertices + factor * (average @ vertices - vertices)
    return TriangleMesh(vertices, mesh.faces)


def hole_folds(holes: NDArray[np.str_], folds: int, seed: int) -> IntArray:
    """Grupo de validación de cada muestra: los sondajes se reparten al azar en `folds` grupos.

    Args:
        holes: sondaje de cada muestra.
        folds: número de grupos.
        seed: semilla (`minetwin.utils.seeds.derive_seed`).

    Returns:
        Grupo (0 … folds−1) de cada muestra; todas las muestras de un sondaje comparten grupo.

    Raises:
        ValueError: si hay menos sondajes que grupos.
    """
    unique = np.unique(holes)
    if len(unique) < folds:
        raise ValueError(f"hay {len(unique)} sondajes para {folds} grupos de validación")
    rng = np.random.default_rng(seed)
    of_hole = rng.permutation(len(unique)) % folds
    return of_hole[np.searchsorted(unique, holes)].astype(np.int64)


def cross_validate(
    points: FloatArray,
    distances: FloatArray,
    holes: NDArray[np.str_],
    config: SolidsConfig,
    seed: int,
) -> tuple[IntArray, IntArray]:
    """Dominio predicho en cada muestra con su sondaje fuera del ajuste (GroupKFold).

    Args:
        points: coordenadas de las muestras `(n, 3)` (m).
        distances: distancias con signo `(n, k)` (m).
        holes: sondaje de cada muestra.
        config: parámetros del modelo y número de grupos.
        seed: semilla del reparto de sondajes.

    Returns:
        `(rbf, nn)`: columna de dominio predicha por el modelo y por el vecino más cercano.
    """
    fold = hole_folds(holes, config.folds, seed)
    observed = distances.argmin(axis=1)
    rbf = np.empty(len(points), dtype=np.int64)
    nn = np.empty(len(points), dtype=np.int64)
    for k in range(config.folds):
        test = fold == k
        train = ~test
        fields = fit_fields(points[train], distances[train], points[test], config)
        rbf[test] = fields.argmin(axis=1)
        _, nearest = KDTree(points[train]).query(points[test])
        nn[test] = observed[train][nearest]
    return rbf, nn


@dataclass(frozen=True)
class SolidsResult:
    """Sólidos de dominio y su resumen.

    Attributes:
        meshes: dominio → malla cerrada (vacía si el dominio no gana ninguna celda).
        summary: una fila por dominio (`SUMMARY_COLUMNS`): volumen (m³) y celdas de la
            partición, tamaño de la malla, muestras y metros, y acierto ponderado por largo con
            validación por sondajes (modelo y vecino más cercano; NaN sin muestras).
        overall: aciertos globales (fracción; NaN con un solo sondaje), grupos de validación
            usados (`folds`, a lo sumo uno por sondaje; 0 = sin validación), volumen modelado (m³)
            y celdas modeladas.
        grid: grilla usada.
    """

    meshes: dict[str, TriangleMesh]
    summary: pd.DataFrame
    overall: dict[str, float]
    grid: Grid


def _weighted_hits(hit: NDArray[np.bool_], weight: FloatArray) -> float:
    total = float(weight.sum())
    return float((weight * hit).sum() / total) if total > 0 else float("nan")


def build_solids(
    samples: pd.DataFrame, domains: Sequence[str], config: SolidsConfig, seed: int
) -> SolidsResult:
    """Modela los sólidos de dominio a partir de muestras con dominio y coordenadas.

    Args:
        samples: `hole_id`, `depth_from`, `depth_to` (m), `domain` (código, no nulo) y
            `x_mid`, `y_mid`, `z_mid` (m, m, msnm) del punto medio de cada muestra.
        domains: dominios a modelar (orden del resumen).
        config: `configs/solids.yaml`.
        seed: semilla de la validación por sondajes.

    Returns:
        Mallas, resumen por dominio y cifras globales.
    """
    points = samples[list(COORDS)].to_numpy(dtype=np.float64)
    distances = signed_distances(samples, domains, config.cap_m)
    grid = make_grid(points, config.cell_m, config.mask_m)
    centres = grid.points()
    near, _ = KDTree(points).query(centres, distance_upper_bound=config.mask_m)
    mask = np.isfinite(near) & (near <= config.mask_m)
    fields = np.full((len(centres), len(domains)), config.cap_m)
    fields[mask] = fit_fields(points, distances, centres[mask], config)
    winner = np.where(mask, fields.argmin(axis=1), -1)

    holes = np.asarray(samples["hole_id"].astype(str), dtype=np.str_)
    folds = min(config.folds, len(np.unique(holes)))
    truth = np.array([list(domains).index(d) for d in samples["domain"].astype(str)])
    length = (samples["depth_to"] - samples["depth_from"]).to_numpy(dtype=np.float64)
    if folds >= 2:
        cv_config = config.model_copy(update={"folds": folds})
        rbf, nn = cross_validate(points, distances, holes, cv_config, seed)
        scored = np.ones(len(truth), dtype=bool)
    else:  # un solo sondaje: no hay con qué validar
        rbf = nn = np.full(len(truth), -1, dtype=np.int64)
        scored = np.zeros(len(truth), dtype=bool)
    cell_volume = config.cell_m**3

    meshes: dict[str, TriangleMesh] = {}
    rows = []
    for j, domain in enumerate(domains):
        level = partition_level(fields, j, mask, config.cap_m).reshape(grid.shape)
        mesh = smooth_mesh(extract_solid(level, grid), config.mesh_smoothing)
        meshes[domain] = mesh
        mine = truth == j
        cells = int((winner == j).sum())
        rows.append(
            (
                domain,
                cells * cell_volume,
                cells,
                mesh.n_vertices,
                mesh.n_faces,
                int(mine.sum()),
                float(length[mine].sum()),
                _weighted_hits(rbf[mine] == j, length[mine] * scored[mine]),
                _weighted_hits(nn[mine] == j, length[mine] * scored[mine]),
            )
        )
    summary = pd.DataFrame(rows, columns=list(SUMMARY_COLUMNS))
    overall = {
        "cv_accuracy": _weighted_hits(rbf == truth, length * scored),
        "nn_accuracy": _weighted_hits(nn == truth, length * scored),
        "folds": float(folds if folds >= 2 else 0),
        "modelled_m3": float(mask.sum()) * cell_volume,
        "cells": float(mask.sum()),
    }
    return SolidsResult(meshes, summary, overall, grid)
