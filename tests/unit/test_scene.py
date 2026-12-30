"""Escena 3D de la portada (tarea 9.2): capas en metros desde un origen y cifras del recorrido."""

from collections.abc import Mapping

import numpy as np
import pandas as pd
import pytest

from minetwin.serving.queries import NotFoundError
from minetwin.serving.scene import TABLES, Scene, build_scene


def scene_tables() -> dict[tuple[str, str], pd.DataFrame]:
    """Tablas mínimas: una superficie de 3 × 2, dos sondajes adentro y uno lejos."""
    ends = {"x1": 1000.0, "y1": 2000.0, "z1": 1900.0}
    segment = {"x0": 1000.0, "y0": 2000.0, "z0": 1950.0, **ends}
    segments = pd.DataFrame(
        [
            {"hole_id": "A", "au_gpt": 2.5, "au_below_dl": False, **segment},
            {"hole_id": "A", "au_gpt": 0.005, "au_below_dl": True, **segment},
            {"hole_id": "B", "au_gpt": np.nan, "au_below_dl": None, **segment},
            {"hole_id": "SOSPECHOSO", "au_gpt": 9.0, "au_below_dl": False, **segment},
        ]
    ).astype({"au_below_dl": "boolean"})
    collars = pd.DataFrame(
        {
            "hole_id": ["A", "B", "SOSPECHOSO"],
            "x_m": [1000.0, 1010.0, 1005.0],
            "y_m": [2000.0, 2010.0, 2000.0],
            "max_depth_m": [100.0, 50.0, 70.0],
        }
    )
    ix, iy = (a.ravel() for a in np.meshgrid(range(3), range(2), indexing="ij"))
    surface = pd.DataFrame(
        {
            "ix": ix,
            "iy": iy,
            "x": 960.0 + 40 * ix,
            "y": 1980.0 + 40 * iy,
            "terrain_m": 2010.0,
            "sgs_m": np.where(ix == 1, 1800.0, 2010.0),
        }
    )
    cells = pd.DataFrame(
        {
            # Las dos últimas: sin clasificar, y sobre el terreno.
            "x": [1000.0, 1020.0, 1000.0, 1000.0],
            "y": 2000.0,
            "z": [1900.0, 1900.0, 1900.0, 2050.0],
            "domain": ["BX", "MB", "BX", "BX"],
            "ok": [0.5, 0.49, 0.9, 0.9],
            "category": ["Inferido", "Inferido", "Sin clasificar", "Inferido"],
            "sgs_p10": 0.1,
            "sgs_p50": 0.4,
            "sgs_p90": 0.8,
            "sgs_prob": 0.3,
        }
    )
    resources = pd.DataFrame(
        {
            "domain": ["TOTAL", "TOTAL", "BX", "TOTAL"],
            "category": ["Clasificado", "Clasificado", "Clasificado", "Inferido"],
            "cutoff_gpt": [0.5, 0.6, 0.5, 0.5],
            "ounces_p10": [1e6, 0.0, 0.0, 0.0],
            "ounces_p50": [2e6, 0.0, 0.0, 1.8e6],
            "ounces_p90": [3e6, 0.0, 0.0, 0.0],
        }
    )
    plan = pd.DataFrame(
        {
            "scenario": ["ok", "sgs"],
            "ore_t": [0.0, 38e6],
            "au_gpt": [0.0, 1.6],
            "strip_ratio": [0.0, 11.0],
            "operating_years": [0.0, 10.0],
        }
    )
    return {
        ("viewer", "segments"): segments,
        ("viewer", "collars"): collars,
        ("plan", "surface"): surface.sample(frac=1, random_state=1),
        ("plan", "summary"): plan,
        ("plan", "surface_years"): pd.DataFrame(
            {
                "ix": [1, 1, 2, 2],
                "iy": [0, 0, 1, 1],
                "year": [2, 3, 2, 3],
                "floor_m": [1990.0, 1900.0, 2010.0, 1950.0],
            }
        ),
        ("estimation", "cells"): cells,
        ("estimation", "composites"): pd.DataFrame({"hole_id": ["A", "A", "B", "FUERA"]}),
        ("solids", "vertices"): pd.DataFrame(
            {"x": [1000.0, 1010, 1000, 0], "y": 2000.0, "z": 2000.0, "domain": [*"XXXY"]}
        ),
        ("solids", "faces"): pd.DataFrame({"a": [0], "b": [1], "c": [2], "domain": ["X"]}),
        ("domains", "domain_grade_stats"): pd.DataFrame(
            {
                "level": ["estimación", "litológico"],
                "estimation_domain": ["BX", "BX"],
                "mean_gpt": [1.59, 0.0],
            }
        ),
        ("resources", "summary"): resources,
    }


def scene(changes: Mapping[tuple[str, str], pd.DataFrame] | None = None) -> Scene:
    return build_scene({**scene_tables(), **(changes or {})}, 0.5)


def floats(found: Scene, name: str) -> np.ndarray:
    layer = found.layers[name]
    return np.frombuffer(layer.content, dtype="<f4").reshape(layer.rows, -1)


def test_the_tables_are_the_declared_ones() -> None:
    assert set(scene_tables()) == set(TABLES)


def test_coordinates_are_metres_from_the_origin() -> None:
    found = scene()
    assert found.origin == (1000.0, 2000.0, 2000.0)
    assert found.bounds == ((-40.0, 40.0), (-20.0, 20.0), (-200.0, 10.0))
    row = floats(found, "segments")[0]
    np.testing.assert_allclose(row, [0, 0, -50, 0, 0, -100, 2.5])


def test_the_pit_of_each_year_follows_the_nodes_of_the_surface() -> None:
    found = scene()
    assert found.facts["pit_years"] == [2, 3]
    years = floats(found, "pit_years")
    assert len(years) == found.layers["surface"].rows
    terrain = floats(found, "surface")[:, 2]
    # Nodos por columna y fila: (1, 0) es el tercero y (2, 1), el último. Los demás no se excavan.
    np.testing.assert_allclose(years[2], [-10, -100])
    np.testing.assert_allclose(years[5], [10, -50])
    np.testing.assert_allclose(years[[0, 1, 3, 4]], np.repeat(terrain[[0, 1, 3, 4], None], 2, 1))


def test_only_the_holes_of_the_estimate_are_drawn_but_all_are_counted() -> None:
    found = scene()
    assert found.layers["segments"].rows == 3
    assert found.facts["holes"] == 3
    assert found.facts["holes_used"] == found.facts["holes_shown"] == 2
    assert found.facts["metres"] == 220.0


def test_below_detection_is_zero_and_a_missing_grade_is_negative() -> None:
    assert floats(scene(), "segments")[:, 6].tolist() == [2.5, 0.0, -1.0]


def test_cells_are_classified_below_the_terrain_and_reach_the_cutoff() -> None:
    np.testing.assert_allclose(floats(scene(), "cells"), [[0, 0, -100, 0.5]])


def test_the_model_keeps_every_cell_below_the_terrain_with_its_code() -> None:
    found = scene()
    assert found.domains == ("BX", "MB")
    rows = floats(found, "model")
    assert len(rows) == 3
    np.testing.assert_allclose(rows[1], [20, 0, -100, 1, 0.49, 0.1, 0.4, 0.8, 0.3, 1], rtol=1e-6)
    assert rows[:, 9].tolist() == [1, 1, 0]


def test_the_surface_is_ordered_by_column_and_row() -> None:
    found = scene()
    assert found.grid == (3, 2)
    values = floats(found, "surface")
    np.testing.assert_allclose(values[:, 0], [-40, -40, 0, 0, 40, 40])
    np.testing.assert_allclose(values[:, 3], [10, 10, -200, -200, 10, 10])


def test_an_incomplete_surface_is_rejected() -> None:
    surface = scene_tables()[("plan", "surface")]
    with pytest.raises(ValueError, match="superficie"):
        scene({("plan", "surface"): surface.iloc[1:]})


def test_each_solid_has_its_vertices_and_faces() -> None:
    found = scene()
    assert found.solids == ("X",)
    np.testing.assert_allclose(floats(found, "solid_X")[1], [10, 0, 0])
    faces = np.frombuffer(found.layers["solid_X_faces"].content, dtype="<u4")
    assert faces.tolist() == [0, 1, 2]


def test_the_box_holds_everything_that_is_drawn() -> None:
    vertices = scene_tables()[("solids", "vertices")].assign(z=2075.0)
    (_, _, z) = scene({("solids", "vertices"): vertices}).bounds
    assert z == (-200.0, 75.0)


def test_missing_resources_or_plan_are_explained() -> None:
    plan = scene_tables()[("plan", "summary")]
    with pytest.raises(NotFoundError, match=r"0\.5 g/t"):
        scene({("plan", "summary"): plan[plan["scenario"] == "ok"]})


def test_the_facts_come_from_the_tables() -> None:
    facts = scene().facts
    assert facts["grade_gpt"] == {"BX": 1.59}
    assert facts["ounces"] == {"p10": 1e6, "p50": 2e6, "p90": 3e6}
    assert facts["cutoff_gpt"] == 0.5
    assert facts["inferred_share"] == pytest.approx(0.9)
    assert facts["plan"] == {
        "ore_t": 38e6,
        "au_gpt": 1.6,
        "strip_ratio": 11.0,
        "operating_years": 10.0,
    }


def test_the_version_follows_the_content() -> None:
    cells = scene_tables()[("estimation", "cells")]
    first, other = scene(), scene({("estimation", "cells"): cells.assign(ok=0.7)})
    assert first.layers["cells"].version == scene().layers["cells"].version
    assert first.layers["cells"].version != other.layers["cells"].version
    assert first.layers["surface"].version == other.layers["surface"].version
