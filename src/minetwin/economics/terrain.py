"""Terreno interpolado desde los collares (tarea 6.2).

El dataset no trae topografía. Los collares de una misma plataforma se promedian y la cota se
interpola con un núcleo lineal, que no inventa cerros entre puntos. Fuera del rango de cotas de los
collares no hay información: la superficie se recorta a ese rango.

Los sondajes agregan una cota mínima: donde hay un testigo hay roca, así que el terreno no puede
pasar por debajo (`raise_over_samples`). En una ladera, los collares solos no alcanzan a verlo.
"""

from dataclasses import dataclass, field, replace

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class Terrain:
    """Superficie del terreno.

    Attributes:
        pads: plataformas `(x, y, z)` (m, m, msnm), una por grupo de collares cercanos.
        contacts: muestras `(x, y, z)` que obligan a subir la superficie: pasa por ellas.
        shift_m: desplazamiento vertical de toda la superficie (m), para la sensibilidad.
    """

    pads: FloatArray
    contacts: FloatArray = field(default_factory=lambda: np.zeros((0, 3)))
    shift_m: float = 0.0

    @property
    def controls(self) -> FloatArray:
        """Puntos por los que pasa la superficie, antes de desplazarla (m, m, msnm)."""
        return np.concatenate([self.pads, self.contacts])

    @property
    def top(self) -> float:
        """Cota máxima posible de la superficie (msnm)."""
        return float(self.controls[:, 2].max()) + self.shift_m

    def elevation(self, xy: FloatArray) -> FloatArray:
        """Cota del terreno.

        Args:
            xy: puntos `(n, 2)` en planta (m).

        Returns:
            Cota (msnm).
        """
        return _interpolate(self.controls, xy) + self.shift_m


def _interpolate(pads: FloatArray, xy: FloatArray) -> FloatArray:
    from scipy.interpolate import RBFInterpolator

    z = pads[:, 2]
    if len(pads) == 1:
        return np.full(len(xy), z[0])
    surface = RBFInterpolator(pads[:, :2], z, kernel="linear", degree=0)
    # Por partes: la matriz puntos × plataformas de una grilla fina no cabe holgada en memoria.
    parts = np.array_split(xy, max(1, len(xy) // 50_000))
    out = np.concatenate([surface(part) for part in parts])
    return np.asarray(np.clip(out, z.min(), z.max()), dtype=np.float64)


def terrain_from_collars(collars: FloatArray, pad_m: float) -> Terrain:
    """Terreno a partir de los collares.

    Args:
        collars: `(x, y, z)` de cada collar (m, m, msnm).
        pad_m: collares a esta distancia o menos en planta son una plataforma (m).

    Returns:
        Terreno con una plataforma por grupo (promedio de sus collares).

    Raises:
        ValueError: si no hay collares.
    """
    from scipy.sparse import coo_array
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import KDTree

    if not len(collars):
        raise ValueError("no hay collares para interpolar el terreno")
    pairs = KDTree(collars[:, :2]).query_pairs(pad_m, output_type="ndarray")
    graph = coo_array(
        (np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(collars), len(collars))
    )
    n, label = connected_components(graph, directed=False)
    count = np.bincount(label, minlength=n)
    pads = np.column_stack(
        [np.bincount(label, weights=collars[:, a], minlength=n) / count for a in range(3)]
    )
    return Terrain(pads)


def _weights(points: FloatArray) -> FloatArray:
    """Pesos de la interpolación lineal: positivo = el punto tira la superficie hacia arriba."""
    from scipy.spatial.distance import cdist

    n = len(points)
    system = np.ones((n + 1, n + 1))
    system[:n, :n] = -cdist(points[:, :2], points[:, :2])
    system[n, n] = 0
    return np.asarray(np.linalg.solve(system, np.append(points[:, 2], 0.0))[:n], dtype=np.float64)


def raise_over_samples(
    terrain: Terrain, samples: FloatArray, spacing_m: float, max_rounds: int = 200
) -> Terrain:
    """Sube el terreno donde pasa bajo alguna muestra de sondaje.

    Es la superficie más suave que pasa por las plataformas y no deja ninguna muestra arriba. En ese
    óptimo, que es único, todo contacto empuja hacia arriba: el que tira hacia abajo sobra. En cada
    vuelta se agrega la muestra que más sobresale en cada celda en planta y se sueltan los contactos
    que sobran.

    No es el terreno verdadero ni el más bajo posible: entre muestras puede estar más arriba.

    Args:
        terrain: terreno de `terrain_from_collars`.
        samples: `(x, y, z)` de las muestras (m, m, msnm).
        spacing_m: lado de la celda en planta y tolerancia vertical de un vigésimo de ella (m).
        max_rounds: vueltas como máximo.

    Returns:
        Terreno con los contactos necesarios.

    Raises:
        ValueError: si no converge en `max_rounds`.
    """
    n = len(terrain.pads)
    for _ in range(max_rounds):
        excess = samples[:, 2] - terrain.elevation(samples[:, :2])
        above = np.flatnonzero(excess > spacing_m / 20)
        if not len(above):
            return terrain
        order = above[np.argsort(-excess[above])]
        cells = np.floor(samples[order, :2] / spacing_m).astype(np.int64)
        _, first = np.unique(cells, axis=0, return_index=True)
        contacts = np.concatenate([terrain.contacts, samples[order[first]]])
        while (needed := _weights(np.concatenate([terrain.pads, contacts]))[n:] > 0).sum() < len(
            contacts
        ):
            contacts = contacts[needed]
        terrain = replace(terrain, contacts=contacts)
    raise ValueError("el terreno no converge sobre las muestras de sondaje")


def pad_conflicts(terrain: Terrain, distance_m: float) -> FloatArray:
    """Plataformas con roca cortada mucho más arriba y casi encima: los datos se contradicen.

    Args:
        terrain: salida de `raise_over_samples`.
        distance_m: distancia en planta (m); también es el desnivel desde el que se cuenta.

    Returns:
        Desnivel máximo (m) de cada plataforma con contactos a menos de `distance_m` en planta y
        más de `distance_m` sobre ella. Un terreno real tendría ahí un escarpe de más de 45°.
    """
    from scipy.spatial.distance import cdist

    near = cdist(terrain.pads[:, :2], terrain.contacts[:, :2]) < distance_m
    rise = np.where(near, terrain.contacts[:, 2] - terrain.pads[:, 2][:, None], 0.0)
    highest = rise.max(axis=1, initial=0.0)
    return np.asarray(highest[highest > distance_m], dtype=np.float64)


def terrain_errors(terrain: Terrain) -> FloatArray:
    """Error al predecir cada plataforma con las demás.

    Args:
        terrain: terreno con dos plataformas o más.

    Returns:
        Cota predicha menos cota real de cada plataforma (m).
    """
    pads = terrain.pads
    return np.array(
        [
            _interpolate(np.delete(pads, k, axis=0), pads[k : k + 1, :2])[0] - pads[k, 2]
            for k in range(len(pads))
        ]
    )
