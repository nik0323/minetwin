"""Clasificación de recursos y curvas tonelaje-ley con incertidumbre (tarea 5.3).

PLAN §6 M6. Diseño en `docs/superpowers/specs/2026-12-21-recursos-design.md`. Unidades: toneladas
métricas, ley en g/t Au y metal en onzas troy.

La clasificación exige los tres criterios del PLAN a la vez: distancia a los sondajes, sondajes
usados e incertidumbre de la SGS, medida como el error relativo de la ley de un panel de
producción (un trimestre para Medido, un año para Indicado).
"""

from collections.abc import Sequence
from itertools import product
from typing import Final

import numpy as np
from numpy.typing import NDArray

from minetwin.config import CategoryConfig, ClassificationConfig

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
BoolArray = NDArray[np.bool_]

GRAMS_PER_OZ: Final = 31.1034768
"""Gramos por onza troy."""
CATEGORIES: Final = ("Medido", "Indicado", "Inferido", "Sin clasificar")
"""Categorías en orden de confianza; `classify` devuelve su índice."""


def hole_distances(
    targets: FloatArray, data: FloatArray, holes: IntArray, k: int, max_m: float
) -> FloatArray:
    """Distancia de cada objetivo a sus `k` sondajes más cercanos.

    La distancia a un sondaje es la de su muestra más próxima (euclidiana).

    Args:
        targets: centros de los bloques `(t, 3)` (m).
        data: coordenadas de las muestras `(n, 3)` (m).
        holes: código del sondaje de cada muestra `(n,)`.
        k: sondajes a buscar.
        max_m: distancia máxima (m); más lejos no cuenta.

    Returns:
        Distancias `(t, k)` crecientes (m); ∞ donde no hay tantos sondajes a menos de `max_m`.
    """
    from scipy.spatial import KDTree

    best = np.full((len(targets), k), np.inf)
    for hole in np.unique(holes):
        found, _ = KDTree(data[holes == hole]).query(
            targets, distance_upper_bound=max_m, workers=-1
        )
        distance = np.asarray(found, dtype=np.float64)
        closer = distance < best[:, -1]
        best[closer, -1] = distance[closer]
        best[closer] = np.sort(best[closer], axis=1)
    return best


def panel_codes(
    ijk: IntArray,
    block_size_m: Sequence[float],
    panel_m: Sequence[float],
    shift: Sequence[float] = (0.0, 0.0, 0.0),
) -> IntArray:
    """Panel de producción de cada bloque en una grilla regular.

    Args:
        ijk: índices de los bloques `(b, 3)`.
        block_size_m: tamaño del bloque (m).
        panel_m: tamaño del panel (m).
        shift: corrimiento del origen de la grilla de paneles, en fracción de panel.

    Returns:
        Código entero del panel de cada bloque, de 0 a paneles − 1.
    """
    size = np.asarray(block_size_m, dtype=np.float64)
    position = (ijk + 0.5) * size / np.asarray(panel_m, dtype=np.float64)
    panel = np.floor(position + np.asarray(shift, dtype=np.float64)).astype(np.int64)
    _, codes = np.unique(panel, axis=0, return_inverse=True)
    return np.asarray(codes, dtype=np.int64).reshape(-1)


def panel_error(
    values: NDArray[np.floating], tonnes: FloatArray, codes: IntArray, confidence: float
) -> FloatArray:
    """Error relativo de la ley media de cada panel entre realizaciones.

    Args:
        values: ley de los bloques `(b, realizaciones)`.
        tonnes: toneladas de cada bloque `(b,)`.
        codes: panel de cada bloque.
        confidence: confianza del intervalo (p. ej. 0.90 → P5–P95).

    Returns:
        Por bloque, el de su panel: semiancho del intervalo / media (fracción; ∞ si la media
        es 0).

    Raises:
        ValueError: si no hay una tonelada por bloque.
    """
    if len(tonnes) != len(values):
        raise ValueError("debe haber un valor de toneladas por bloque")
    n = int(codes.max()) + 1
    mass = np.bincount(codes, weights=tonnes, minlength=n)
    grades = np.empty((n, values.shape[1]))
    for r in range(values.shape[1]):
        grades[:, r] = np.bincount(codes, weights=tonnes * values[:, r], minlength=n) / mass
    tail = 100 * (1 - confidence) / 2
    low, high = np.percentile(grades, [tail, 100 - tail], axis=1)
    mean = grades.mean(axis=1)
    error = np.full(n, np.inf)
    positive = mean > 0
    error[positive] = (high - low)[positive] / 2 / mean[positive]
    return error[codes]


def moving_panel_error(
    values: NDArray[np.floating],
    tonnes: FloatArray,
    ijk: IntArray,
    block_size_m: Sequence[float],
    panel_m: Sequence[float],
    confidence: float,
) -> FloatArray:
    """Error relativo del panel que no depende de dónde empieza la grilla de paneles.

    Con una sola grilla, que un bloque pase o no el umbral depende del origen, que es
    arbitrario. Se calcula el error con la grilla corrida 0 y medio panel en cada eje (8
    orígenes) y cada bloque toma la mediana.

    Args:
        values: ley de los bloques `(b, realizaciones)`.
        tonnes: toneladas de cada bloque `(b,)`.
        ijk: índices de los bloques `(b, 3)`.
        block_size_m: tamaño del bloque (m).
        panel_m: tamaño del panel (m).
        confidence: confianza del intervalo.

    Returns:
        Error relativo por bloque (fracción).
    """
    errors = [
        panel_error(values, tonnes, panel_codes(ijk, block_size_m, panel_m, shift), confidence)
        for shift in product((0.0, 0.5), repeat=3)
    ]
    return np.asarray(np.median(errors, axis=0), dtype=np.float64)


def meets(
    spacing: FloatArray, holes: IntArray, error: FloatArray, category: CategoryConfig
) -> BoolArray:
    """Bloques que cumplen todos los criterios de una categoría.

    Args:
        spacing: distancia media a los sondajes más cercanos (m; ∞ si faltan).
        holes: sondajes usados por el kriging.
        error: error relativo del panel de la categoría (fracción).
        category: criterios.

    Returns:
        Máscara por bloque.
    """
    return np.asarray(
        (spacing <= category.max_spacing_m)
        & (holes >= category.min_holes)
        & (error <= category.max_error),
        dtype=np.bool_,
    )


def classify(
    spacing: FloatArray,
    nearest: FloatArray,
    holes: IntArray,
    error_measured: FloatArray,
    error_indicated: FloatArray,
    config: ClassificationConfig,
) -> IntArray:
    """Categoría de cada bloque. Medido exige cumplir también los criterios de Indicado.

    Args:
        spacing: distancia media a los sondajes más cercanos (m; ∞ si faltan).
        nearest: distancia al sondaje más cercano (m).
        holes: sondajes usados por el kriging.
        error_measured: error relativo del panel de Medido (trimestral).
        error_indicated: error relativo del panel de Indicado (anual).
        config: criterios.

    Returns:
        Índice en `CATEGORIES`.
    """
    out = np.full(len(spacing), CATEGORIES.index("Sin clasificar"), dtype=np.int64)
    out[nearest <= config.inferred_max_distance_m] = CATEGORIES.index("Inferido")
    indicated = meets(spacing, holes, error_indicated, config.indicated)
    measured = meets(spacing, holes, error_measured, config.measured)
    out[indicated] = CATEGORIES.index("Indicado")
    out[measured & indicated] = CATEGORIES.index("Medido")
    return out


def grade_tonnage(
    values: NDArray[np.floating],
    tonnes: FloatArray,
    groups: IntArray,
    n_groups: int,
    cutoffs: FloatArray,
) -> tuple[FloatArray, FloatArray]:
    """Toneladas y metal sobre cada ley de corte, por grupo y realización.

    Args:
        values: ley de los bloques `(b, realizaciones)` (g/t).
        tonnes: toneladas de cada bloque `(b,)`.
        groups: grupo de cada bloque (p. ej. dominio × categoría), de 0 a `n_groups` − 1.
        n_groups: cantidad de grupos.
        cutoffs: leyes de corte crecientes (g/t); un bloque cuenta si su ley es ≥ corte.

    Returns:
        `(toneladas, onzas)`, cada una `(grupos, cortes, realizaciones)`.

    Raises:
        ValueError: si hay leyes que no son finitas (contarían toneladas sin metal).
    """
    if not np.isfinite(values).all():
        raise ValueError("hay leyes sin valor: filtrar los bloques sin estimar")
    n_cut, n_real = len(cutoffs), values.shape[1]
    tons = np.empty((n_groups, n_cut, n_real))
    ounces = np.empty((n_groups, n_cut, n_real))
    for r in range(n_real):
        grade = np.asarray(values[:, r], dtype=np.float64)
        band = np.searchsorted(cutoffs, grade, side="right") - 1  # último corte ≤ ley
        above = band >= 0
        cell = groups[above] * n_cut + band[above]
        size = n_groups * n_cut
        for out, weight in ((tons, tonnes[above]), (ounces, tonnes[above] * grade[above])):
            per_band = np.bincount(cell, weights=weight, minlength=size).reshape(n_groups, n_cut)
            out[:, :, r] = per_band[:, ::-1].cumsum(axis=1)[:, ::-1]
    return tons, ounces / GRAMS_PER_OZ
