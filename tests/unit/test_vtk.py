"""Pruebas del export VTK legacy (`minetwin.io.vtk`)."""

from pathlib import Path

import numpy as np
import pytest

from minetwin.io.vtk import TriangleMesh, read_vtk_polydata, write_vtk_polydata


def tetrahedron() -> TriangleMesh:
    vertices = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    faces = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
    return TriangleMesh(vertices, faces)


def test_roundtrip_keeps_vertices_and_faces(tmp_path: Path) -> None:
    offset = np.array([6_713_000.123456, 2_535_000.5, 1_980.25])
    mesh = TriangleMesh(tetrahedron().vertices + offset, tetrahedron().faces)
    path = tmp_path / "BX.vtk"
    write_vtk_polydata(mesh, path, "BX")
    back = read_vtk_polydata(path)
    np.testing.assert_allclose(back.vertices, mesh.vertices, atol=1e-6)
    np.testing.assert_array_equal(back.faces, mesh.faces)


def test_file_is_legacy_ascii_polydata(tmp_path: Path) -> None:
    path = tmp_path / "solid.vtk"
    write_vtk_polydata(tetrahedron(), path, "sólido BX\nsegunda línea")
    lines = path.read_text(encoding="ascii").splitlines()
    assert lines[0] == "# vtk DataFile Version 3.0"
    assert lines[1] == "s?lido BX segunda l?nea"
    assert lines[2:5] == ["ASCII", "DATASET POLYDATA", "POINTS 4 double"]
    assert "POLYGONS 4 16" in lines
    assert "3 0 2 1" in lines


def test_empty_mesh_roundtrips(tmp_path: Path) -> None:
    empty = TriangleMesh(np.empty((0, 3)), np.empty((0, 3), dtype=np.int64))
    path = tmp_path / "empty.vtk"
    write_vtk_polydata(empty, path, "vacío")
    back = read_vtk_polydata(path)
    assert (back.n_vertices, back.n_faces) == (0, 0)


def test_mesh_rejects_faces_out_of_range() -> None:
    with pytest.raises(ValueError, match="índices"):
        TriangleMesh(np.zeros((3, 3)), np.array([[0, 1, 3]]))


def test_mesh_rejects_bad_shapes() -> None:
    with pytest.raises(ValueError, match="vértices"):
        TriangleMesh(np.zeros((3, 2)), np.array([[0, 1, 2]]))
    with pytest.raises(ValueError, match="triángulos"):
        TriangleMesh(np.zeros((3, 3)), np.array([[0, 1]]))


def test_mesh_volume_and_area_of_unit_cube_corner() -> None:
    mesh = tetrahedron()
    assert mesh.volume() == pytest.approx(1 / 6)
    assert mesh.area() == pytest.approx(1.5 + np.sqrt(3) / 2)


@pytest.mark.parametrize(
    "text",
    [
        "no es vtk\n",
        "# vtk DataFile Version 3.0\nt\nBINARY\nDATASET POLYDATA\nPOINTS 0 double\n",
        "# vtk DataFile Version 3.0\nt\nASCII\nDATASET POLYDATA\nVERTICES 0 0\n",
        "# vtk DataFile Version 3.0\nt\nASCII\nDATASET POLYDATA\nPOINTS 3 double\n"
        "0 0 0 1 0 0 0 1 0\nPOLYGONS 1 4\n4 0 1 2\n",
        "# vtk DataFile Version 3.0\nt\nASCII\nDATASET POLYDATA\nPOINTS 3 double\n0 0 0\n",
        "# vtk DataFile Version 3.0\nt\nASCII\nDATASET POLYDATA\nPOINTS 3 double\n"
        "0 0 0 1 0 0 0 1 0\nPOLYGONS 1 5\n4 0 1 2 2\n",
    ],
)
def test_reader_rejects_unsupported_files(tmp_path: Path, text: str) -> None:
    path = tmp_path / "bad.vtk"
    path.write_text(text, encoding="ascii")
    with pytest.raises(ValueError, match="VTK"):
        read_vtk_polydata(path)
