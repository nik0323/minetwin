"""Variografía propia: experimental direccional, a lo largo del sondaje, mapas y ajuste (4.1).

PLAN §6 M4 y ADR-011. Diseño en `docs/superpowers/specs/2026-12-20-variografia-design.md`.

Convenciones: azimut en grados horario desde el norte (+y); inclinación (dip) en grados, negativa
hacia abajo; coordenadas x = este, y = norte, z = cota (m). El semivariograma es el de Matheron,
`γ(h) = Σ (z_i − z_j)² / (2 N(h))`, por clases `[k·lag, (k+1)·lag)`.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Any, Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]

EXPERIMENTAL_COLUMNS: Final = ("lag", "lag_center_m", "mean_distance_m", "gamma", "n_pairs")


def normal_scores(values: FloatArray, rng: np.random.Generator | None = None) -> FloatArray:
    """Transformación normal por rangos.

    Con muchos datos empatados (p. ej. leyes en el límite de detección) los rangos promediados
    juntan todo el empate en un solo puntaje y la varianza de los puntajes queda bajo 1. Con
    `rng`, los empates se desarman al azar (*despiking* aleatorio): los puntajes son una normal
    estándar completa.

    Args:
        values: datos (NaN = sin dato, se conserva).
        rng: generador para desempatar; `None` = empates promediados.

    Returns:
        `Φ⁻¹((rango − ½) / n)` para cada dato válido (adimensional).
    """
    from scipy.stats import norm, rankdata

    out = np.full(len(values), np.nan)
    valid = ~np.isnan(values)
    n = int(valid.sum())
    if n:
        data = values[valid]
        if rng is None:
            ranks = rankdata(data, method="average")
        else:
            order = np.lexsort((rng.random(n), data))
            ranks = np.empty(n)
            ranks[order] = np.arange(1, n + 1)
        out[valid] = norm.ppf((ranks - 0.5) / n)
    return out


def tied_fraction(values: FloatArray) -> float:
    """Fracción de los datos que comparte el valor más repetido (p. ej. el límite de detección).

    Args:
        values: datos (NaN se ignora).

    Returns:
        Fracción (0–1); 0 sin datos.
    """
    data = values[~np.isnan(values)]
    if not len(data):
        return 0.0
    _, counts = np.unique(data, return_counts=True)
    return float(counts.max()) / len(data)


def unit_vector(azimuth_deg: float, dip_deg: float) -> FloatArray:
    """Vector unitario (x este, y norte, z arriba) de un azimut y una inclinación.

    Args:
        azimuth_deg: azimut (°, horario desde el norte).
        dip_deg: inclinación (°, negativa hacia abajo).

    Returns:
        Vector `(3,)`.
    """
    a, d = np.radians(azimuth_deg), np.radians(dip_deg)
    return np.array([np.sin(a) * np.cos(d), np.cos(a) * np.cos(d), np.sin(d)])


def rotation_axes(azimuth_deg: float, dip_deg: float = 0.0, rake_deg: float = 0.0) -> FloatArray:
    """Ejes principales de una anisotropía (filas: mayor, menor, tercero), convención GSLIB.

    El eje mayor apunta según azimut e inclinación; el menor es horizontal y perpendicular (antes
    del cabeceo); el cabeceo (rake) gira el menor y el tercero alrededor del mayor.

    Args:
        azimuth_deg: azimut del eje mayor (°).
        dip_deg: inclinación del eje mayor (°, negativa hacia abajo).
        rake_deg: cabeceo (°).

    Returns:
        Matriz ortonormal `(3, 3)`.
    """
    a = np.radians(azimuth_deg)
    major = unit_vector(azimuth_deg, dip_deg)
    minor0 = np.array([np.cos(a), -np.sin(a), 0.0])
    third0 = np.cross(major, minor0)
    r = np.radians(rake_deg)
    minor = np.cos(r) * minor0 + np.sin(r) * third0
    third = -np.sin(r) * minor0 + np.cos(r) * third0
    return np.vstack([major, minor, third])


@lru_cache(maxsize=256)
def _fixed_axes(azimuth_deg: float, dip_deg: float, rake_deg: float) -> FloatArray:
    """`rotation_axes` en caché y de solo lectura: el ajuste la pide miles de veces iguales."""
    axes = rotation_axes(azimuth_deg, dip_deg, rake_deg)
    axes.setflags(write=False)
    return axes


@dataclass(frozen=True)
class Pairs:
    """Pares de datos a menos de una distancia.

    Attributes:
        i: índice del primer dato de cada par.
        j: índice del segundo dato.
        h: vector de separación `x_j − x_i` `(n, 3)` (m).
        distance: largo de `h` (m).
    """

    i: IntArray
    j: IntArray
    h: FloatArray
    distance: FloatArray


def find_pairs(points: FloatArray, max_lag_m: float) -> Pairs:
    """Pares de puntos a menos de `max_lag_m` (cada par una vez).

    Args:
        points: coordenadas `(n, 3)` (m).
        max_lag_m: distancia máxima (m).

    Returns:
        Pares con su vector y distancia.
    """
    from scipy.spatial import KDTree

    found = KDTree(points).query_pairs(max_lag_m, output_type="ndarray")
    i = found[:, 0].astype(np.int64)
    j = found[:, 1].astype(np.int64)
    h = points[j] - points[i]
    return Pairs(i, j, h, np.linalg.norm(h, axis=1))


@dataclass(frozen=True)
class Direction:
    """Dirección de un variograma experimental, con sus tolerancias (al estilo GSLIB).

    Attributes:
        name: rótulo (p. ej. `mayor`).
        azimuth_deg: azimut (°).
        dip_deg: inclinación (°, negativa hacia abajo).
        tolerance_deg: tolerancia angular a cada lado (°).
        bandwidth_horizontal_m: desvío máximo horizontal respecto de la dirección (m).
        bandwidth_vertical_m: desvío máximo vertical respecto de la dirección (m).
    """

    name: str
    azimuth_deg: float
    dip_deg: float
    tolerance_deg: float
    bandwidth_horizontal_m: float
    bandwidth_vertical_m: float


def direction_mask(pairs: Pairs, direction: Direction) -> NDArray[np.bool_]:
    """Pares que caen en una dirección (en cualquiera de los dos sentidos).

    Un par entra si el ángulo entre `h` y la dirección no supera la tolerancia y su desvío
    perpendicular, medido sobre el eje menor (horizontal) y el tercero (vertical) de la
    dirección, no supera los anchos de banda.

    Args:
        pairs: salida de `find_pairs`.
        direction: dirección y tolerancias.

    Returns:
        Máscara booleana por par.
    """
    axes = rotation_axes(direction.azimuth_deg, direction.dip_deg)
    along = pairs.h @ axes[0]
    cos_angle = np.abs(along) / np.maximum(pairs.distance, 1e-12)
    within_angle = cos_angle >= np.cos(np.radians(direction.tolerance_deg)) - 1e-12
    side = np.abs(pairs.h @ axes[1])
    up = np.abs(pairs.h @ axes[2])
    mask: NDArray[np.bool_] = (
        within_angle
        & (side <= direction.bandwidth_horizontal_m)
        & (up <= direction.bandwidth_vertical_m)
        & (pairs.distance > 0)
    )
    return mask


def experimental_variogram(
    values: FloatArray,
    pairs: Pairs,
    lag_m: float,
    max_lag_m: float,
    mask: NDArray[np.bool_] | None = None,
    centered: bool = False,
) -> pd.DataFrame:
    """Semivariograma experimental de Matheron por clases de distancia.

    Args:
        values: dato de cada punto (sin NaN).
        pairs: pares (`find_pairs`).
        lag_m: ancho de clase (m).
        max_lag_m: distancia máxima (m); las clases son `[k·lag, (k+1)·lag)`.
        mask: pares a usar (`direction_mask`); `None` = todos (omnidireccional).
        centered: clases centradas en `k·lag` (`[k·lag − lag/2, k·lag + lag/2)`, como GSLIB);
            sirve cuando las distancias caen justo en múltiplos de `lag` (muestras regulares).

    Returns:
        Una fila por clase (`EXPERIMENTAL_COLUMNS`): índice, centro (m), distancia media (m),
        γ (unidad de los datos al cuadrado; NaN sin pares) y número de pares.
    """
    n_lags = round(max_lag_m / lag_m)
    shift = 0.5 if centered else 0.0
    # Los pares de distancia 0 (puntos coincidentes) no son una separación: no entran.
    keep = (pairs.distance < max_lag_m - shift * lag_m) & (pairs.distance > 0)
    if mask is not None:
        keep &= mask
    distance = pairs.distance[keep]
    sq = (values[pairs.j[keep]] - values[pairs.i[keep]]) ** 2
    lag = np.minimum((distance / lag_m + shift).astype(np.int64), n_lags - 1)
    count = np.bincount(lag, minlength=n_lags)
    total = np.bincount(lag, weights=sq, minlength=n_lags)
    dist_sum = np.bincount(lag, weights=distance, minlength=n_lags)
    with np.errstate(invalid="ignore", divide="ignore"):
        gamma = np.where(count > 0, total / (2 * count), np.nan)
        mean_distance = np.where(count > 0, dist_sum / count, np.nan)
    return pd.DataFrame(
        {
            "lag": np.arange(n_lags),
            "lag_center_m": (np.arange(n_lags) + 0.5 - shift) * lag_m,
            "mean_distance_m": mean_distance,
            "gamma": gamma,
            "n_pairs": count.astype(np.int64),
        }
    )


def downhole_variogram(
    holes: NDArray[np.str_],
    depths: FloatArray,
    values: FloatArray,
    lag_m: float,
    max_lag_m: float,
) -> pd.DataFrame:
    """Variograma a lo largo del sondaje: solo pares del mismo sondaje, distancia en profundidad.

    Args:
        holes: sondaje de cada dato.
        depths: profundidad del punto medio de cada dato (m).
        values: dato (sin NaN).
        lag_m: ancho de clase (m).
        max_lag_m: distancia máxima (m).

    Returns:
        Igual que `experimental_variogram`, con clases centradas en `k·lag`.
    """
    _, code = np.unique(holes, return_inverse=True)
    # Cada sondaje en su propio tramo de una recta: los de sondajes distintos quedan lejos.
    offset = code * (depths.max(initial=0.0) + 10 * max_lag_m + 1.0)
    line = np.column_stack([depths + offset, np.zeros(len(depths)), np.zeros(len(depths))])
    # Muestras regulares: clases centradas, así los vecinos a un compósito no se reparten
    # entre dos clases.
    return experimental_variogram(
        values, find_pairs(line, max_lag_m), lag_m, max_lag_m, centered=True
    )


def plane_map(
    values: FloatArray,
    pairs: Pairs,
    plane: tuple[FloatArray, FloatArray],
    cell_m: float,
    max_lag_m: float,
    tolerance_deg: float,
) -> pd.DataFrame:
    """Mapa de variograma en un plano: γ por celda del vector de separación.

    Solo entran los pares casi paralelos al plano. Cada par se cuenta en `h` y en `−h`, así que el
    mapa es simétrico.

    Args:
        values: dato de cada punto (sin NaN).
        pairs: pares (`find_pairs`).
        plane: dos vectores unitarios y perpendiculares que generan el plano.
        cell_m: lado de la celda (m).
        max_lag_m: medio lado del mapa (m).
        tolerance_deg: ángulo máximo entre el vector de separación y el plano (°).

    Returns:
        `hu_m`, `hv_m` (centro de celda según cada vector, m), `gamma` y `n_pairs`, solo celdas con
        pares.
    """
    u, v = pairs.h @ plane[0], pairs.h @ plane[1]
    away = np.abs(pairs.h @ np.cross(plane[0], plane[1]))
    near = away <= np.tan(np.radians(tolerance_deg)) * np.hypot(u, v)
    keep = near & (np.abs(u) < max_lag_m) & (np.abs(v) < max_lag_m)
    hu, hv = (np.concatenate([part[keep], -part[keep]]) for part in (u, v))
    sq = np.tile((values[pairs.j[keep]] - values[pairs.i[keep]]) ** 2, 2)
    n_side = int(np.ceil(max_lag_m / cell_m))
    iu = np.floor(hu / cell_m).astype(np.int64) + n_side
    iv = np.floor(hv / cell_m).astype(np.int64) + n_side
    width = 2 * n_side
    cell = iu * width + iv
    count = np.bincount(cell, minlength=width * width)
    total = np.bincount(cell, weights=sq, minlength=width * width)
    used = np.flatnonzero(count)
    centre = (np.arange(width) - n_side + 0.5) * cell_m
    return pd.DataFrame(
        {
            "hu_m": centre[used // width],
            "hv_m": centre[used % width],
            "gamma": total[used] / (2 * count[used]),
            "n_pairs": count[used].astype(np.int64),
        }
    )


def variogram_map(
    values: FloatArray, pairs: Pairs, cell_m: float, max_lag_m: float, dip_tolerance_deg: float
) -> pd.DataFrame:
    """Mapa de variograma horizontal.

    Args:
        values: dato de cada punto (sin NaN).
        pairs: pares (`find_pairs`).
        cell_m: lado de la celda (m).
        max_lag_m: medio lado del mapa (m).
        dip_tolerance_deg: inclinación máxima del vector de separación (°).

    Returns:
        `hx_m`, `hy_m` (centro de celda, m), `gamma` y `n_pairs`, solo celdas con pares.
    """
    east, north = np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0])
    found = plane_map(values, pairs, (east, north), cell_m, max_lag_m, dip_tolerance_deg)
    return found.rename(columns={"hu_m": "hx_m", "hv_m": "hy_m"})


@dataclass(frozen=True)
class Structure:
    """Estructura esférica anisótropa.

    Attributes:
        sill: meseta parcial (unidad de los datos al cuadrado).
        range_major_m: alcance en el eje mayor (m).
        range_minor_m: alcance en el eje menor (m).
        range_vertical_m: alcance en el tercer eje (m).
    """

    sill: float
    range_major_m: float
    range_minor_m: float
    range_vertical_m: float


@dataclass(frozen=True)
class VariogramModel:
    """Modelo anidado: pepita + estructuras esféricas con una misma orientación.

    Attributes:
        nugget: efecto pepita (unidad de los datos al cuadrado).
        structures: estructuras esféricas.
        azimuth_deg: azimut del eje mayor (°).
        dip_deg: inclinación del eje mayor (°).
        rake_deg: cabeceo (°).
    """

    nugget: float
    structures: tuple[Structure, ...] = field(default_factory=tuple)
    azimuth_deg: float = 0.0
    dip_deg: float = 0.0
    rake_deg: float = 0.0

    @property
    def total_sill(self) -> float:
        """Pepita + mesetas parciales."""
        return self.nugget + sum(s.sill for s in self.structures)

    def to_dict(self) -> dict[str, object]:
        """Forma serializable (JSON) del modelo."""
        return {
            "nugget": self.nugget,
            "azimuth_deg": self.azimuth_deg,
            "dip_deg": self.dip_deg,
            "rake_deg": self.rake_deg,
            "structures": [
                {
                    "type": "spherical",
                    "sill": s.sill,
                    "range_major_m": s.range_major_m,
                    "range_minor_m": s.range_minor_m,
                    "range_vertical_m": s.range_vertical_m,
                }
                for s in self.structures
            ],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "VariogramModel":
        """Reconstruye un modelo de `to_dict` (p. ej. leído de JSON).

        Args:
            data: diccionario de `to_dict`.

        Returns:
            El modelo.
        """
        structures = tuple(
            Structure(
                float(s["sill"]),
                float(s["range_major_m"]),
                float(s["range_minor_m"]),
                float(s["range_vertical_m"]),
            )
            for s in data["structures"]
        )
        return cls(
            float(data["nugget"]),
            structures,
            float(data["azimuth_deg"]),
            float(data["dip_deg"]),
            float(data["rake_deg"]),
        )


def spherical(r: FloatArray) -> FloatArray:
    """Variograma esférico unitario en la distancia reducida `r = h / a`."""
    r = np.minimum(r, 1.0)
    return 1.5 * r - 0.5 * r**3


def variogram_value(model: VariogramModel, h: FloatArray) -> FloatArray:
    """γ del modelo en vectores de separación 3D.

    Args:
        model: modelo de variograma.
        h: vectores `(n, 3)` (m).

    Returns:
        γ en cada vector (0 en `h = 0`; la pepita se suma para `|h| > 0`).
    """
    h = np.atleast_2d(h)
    local = h @ _fixed_axes(model.azimuth_deg, model.dip_deg, model.rake_deg).T
    gamma = np.where(np.linalg.norm(h, axis=1) > 1e-12, model.nugget, 0.0)
    for s in model.structures:
        scale = np.array([s.range_major_m, s.range_minor_m, s.range_vertical_m])
        r = np.linalg.norm(local / scale, axis=1)
        gamma = gamma + s.sill * spherical(r)
    return np.asarray(gamma, dtype=np.float64)


def fit_nugget(downhole: pd.DataFrame, variance: float, min_pairs: int) -> float:
    """Pepita del variograma a lo largo del sondaje: ajuste de pepita + una esférica.

    Args:
        downhole: salida de `downhole_variogram`.
        variance: varianza de los datos (cota de la meseta).
        min_pairs: pares mínimos por clase.

    Returns:
        Pepita (unidad de los datos al cuadrado), entre 0 y `variance`.
    """
    from scipy.optimize import least_squares

    used = downhole[(downhole["n_pairs"] >= min_pairs) & downhole["gamma"].notna()]
    if len(used) < 3:
        return 0.0
    h = used["mean_distance_m"].to_numpy(dtype=np.float64)
    g = used["gamma"].to_numpy(dtype=np.float64)
    w = np.sqrt(used["n_pairs"].to_numpy(dtype=np.float64))
    top = 2 * max(variance, float(g.max()), 1e-12)

    def residual(p: FloatArray) -> FloatArray:
        nugget, sill, a = p
        return np.asarray(w * (nugget + sill * spherical(h / a) - g) / top, dtype=np.float64)

    start = np.array([min(float(g[0]), 0.5 * top), 0.5 * top, float(h.max())])
    lower = [0.0, 0.0, float(h.min())]
    upper = [variance if variance > 0 else top, top, 10 * float(h.max())]
    start = np.clip(start, lower, np.array(upper) - 1e-9)
    fit = least_squares(residual, start, bounds=(lower, upper))
    return float(fit.x[0])


RANGE_LIMIT_FACTOR: Final = 1.5
"""Alcance máximo como múltiplo de la distancia máxima de los pares: más allá no hay datos."""


def useful_classes(frame: pd.DataFrame, min_pairs: int) -> int:
    """Clases de un variograma experimental con γ y al menos `min_pairs` pares."""
    return int(((frame["n_pairs"] >= min_pairs) & frame["gamma"].notna()).sum())


def fit_model(
    experimental: Mapping[str, pd.DataFrame],
    directions: Mapping[str, FloatArray],
    nugget: float,
    variance: float,
    azimuth_deg: float,
    min_pairs: int,
    lag_m: float,
    max_lag_m: float,
    n_structures: int = 2,
    sill_band: tuple[float, float] = (0.8, 1.2),
    min_classes: int = 3,
) -> VariogramModel:
    """Ajusta estructuras esféricas anisótropas a variogramas en tres direcciones principales.

    Mínimos cuadrados ponderados con pesos de Cressie (`√N(h) / γ_modelo(h)`), con la pepita
    fija y la **meseta total** dentro de `sill_band` veces la varianza (la varianza de la muestra
    no es la del dominio: el experimental puede estabilizarse algo por debajo o por encima). Por
    estructura se ajustan el alcance mayor, la razón menor / mayor (≤ 1: la dirección mayor es la
    de más continuidad) y el alcance vertical; los alcances van de `lag_m` a
    `RANGE_LIMIT_FACTOR · max_lag_m`. Si la dirección menor o la vertical tienen menos de
    `min_classes` clases útiles, su alcance no se puede ajustar: se iguala al mayor (isotropía en
    ese eje). Se prueban varios puntos de partida y se descartan las estructuras sin meseta.

    Args:
        experimental: dirección (`mayor`, `menor`, `vertical`) → variograma experimental.
        directions: dirección → vector unitario de la dirección.
        nugget: pepita fija.
        variance: varianza de los datos.
        azimuth_deg: azimut del eje mayor (°).
        min_pairs: pares mínimos por clase.
        lag_m: ancho de clase (m), alcance mínimo.
        max_lag_m: distancia máxima de los pares (m).
        n_structures: número de estructuras esféricas.
        sill_band: meseta total mínima y máxima, como múltiplos de la varianza.
        min_classes: clases útiles mínimas para ajustar el alcance de una dirección.

    Returns:
        Modelo ajustado, con las estructuras de menor a mayor alcance mayor.
    """
    from scipy.optimize import least_squares

    vectors, gammas, weights = [], [], []
    for name in ("mayor", "menor", "vertical"):
        frame = experimental[name]
        used = frame[(frame["n_pairs"] >= min_pairs) & frame["gamma"].notna()]
        distance = used["mean_distance_m"].to_numpy(dtype=np.float64)
        vectors.append(distance[:, None] * directions[name][None, :])
        gammas.append(used["gamma"].to_numpy(dtype=np.float64))
        weights.append(np.sqrt(used["n_pairs"].to_numpy(dtype=np.float64)))
    h = np.vstack(vectors)
    g = np.concatenate(gammas)
    w = np.concatenate(weights)
    tie_minor = useful_classes(experimental["menor"], min_pairs) < min_classes
    tie_vertical = useful_classes(experimental["vertical"], min_pairs) < min_classes
    nugget = min(max(nugget, 0.0), variance)
    low_sill = max(sill_band[0] * variance - nugget, 0.0)
    high_sill = max(sill_band[1] * variance - nugget, low_sill + 1e-12)
    top = RANGE_LIMIT_FACTOR * max_lag_m
    min_ratio = min(lag_m / top, 1.0)

    def model_of(p: FloatArray) -> VariogramModel:
        # Parámetros: meseta parcial total, n−1 fracciones (reparto por "ruptura de palo") y,
        # por estructura, alcance mayor, razón menor/mayor y alcance vertical.
        left, sills = p[0], []
        for k in range(n_structures - 1):
            sills.append(left * p[1 + k])
            left -= sills[-1]
        sills.append(left)
        base = n_structures
        structures = []
        for k in range(n_structures):
            major = p[base + 3 * k]
            minor = major if tie_minor else max(major * p[base + 3 * k + 1], lag_m)
            vertical = major if tie_vertical else p[base + 3 * k + 2]
            structures.append(Structure(sills[k], major, minor, vertical))
        return VariogramModel(nugget, tuple(structures), azimuth_deg)

    def residual(p: FloatArray) -> FloatArray:
        fitted = variogram_value(model_of(p), h)
        floor = 1e-3 * max(variance, 1e-12)
        return np.asarray(w * (g - fitted) / np.maximum(fitted, floor), dtype=np.float64)

    lower = [low_sill] + [0.0] * (n_structures - 1) + [lag_m, min_ratio, lag_m] * n_structures
    upper = [high_sill] + [1.0] * (n_structures - 1) + [top, 1.0, top] * n_structures

    def start(first: float, vertical: float) -> FloatArray:
        """Punto de partida: alcances crecientes por estructura, el vertical como fracción."""
        values: list[float] = [max(variance - nugget, low_sill)]
        values += [1.0 / (n_structures - k) for k in range(n_structures - 1)]
        for k in range(n_structures):
            reach = max_lag_m * (first + (1 - first) * k / max(n_structures - 1, 1))
            values += [reach, 0.7, reach * vertical]
        return np.clip(values, np.array(lower) + 1e-9, np.array(upper) - 1e-9)

    if len(g) < 3 * n_structures + n_structures:  # pocos datos para ajustar
        model = model_of(start(1 / n_structures, 0.5))
    else:
        # Varios puntos de partida: el ajuste no lineal tiene mínimos locales.
        fits = [
            least_squares(residual, start(first, vertical), bounds=(lower, upper))
            for first in (0.15, 0.5)
            for vertical in (1.0, 0.5, 0.2)
        ]
        model = model_of(min(fits, key=lambda f: float(f.cost)).x)
    kept = [s for s in model.structures if s.sill > 1e-6 * max(variance, 1e-12)]
    ordered = tuple(sorted(kept, key=lambda s: s.range_major_m))
    return VariogramModel(nugget, ordered, azimuth_deg)


HERMITE_DEGREES: Final = 80
"""Grados de Hermite de la anamorfosis. La varianza que quede fuera va a la pepita."""


def hermite_variances(values: FloatArray, degrees: int) -> FloatArray:
    """Varianza de una variable por grado de Hermite de su anamorfosis gaussiana.

    Con `Z = φ(Y)`, `Y` normal estándar y `φ` la función escalonada de los datos ordenados,
    `φ_k = E[φ(Y) He_k(Y)] / √k!` y `Var(Z) = Σ φ_k²`.

    Args:
        values: datos sin NaN (unidad de la variable).
        degrees: número de grados (1, 2, …).

    Returns:
        `φ_k²` por grado `(degrees,)` (unidad²); en total, a lo sumo la varianza de los datos.
    """
    from scipy.special import eval_hermitenorm, gammaln
    from scipy.stats import norm

    z = np.sort(np.asarray(values, dtype=np.float64))
    y = norm.ppf(np.arange(1, len(z)) / len(z))
    jumps = np.diff(z) * norm.pdf(y)
    k = np.arange(1, degrees + 1)[:, None]
    terms = eval_hermitenorm(k - 1, y[None, :]) * np.exp(-0.5 * gammaln(k + 1))
    return np.asarray((terms @ jumps) ** 2, dtype=np.float64)


def untied_correlation(values: FloatArray, correlation: FloatArray) -> FloatArray:
    """Correlación de la gaussiana de la ley, sin el ruido de desempatar al azar.

    Los normal scores con desempate aleatorio son `g(Y) + ruido`, con `g` la media de los puntajes
    de cada grupo de leyes iguales. El ruido es independiente entre datos, así que su correlación es
    `Σ g_k² ρ^k` (`hermite_variances` de `g`), menor que la `ρ` de `Y`. Se invierte esa curva.

    Args:
        values: leyes sin NaN (unidad de la ley), con sus empates.
        correlation: correlación de los normal scores desempatados (0–1).

    Returns:
        `ρ` (0–1), del mismo tamaño que `correlation`; 1 si supera lo que los empates permiten.
    """
    from scipy.stats import norm

    _, group = np.unique(np.sort(values), return_inverse=True)
    scores = norm.ppf((np.arange(1, len(values) + 1) - 0.5) / len(values))
    means = np.bincount(group, weights=scores) / np.bincount(group)
    parts = hermite_variances(means[group], HERMITE_DEGREES)
    rho = np.linspace(0.0, 1.0, 2001)
    seen = (rho[:, None] ** np.arange(1, HERMITE_DEGREES + 1)) @ parts
    return np.asarray(np.interp(correlation, seen, rho), dtype=np.float64)


def grade_model(
    values: FloatArray, scores: VariogramModel, lag_m: float, max_lag_m: float
) -> VariogramModel:
    """Variograma de la ley deducido del de sus normal scores (modelo bigaussiano, ADR-039).

    `γ(h) = Var(Z) − Σ φ_k² ρ(h)^k`, con `ρ` el correlograma de los normal scores (sin el ruido del
    desempate, `untied_correlation`) y `φ_k²` de `hermite_variances`. La curva se expresa con las
    mismas estructuras (dirección y alcances) y mesetas de mínimos cuadrados no negativos, con error
    relativo, en las tres direcciones principales. La meseta total es la varianza de los datos.

    Args:
        values: leyes sin NaN (unidad de la ley).
        scores: modelo de los normal scores.
        lag_m: paso de las distancias en que se comparan las curvas (m).
        max_lag_m: distancia máxima de la variografía (m); se compara hasta
            `RANGE_LIMIT_FACTOR` veces ella, el tope de los alcances.

    Returns:
        Modelo de la ley (unidad²), sin las estructuras que quedan en 0.
    """
    from scipy.optimize import nnls

    variance = float(np.var(values))
    if variance <= 0 or not scores.structures:
        return replace(scores, nugget=variance, structures=())
    distances = np.arange(lag_m / 2, RANGE_LIMIT_FACTOR * max_lag_m, lag_m)
    axes = _fixed_axes(scores.azimuth_deg, scores.dip_deg, scores.rake_deg)
    h = np.vstack([distances[:, None] * axis for axis in axes])
    seen = np.clip(1 - variogram_value(scores, h) / scores.total_sill, 0.0, 1.0)
    rho = untied_correlation(values, seen)
    parts = hermite_variances(values, HERMITE_DEGREES)
    gamma = variance - (rho[:, None] ** np.arange(1, HERMITE_DEGREES + 1)) @ parts
    shapes = [np.ones(len(h))]
    shapes += [
        variogram_value(replace(scores, nugget=0.0, structures=(replace(s, sill=1.0),)), h)
        for s in scores.structures
    ]
    design = np.column_stack(shapes) / gamma[:, None]
    sills = nnls(design, np.ones(len(h)))[0]
    sills *= variance / sills.sum()
    kept = zip(scores.structures, sills[1:], strict=True)
    return replace(
        scores,
        nugget=float(sills[0]),
        structures=tuple(replace(s, sill=float(c)) for s, c in kept if c > 0),
    )


def select_major_azimuth(
    values: FloatArray,
    pairs: Pairs,
    azimuths: Sequence[float],
    template: Direction,
    lag_m: float,
    selection_max_lag_m: float,
    min_pairs: int,
) -> tuple[float, pd.DataFrame]:
    """Azimut de mayor continuidad: el de menor γ medio en las primeras clases.

    Args:
        values: dato de cada punto.
        pairs: pares.
        azimuths: azimuts a probar (°, 0–180).
        template: dirección horizontal con las tolerancias (se le cambia el azimut).
        lag_m: ancho de clase (m).
        selection_max_lag_m: distancia máxima de las clases que se promedian (m).
        min_pairs: pares mínimos por clase.

    Returns:
        `(azimut, puntajes)`; los puntajes tienen `azimuth_deg`, `mean_gamma` y `n_pairs`.
    """
    rows = []
    for azimuth in azimuths:
        direction = Direction(
            template.name,
            azimuth,
            0.0,
            template.tolerance_deg,
            template.bandwidth_horizontal_m,
            template.bandwidth_vertical_m,
        )
        frame = experimental_variogram(
            values, pairs, lag_m, selection_max_lag_m, direction_mask(pairs, direction)
        )
        used = frame[frame["n_pairs"] >= min_pairs]
        mean_gamma = float(used["gamma"].mean()) if len(used) else np.nan
        rows.append((float(azimuth), mean_gamma, int(frame["n_pairs"].sum())))
    scores = pd.DataFrame(rows, columns=["azimuth_deg", "mean_gamma", "n_pairs"])
    valid = scores.dropna(subset=["mean_gamma"])
    azimuths_ok = valid["azimuth_deg"].to_numpy(dtype=np.float64)
    gammas_ok = valid["mean_gamma"].to_numpy(dtype=np.float64)
    best = float(azimuths_ok[np.argmin(gammas_ok)]) if len(valid) else 0.0
    return best, scores
