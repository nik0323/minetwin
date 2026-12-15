"""Pruebas del merge de intervalos assay ∪ litología con división en contactos (tarea 2.2)."""

import itertools

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from minetwin.drillholes.intervals import merge_intervals

ASSAY_VALUES = ["sample_id", "au_ppb"]
LITHO_VALUES = ["domain"]


def assays(rows: list[tuple[str, float, float, str, float]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["hole_id", "depth_from", "depth_to", "sample_id", "au_ppb"])


def lithos(rows: list[tuple[str, float, float, str]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["hole_id", "depth_from", "depth_to", "domain"])


def merge(a: pd.DataFrame, b: pd.DataFrame, tol: float = 0.001) -> pd.DataFrame:
    return merge_intervals(a, ASSAY_VALUES, b, LITHO_VALUES, tol=tol)


def rows(df: pd.DataFrame) -> list[tuple[object, ...]]:
    return [
        tuple(None if pd.isna(v) else v for v in row)
        for row in df[["hole_id", "depth_from", "depth_to", "sample_id", "domain"]].itertuples(
            index=False, name=None
        )
    ]


def test_splits_at_every_contact() -> None:
    merged = merge(
        assays([("A", 0, 2, "S1", 10.0), ("A", 2, 4, "S2", 20.0)]),
        lithos([("A", 0, 3, "Marble"), ("A", 3, 5, "Breccia")]),
    )
    assert rows(merged) == [
        ("A", 0.0, 2.0, "S1", "Marble"),
        ("A", 2.0, 3.0, "S2", "Marble"),
        ("A", 3.0, 4.0, "S2", "Breccia"),
        ("A", 4.0, 5.0, None, "Breccia"),
    ]
    assert merged["length"].tolist() == [2.0, 1.0, 1.0, 1.0]
    assert merged["au_ppb"].tolist()[:3] == [10.0, 20.0, 20.0]
    assert pd.isna(merged["au_ppb"].tolist()[3])


def test_stretches_without_any_interval_are_not_segments() -> None:
    merged = merge(assays([("A", 0, 2, "S1", 1.0)]), lithos([("A", 5, 6, "QDP")]))
    assert rows(merged) == [("A", 0.0, 2.0, "S1", None), ("A", 5.0, 6.0, None, "QDP")]


def test_contacts_closer_than_tolerance_do_not_create_slivers() -> None:
    merged = merge(
        assays([("A", 0, 2.0004, "S1", 1.0), ("A", 2.0004, 4, "S2", 2.0)]),
        lithos([("A", 0, 2, "Marble"), ("A", 2, 4, "Skarn")]),
    )
    assert len(merged) == 2
    assert merged["sample_id"].tolist() == ["S1", "S2"]
    assert merged["domain"].tolist() == ["Marble", "Skarn"]


def test_holes_are_independent_and_sorted() -> None:
    merged = merge(
        assays([("B", 0, 1, "S9", 1.0), ("A", 0, 1, "S1", 1.0)]),
        lithos([("A", 0, 1, "Marble")]),
    )
    assert rows(merged) == [("A", 0.0, 1.0, "S1", "Marble"), ("B", 0.0, 1.0, "S9", None)]


def test_dtypes_are_kept() -> None:
    a = assays([("A", 0, 2, "S1", 1.0)]).astype({"hole_id": "str", "sample_id": "str"})
    a["au_below_dl"] = [True]
    merged = merge_intervals(a, [*ASSAY_VALUES, "au_below_dl"], lithos([]), LITHO_VALUES, tol=0.0)
    assert merged["au_below_dl"].tolist() == [True]
    assert merged["sample_id"].dtype == a["sample_id"].dtype


def test_empty_inputs() -> None:
    merged = merge(assays([]), lithos([]))
    assert merged.empty
    assert list(merged.columns) == [
        "hole_id",
        "depth_from",
        "depth_to",
        "length",
        "sample_id",
        "au_ppb",
        "domain",
    ]


def test_value_column_collision_is_rejected() -> None:
    with pytest.raises(ValueError, match="depth_from"):
        merge_intervals(assays([]), ["depth_from"], lithos([]), LITHO_VALUES, tol=0.0)


# --- propiedades ---------------------------------------------------------------------------------


def tiling(draw: st.DrawFn, max_parts: int) -> list[tuple[float, float]]:
    """Intervalos sin traslape (con huecos posibles) en una grilla de 0.5 m."""
    cuts = sorted(draw(st.sets(st.integers(0, 80), min_size=2, max_size=max_parts)))
    keep = draw(st.lists(st.booleans(), min_size=len(cuts) - 1, max_size=len(cuts) - 1))
    return [(a / 2, b / 2) for (a, b), k in zip(itertools.pairwise(cuts), keep, strict=True) if k]


@st.composite
def interval_pair(draw: st.DrawFn) -> tuple[pd.DataFrame, pd.DataFrame]:
    a = tiling(draw, 12)
    b = tiling(draw, 12)
    grades = draw(st.lists(st.floats(0, 1000), min_size=len(a), max_size=len(a)))
    return (
        assays(
            [("H", f, t, f"S{i}", g) for i, ((f, t), g) in enumerate(zip(a, grades, strict=True))]
        ),
        lithos([("H", f, t, f"D{i % 3}") for i, (f, t) in enumerate(b)]),
    )


@given(interval_pair())
def test_metal_and_length_are_conserved(pair: tuple[pd.DataFrame, pd.DataFrame]) -> None:
    a, b = pair
    merged = merge(a, b, tol=0.0)
    with_assay = merged[merged["sample_id"].notna()]
    original = ((a["depth_to"] - a["depth_from"]) * a["au_ppb"]).sum()
    assert (with_assay["length"] * with_assay["au_ppb"]).sum() == pytest.approx(original, abs=1e-6)
    assert with_assay["length"].sum() == pytest.approx((a["depth_to"] - a["depth_from"]).sum())
    with_litho = merged[merged["domain"].notna()]
    assert with_litho["length"].sum() == pytest.approx((b["depth_to"] - b["depth_from"]).sum())
    assert (merged["length"] > 0).all()
    starts = merged["depth_from"].to_numpy()
    ends = merged["depth_to"].to_numpy()
    assert np.all(starts[1:] >= ends[:-1] - 1e-12)  # sin traslapes
