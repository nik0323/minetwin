"""Mallas de triángulos y su export a VTK legacy ASCII (`POLYDATA`), tarea 3.2.

El formato legacy de VTK lo leen ParaView, PyVista y Leapfrog. Se escribe a mano (ADR-027): son
pocas líneas y evita depender de PyVista/VTK. El lector solo acepta lo que escribe este módulo
(ASCII, `POINTS` y `POLYGONS` de triángulos); sirve para la prueba de ida y vuelta y para la web.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
from numpy.typing import NDArray

_HEADER: Final = "# vtk DataFile Version 3.0"


@dataclass(frozen=True)
class TriangleMesh:
    """Malla de triángulos.

    Attributes:
        vertices: coordenadas `(n, 3)` en m (x, y) y msnm (z).
        faces: índices de vértices `(m, 3)`, con orientación consistente (normal hacia afuera).
    """

    vertices: NDArray[np.float64]
    faces: NDArray[np.int64]

    def __post_init__(self) -> None:
        """Normaliza tipos y valida formas e índices."""
        vertices = np.asarray(self.vertices, dtype=np.float64)
        faces = np.asarray(self.faces, dtype=np.int64)
        if vertices.ndim != 2 or vertices.shape[1] != 3:
            raise ValueError(f"los vértices deben ser (n, 3), no {vertices.shape}")
        if faces.ndim != 2 or faces.shape[1] != 3:
            raise ValueError(f"los triángulos deben ser (m, 3), no {faces.shape}")
        if faces.size and (faces.min() < 0 or faces.max() >= len(vertices)):
            raise ValueError("hay índices de triángulos fuera del rango de vértices")
        object.__setattr__(self, "vertices", vertices)
        object.__setattr__(self, "faces", faces)

    @property
    def n_vertices(self) -> int:
        """Número de vértices."""
        return len(self.vertices)

    @property
    def n_faces(self) -> int:
        """Número de triángulos."""
        return len(self.faces)

    def area(self) -> float:
        """Área total de la superficie (m²)."""
        a, b, c = (self.vertices[self.faces[:, k]] for k in range(3))
        return float(0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1).sum())

    def volume(self) -> float:
        """Volumen encerrado (m³) por el teorema de la divergencia; exige una malla cerrada.

        Es positivo si las normales apuntan hacia afuera.
        """
        a, b, c = (self.vertices[self.faces[:, k]] for k in range(3))
        return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def write_vtk_polydata(mesh: TriangleMesh, path: Path, title: str) -> None:
    """Escribe la malla como VTK legacy ASCII `POLYDATA`.

    Args:
        mesh: malla de triángulos (m, msnm).
        path: archivo de salida (`.vtk`); se crea su carpeta si no existe.
        title: título del archivo (se deja en una línea ASCII de hasta 256 caracteres).
    """
    clean = " ".join(title.split()).encode("ascii", "replace").decode("ascii")[:256]
    lines = [
        _HEADER,
        clean or "minetwin",
        "ASCII",
        "DATASET POLYDATA",
        f"POINTS {mesh.n_vertices} double",
        *(f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in mesh.vertices),
        f"POLYGONS {mesh.n_faces} {4 * mesh.n_faces}",
        *(f"3 {a} {b} {c}" for a, b, c in mesh.faces),
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
    tmp.replace(path)


def _bad(reason: str) -> ValueError:
    return ValueError(f"archivo VTK no soportado: {reason}")


def read_vtk_polydata(path: Path) -> TriangleMesh:
    """Lee una malla escrita por `write_vtk_polydata`.

    Args:
        path: archivo `.vtk` legacy ASCII con `POINTS` y `POLYGONS` de triángulos.

    Returns:
        La malla.

    Raises:
        ValueError: si el archivo no tiene esa forma.
    """
    lines = path.read_text(encoding="ascii").splitlines()
    if len(lines) < 5 or lines[0] != _HEADER:
        raise _bad("falta la cabecera legacy")
    if lines[2:4] != ["ASCII", "DATASET POLYDATA"]:
        raise _bad("solo ASCII POLYDATA")
    tokens = " ".join(lines[4:]).split()
    if len(tokens) < 3 or tokens[0] != "POINTS":
        raise _bad("falta POINTS")
    n_points = int(tokens[1])
    end = 3 + 3 * n_points
    if len(tokens) < end + 3 or tokens[end] != "POLYGONS":
        raise _bad("faltan coordenadas o POLYGONS")
    vertices = np.array(tokens[3:end], dtype=np.float64).reshape(n_points, 3)
    n_faces, size = int(tokens[end + 1]), int(tokens[end + 2])
    cells = np.array(tokens[end + 3 :], dtype=np.int64)
    if size != 4 * n_faces or len(cells) != size:
        raise _bad("POLYGONS no son triángulos")
    cells = cells.reshape(n_faces, 4)
    if n_faces and not (cells[:, 0] == 3).all():
        raise _bad("POLYGONS no son triángulos")
    return TriangleMesh(vertices, cells[:, 1:])
