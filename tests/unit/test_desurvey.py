"""Pruebas del desurvey por curvatura mínima (tarea 2.1, PLAN §6 M1, §9.3).

Convención (PLAN §3.3): X = Este, Y = Norte, Z = elevación; azimut 0–360° horario desde el N;
dip en grados, negativo hacia abajo.
"""

import math

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from minetwin.drillholes.desurvey import (
    build_traces,
    desurvey_hole,
    direction_vectors,
    locate,
    minimum_curvature_offsets,
    ratio_factor,
)

COLLAR = (1000.0, 2000.0, 500.0)


def survey(rows: list[tuple[float, float, float]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["depth", "azimuth", "dip"])


# --- direcciones y factor de razón ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("azimuth", "dip", "expected"),
    [
        (0.0, -90.0, (0.0, 0.0, -1.0)),
        (123.0, -90.0, (0.0, 0.0, -1.0)),
        (90.0, 0.0, (1.0, 0.0, 0.0)),
        (0.0, -45.0, (0.0, math.sqrt(0.5), -math.sqrt(0.5))),
        (180.0, 30.0, (0.0, -math.cos(math.radians(30)), 0.5)),
    ],
)
def test_direction_vectors(
    azimuth: float, dip: float, expected: tuple[float, float, float]
) -> None:
    vector = direction_vectors(np.array([azimuth]), np.array([dip]))[0]
    np.testing.assert_allclose(vector, expected, atol=1e-12)


def test_ratio_factor() -> None:
    rf = ratio_factor(np.array([0.0, 1e-9, 0.22605, math.pi / 2]))
    assert rf[0] == 1.0
    assert rf[1] == pytest.approx(1.0, abs=1e-15)
    # Serie de Taylor: RF = 1 + β²/12 + β⁴/120 + …  (la fuente del ejemplo publicado imprime
    # RF = 1.00408 para β = 0.22605, errata: con ese RF no se obtienen sus N/E/TVD, con 1.00428 sí).
    beta = 0.22605
    assert rf[2] == pytest.approx(1 + beta**2 / 12 + beta**4 / 120, abs=1e-6)
    assert rf[3] == pytest.approx((2 / (math.pi / 2)) * math.tan(math.pi / 4))


# --- casos analíticos y ejemplo publicado --------------------------------------------------------


def test_vertical_hole() -> None:
    stations = desurvey_hole(COLLAR, survey([(0, 0, -90), (50, 0, -90), (100, 0, -90)]), 100)
    np.testing.assert_allclose(stations[["x", "y"]].to_numpy(), [[1000, 2000]] * 3)
    np.testing.assert_allclose(stations["z"], [500, 450, 400])


def test_straight_inclined_hole_matches_analytic_solution() -> None:
    stations = desurvey_hole(COLLAR, survey([(0, 45, -60)]), 200)
    end = stations.iloc[-1]
    horizontal = 200 * math.cos(math.radians(60))
    assert end["depth"] == 200
    assert end["x"] == pytest.approx(1000 + horizontal * math.sin(math.radians(45)))
    assert end["y"] == pytest.approx(2000 + horizontal * math.cos(math.radians(45)))
    assert end["z"] == pytest.approx(500 - 200 * math.sin(math.radians(60)))


def circular_arc(theta_deg: float, length: float) -> tuple[float, float]:
    """Desplazamiento (norte, abajo) de un arco circular que parte vertical y gira θ hacia el N."""
    theta = math.radians(theta_deg)
    radius = length / theta
    return radius * (1 - math.cos(theta)), radius * math.sin(theta)


def test_circular_arc_is_exact() -> None:
    # La curvatura mínima supone un arco circular entre estaciones: es exacta en este caso.
    stations = desurvey_hole(COLLAR, survey([(0, 0, -90), (100, 0, -60)]), 100)
    north, down = circular_arc(30, 100)
    end = stations.iloc[-1]
    assert end["x"] == pytest.approx(1000, abs=1e-9)
    assert end["y"] == pytest.approx(2000 + north, abs=1e-9)
    assert end["z"] == pytest.approx(500 - down, abs=1e-9)


def test_published_example() -> None:
    # Lyons, "Formulas and Calculations for Drilling, Production and Workover", 2.ª ed.:
    # MD 3500 ft (I 15°, Az 20°) → MD 3600 ft (I 25°, Az 45°) ⇒ N 27.22, E 19.45, TVD 94.01 ft.
    # Inclinación desde la vertical → dip = I − 90.
    offsets = minimum_curvature_offsets(
        np.array([3500.0, 3600.0]), np.array([20.0, 45.0]), np.array([15.0 - 90, 25.0 - 90])
    )
    east, north, up = offsets[-1]
    t1, t2 = direction_vectors(np.array([20.0, 45.0]), np.array([-75.0, -65.0]))
    assert math.acos(float(t1 @ t2)) == pytest.approx(0.22605, abs=1e-5)  # β publicado
    assert north == pytest.approx(27.22, abs=0.01)
    assert east == pytest.approx(19.45, abs=0.01)
    assert -up == pytest.approx(94.01, abs=0.01)


# --- bordes del sondaje --------------------------------------------------------------------------


def test_first_station_below_collar_extends_its_orientation_upward() -> None:
    stations = desurvey_hole(COLLAR, survey([(10, 0, -90), (20, 0, -90)]), 20)
    assert stations["depth"].tolist() == [0.0, 10.0, 20.0]
    np.testing.assert_allclose(stations["z"], [500, 490, 480])


def test_hole_is_extended_straight_to_max_depth() -> None:
    stations = desurvey_hole(COLLAR, survey([(0, 90, 0), (10, 90, 0)]), 25)
    assert stations["depth"].tolist() == [0.0, 10.0, 25.0]
    assert stations.iloc[-1]["x"] == pytest.approx(1025)
    assert stations.iloc[-1]["azimuth"] == 90.0


def test_max_depth_shallower_than_last_station_keeps_the_stations() -> None:
    stations = desurvey_hole(COLLAR, survey([(0, 0, -90), (50, 0, -90)]), 30)
    assert stations["depth"].tolist() == [0.0, 50.0]


def test_survey_order_does_not_matter() -> None:
    a = desurvey_hole(COLLAR, survey([(0, 10, -80), (50, 20, -70), (100, 30, -60)]), 100)
    b = desurvey_hole(COLLAR, survey([(100, 30, -60), (0, 10, -80), (50, 20, -70)]), 100)
    pd.testing.assert_frame_equal(a, b)


def test_reversing_direction_is_rejected() -> None:
    with pytest.raises(ValueError, match="180"):
        desurvey_hole(COLLAR, survey([(0, 0, -90), (10, 0, 90)]), 10)


def test_empty_survey_is_rejected() -> None:
    with pytest.raises(ValueError, match="survey"):
        desurvey_hole(COLLAR, survey([]), 10)


# --- locate --------------------------------------------------------------------------------------


def test_locate_at_stations_returns_the_stations() -> None:
    stations = desurvey_hole(COLLAR, survey([(0, 0, -90), (100, 0, -60)]), 100)
    located = locate(stations, np.array([0.0, 100.0]))
    np.testing.assert_allclose(located[["x", "y", "z"]], stations[["x", "y", "z"]], atol=1e-9)


def test_locate_inside_an_arc_follows_the_arc() -> None:
    stations = desurvey_hole(COLLAR, survey([(0, 0, -90), (100, 0, -60)]), 100)
    point = locate(stations, np.array([50.0])).iloc[0]
    north, down = circular_arc(15, 50)  # media longitud de arco ⇒ mitad del ángulo
    assert point["y"] == pytest.approx(2000 + north, abs=1e-9)
    assert point["z"] == pytest.approx(500 - down, abs=1e-9)
    assert point["dip"] == pytest.approx(-75)
    assert point["azimuth"] == pytest.approx(0, abs=1e-9)


def test_locate_on_a_zero_length_hole() -> None:
    stations = desurvey_hole(COLLAR, survey([(0, 30, -60)]), 0)
    point = locate(stations, np.array([0.0, 0.0]))
    assert len(point) == 2
    assert point.iloc[0][["x", "y", "z"]].tolist() == list(COLLAR)


def test_locate_outside_the_hole_is_rejected() -> None:
    stations = desurvey_hole(COLLAR, survey([(0, 0, -90)]), 10)
    with pytest.raises(ValueError, match="fuera"):
        locate(stations, np.array([10.5]))
    with pytest.raises(ValueError, match="fuera"):
        locate(stations, np.array([-1.0]))


# --- propiedades ---------------------------------------------------------------------------------

angles = st.tuples(st.floats(0, 359.9), st.floats(-89.9, 89.9))


@given(st.lists(angles, min_size=2, max_size=6), st.floats(1, 50))
def test_chord_never_exceeds_measured_length(
    orientations: list[tuple[float, float]], step: float
) -> None:
    depths = (np.arange(len(orientations)) * step).astype(np.float64)
    az = np.array([a for a, _ in orientations])
    dip = np.array([d for _, d in orientations])
    first = direction_vectors(az[:-1], dip[:-1])
    second = direction_vectors(az[1:], dip[1:])
    if (np.einsum("ij,ij->i", first, second) < -0.999).any():
        return  # casi antiparalelas: fuera del dominio físico del método
    offsets = minimum_curvature_offsets(depths, az, dip)
    chords = np.linalg.norm(np.diff(offsets, axis=0), axis=1)
    assert (chords <= step + 1e-9).all()


# --- tabla de trazas -----------------------------------------------------------------------------


def test_build_traces_for_several_holes() -> None:
    collar = pd.DataFrame(
        {
            "hole_id": ["B", "A"],
            "x": [0.0, 10.0],
            "y": [0.0, 20.0],
            "z": [100.0, 200.0],
            "max_depth": [30.0, 20.0],
        }
    )
    surveys = pd.DataFrame(
        {
            "hole_id": ["A", "A", "B"],
            "depth": [0.0, 20.0, 0.0],
            "azimuth": [0.0, 0.0, 90.0],
            "dip": [-90.0, -90.0, 0.0],
        }
    )
    traces = build_traces(collar, surveys)
    assert list(traces.columns) == ["hole_id", "depth", "x", "y", "z", "azimuth", "dip"]
    assert traces["hole_id"].tolist() == ["A", "A", "B", "B"]
    assert traces.loc[traces["hole_id"] == "B", "x"].tolist() == [0.0, 30.0]
    assert traces.loc[traces["hole_id"] == "A", "z"].tolist() == [200.0, 180.0]


def test_build_traces_without_holes() -> None:
    collar = pd.DataFrame({"hole_id": [], "x": [], "y": [], "z": [], "max_depth": []})
    surveys = pd.DataFrame({"hole_id": [], "depth": [], "azimuth": [], "dip": []})
    traces = build_traces(collar, surveys)
    assert traces.empty
    assert list(traces.columns) == ["hole_id", "depth", "x", "y", "z", "azimuth", "dip"]


def test_build_traces_requires_a_survey_per_collar() -> None:
    collar = pd.DataFrame(
        {"hole_id": ["A"], "x": [0.0], "y": [0.0], "z": [0.0], "max_depth": [1.0]}
    )
    surveys = pd.DataFrame({"hole_id": ["B"], "depth": [0.0], "azimuth": [0.0], "dip": [-90.0]})
    with pytest.raises(ValueError, match="A"):
        build_traces(collar, surveys)
