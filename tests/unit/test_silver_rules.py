"""Pruebas de las reglas de calidad Q1–Q15 como funciones puras (tarea 1.3)."""

import math

import numpy as np
import pandas as pd
import pytest

from minetwin.silver.rules import (
    check_duplicate_key,
    check_empty_columns,
    check_exact_duplicates,
    check_in_set,
    check_length_matches,
    check_numeric,
    check_overlaps,
    check_positive_length,
    check_range,
    check_required,
    flag_below_detection,
    flag_constant_spacing,
    parse_hole_id,
    parse_numeric,
)


def details(series: "pd.Series[str]") -> list[str | None]:
    return [None if pd.isna(v) else v for v in series.tolist()]


# --- tipos (Q3 y valores no numéricos) -----------------------------------------------------------


def test_parse_numeric_marks_unparseable_text() -> None:
    values, invalid = parse_numeric(pd.Series(["1.5", None, "NULL", "-2"], dtype="str"))
    assert values.tolist()[0] == 1.5
    assert math.isnan(values.tolist()[1])
    assert math.isnan(values.tolist()[2])
    assert values.tolist()[3] == -2.0
    assert invalid.tolist() == [False, False, True, False]


def test_check_numeric_reports_text_and_missing_required() -> None:
    df = pd.DataFrame(
        {"az": ["10", "NULL", None, "x"], "dip": ["-5", "NULL", "-3", None]}, dtype="str"
    )
    out = details(check_numeric(df, {"az": True, "dip": False}))
    assert out[0] is None
    assert out[1] == "az: valor no numérico 'NULL'; dip: valor no numérico 'NULL'"
    assert out[2] == "az: falta (obligatorio)"
    assert out[3] == "az: valor no numérico 'x'"


def test_check_required_text() -> None:
    df = pd.DataFrame({"hole_id": ["A", None], "sample": [None, "S"]}, dtype="str")
    out = details(check_required(df, ["hole_id", "sample"]))
    assert out == ["sample: falta (obligatorio)", "hole_id: falta (obligatorio)"]


# --- duplicados (Q8 y claves) --------------------------------------------------------------------


def test_exact_duplicates_flag_later_copies_only() -> None:
    df = pd.DataFrame(
        {"hole_id": ["A", "A", "B", "A"], "x": ["1", "1", "2", "9"], "source_row": [2, 3, 4, 5]}
    )
    out = details(check_exact_duplicates(df, ["hole_id", "x"]))
    assert out == [None, "duplicado idéntico de la fila 2 del archivo", None, None]


def test_duplicate_key_flags_every_row_with_that_key() -> None:
    df = pd.DataFrame({"hole_id": ["A", "A", "B"], "depth": [0.0, 0.0, 0.0]})
    out = details(check_duplicate_key(df, ["hole_id", "depth"]))
    assert out == ["clave duplicada (hole_id, depth) = ('A', 0.0)"] * 2 + [None]


# --- pertenencia (Q9, claves foráneas) -----------------------------------------------------------


def test_check_in_set() -> None:
    df = pd.DataFrame({"hole_id": ["A", "B"]})
    out = details(check_in_set(df, "hole_id", {"A"}, "sin survey"))
    assert out == [None, "sin survey"]


# --- intervalos (Q5, Q6) -------------------------------------------------------------------------


def test_positive_length() -> None:
    df = pd.DataFrame({"depth_from": [0.0, 50.6, 3.0], "depth_to": [2.0, 25.3, 3.0]})
    out = details(check_positive_length(df))
    assert out == [None, "depth_to (25.3) ≤ depth_from (50.6)", "depth_to (3.0) ≤ depth_from (3.0)"]


def test_length_matches() -> None:
    df = pd.DataFrame({"depth_from": [0.0, 2.0], "depth_to": [2.0, 4.0], "length": [2.004, 2.5]})
    out = details(check_length_matches(df, tol=0.01))
    assert out == [None, "Length (2.5) ≠ depth_to − depth_from (2.0)"]


def test_check_overlaps_names_partners_and_kind() -> None:
    df = pd.DataFrame(
        {
            "hole_id": ["A", "A", "A", "A", "A"],
            "depth_from": [0.0, 1.0, 5.0, 5.0, 8.0],
            "depth_to": [2.0, 3.0, 6.0, 6.0, 9.0],
            "sample_id": ["s1", "s2", "s3", "s4", "s5"],
        }
    )
    out = details(check_overlaps(df, key="sample_id", tol=0.001))
    assert out == [
        "traslape parcial con s2",
        "traslape parcial con s1",
        "mismo intervalo que s4 (¿duplicado de campo?)",
        "mismo intervalo que s3 (¿duplicado de campo?)",
        None,
    ]


def _dup_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "hole_id": ["A", "A", "A", "A", "A", "A", "A"],
            "depth_from": [0.0, 1.0, 5.0, 5.0, 8.0, 10.0, 10.0],
            "depth_to": [2.0, 3.0, 6.0, 6.0, 9.0, 12.0, 12.0],
            "sample_id": ["s1", "s2", "s3", "s4", "s5", "s6", "s7"],
        }
    )


def test_check_overlaps_keeps_one_duplicate_at_random() -> None:
    out = details(check_overlaps(_dup_frame(), key="sample_id", tol=0.001, keep_seed=7))
    assert out[:2] == ["traslape parcial con s2", "traslape parcial con s1"]  # parcial: ambas
    assert out[4] is None
    for pair in ((2, 3), (5, 6)):
        kept = [i for i in pair if out[i] is None]
        assert len(kept) == 1
        (dropped,) = [i for i in pair if i not in kept]
        assert "elegida al azar" in str(out[dropped])
        assert f"s{kept[0] + 1}" in str(out[dropped])


def test_check_overlaps_random_choice_is_reproducible() -> None:
    first = details(check_overlaps(_dup_frame(), key="sample_id", tol=0.001, keep_seed=7))
    again = details(check_overlaps(_dup_frame(), key="sample_id", tol=0.001, keep_seed=7))
    assert first == again
    choices = {
        tuple(
            x is None
            for x in details(check_overlaps(_dup_frame(), key="sample_id", tol=0.001, keep_seed=k))
        )
        for k in range(20)
    }
    assert len(choices) > 1  # la semilla cambia la elección


def test_check_overlaps_duplicate_with_partial_overlap_rejects_all() -> None:
    df = pd.DataFrame(
        {
            "hole_id": ["A", "A", "A"],
            "depth_from": [0.0, 0.0, 1.0],
            "depth_to": [2.0, 2.0, 3.0],
            "sample_id": ["s1", "s2", "s3"],
        }
    )
    out = details(check_overlaps(df, key="sample_id", tol=0.001, keep_seed=7))
    assert all(x is not None for x in out)


# --- rangos --------------------------------------------------------------------------------------


def test_check_range_ignores_nulls() -> None:
    df = pd.DataFrame({"dip": [-90.0, 91.0, np.nan, -95.0]})
    out = details(check_range(df, "dip", -90.0, 90.0))
    assert out == [
        None,
        "dip = 91.0 fuera de [-90.0, 90.0]",
        None,
        "dip = -95.0 fuera de [-90.0, 90.0]",
    ]


def test_check_range_open_upper_bound() -> None:
    df = pd.DataFrame({"au": [0.0, -1.0, 1e6]})
    assert details(check_range(df, "au", 0.0, None)) == [None, "au = -1.0 fuera de [0.0, ∞)", None]


# --- Q15 -----------------------------------------------------------------------------------------


def test_check_range_open_lower_bound() -> None:
    df = pd.DataFrame({"v": [1.0, 5.0]})
    assert details(check_range(df, "v", None, 2.0)) == [None, "v = 5.0 fuera de (−∞, 2.0]"]


def test_check_empty_columns_without_columns() -> None:
    df = pd.DataFrame({"a": ["x", "y"]}, dtype="str")
    assert details(check_empty_columns(df, [])) == [None, None]


def test_check_empty_columns() -> None:
    df = pd.DataFrame({"unnamed_7": [None, "x"], "unnamed_8": [None, None]}, dtype="str")
    out = details(check_empty_columns(df, ["unnamed_7", "unnamed_8"]))
    assert out == [None, "columna sin nombre con dato: unnamed_7='x'"]


# --- Q12 -----------------------------------------------------------------------------------------


def test_flag_constant_spacing_finds_regular_series() -> None:
    step = np.array([290.35, 8.87, 4.47])
    regular = [np.array([2536719.32, 6713320.92, 1945.65]) + k * step for k in range(6)]
    noise = [
        np.array([2534802.48, 6713823.27, 2033.06]),
        np.array([2534800.12, 6713835.97, 2033.18]),
    ]
    xyz = np.vstack(noise + regular + noise[:1])
    df = pd.DataFrame(xyz, columns=["x", "y", "z"])
    flags = flag_constant_spacing(df, min_points=5, tol=0.01)
    assert flags.tolist() == [False, False] + [True] * 6 + [False]


def test_flag_constant_spacing_requires_min_points() -> None:
    df = pd.DataFrame({"x": [0.0, 1.0, 2.0, 3.0, 10.0], "y": 0.0, "z": 0.0})
    assert not flag_constant_spacing(df, min_points=5, tol=0.01).any()
    assert flag_constant_spacing(df, min_points=4, tol=0.01).tolist() == [True] * 4 + [False]


def test_flag_constant_spacing_ignores_repeated_points() -> None:
    df = pd.DataFrame({"x": [5.0] * 6, "y": 1.0, "z": 1.0})
    assert not flag_constant_spacing(df, min_points=3, tol=0.01).any()


# --- Q4 ------------------------------------------------------------------------------------------


def test_flag_below_detection() -> None:
    au = pd.Series([0.005, 2.0, 2.5, 5.0, 5.01, 1000.0])
    assert flag_below_detection(au, 5.0).tolist() == [True, True, True, True, False, False]


# --- id de sondaje -------------------------------------------------------------------------------


def test_parse_hole_id() -> None:
    out = parse_hole_id(pd.Series(["05QD-179", "08QDR-564", "08QPD-010", "XYZ"], dtype="str"))
    assert out["campaign"].tolist()[:3] == [2005, 2008, 2008]
    assert pd.isna(out["campaign"].tolist()[3])
    assert out["hole_type"].tolist()[:3] == ["QD", "QDR", "QPD"]
    assert pd.isna(out["hole_type"].tolist()[3])


@pytest.mark.parametrize("bad", [0, 1, 2])
def test_flag_constant_spacing_validates_min_points(bad: int) -> None:
    with pytest.raises(ValueError, match="min_points"):
        flag_constant_spacing(
            pd.DataFrame({"x": [0.0], "y": 0.0, "z": 0.0}), min_points=bad, tol=0.0
        )
