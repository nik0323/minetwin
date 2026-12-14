"""Pruebas de traslapes y gaps entre intervalos de sondaje (Q6, Q7)."""

import pandas as pd
from hypothesis import given
from hypothesis import strategies as st

from minetwin.drillholes.intervals import find_gaps, find_overlaps


def intervals(rows: list[tuple[str, float, float]], index: list[int] | None = None) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["hole_id", "depth_from", "depth_to"])
    if index is not None:
        df.index = index
    return df


def test_no_overlaps_in_contiguous_intervals() -> None:
    df = intervals([("A", 0, 2), ("A", 2, 4), ("B", 0, 3)])
    assert find_overlaps(df, tol=0.001).empty


def test_overlaps_report_index_labels_and_kind() -> None:
    df = intervals(
        [("A", 0, 2), ("A", 1, 3), ("A", 5, 6), ("A", 5, 6), ("B", 1, 3)],
        index=[10, 11, 12, 13, 14],
    )
    pairs = find_overlaps(df, tol=0.001)
    assert list(pairs.itertuples(index=False, name=None)) == [(10, 11, False), (12, 13, True)]
    assert list(pairs.columns) == ["left", "right", "same_interval"]


def test_overlap_within_tolerance_is_ignored() -> None:
    df = intervals([("A", 0, 2.0005), ("A", 2, 4)])
    assert find_overlaps(df, tol=0.001).empty


def test_contained_interval_overlaps_all_containers() -> None:
    df = intervals([("A", 0, 10), ("A", 2, 3), ("A", 3, 8)])
    pairs = find_overlaps(df, tol=0.0)
    assert sorted(map(tuple, pairs[["left", "right"]].to_numpy().tolist())) == [(0, 1), (0, 2)]


def test_gaps_between_intervals() -> None:
    df = intervals([("A", 4, 6), ("A", 0, 2), ("A", 2, 3), ("B", 1, 2), ("B", 2, 3)])
    gaps = find_gaps(df, tol=0.001)
    assert list(gaps.itertuples(index=False, name=None)) == [("A", 3.0, 4.0)]
    assert list(gaps.columns) == ["hole_id", "gap_from", "gap_to"]


def test_gap_after_contained_interval_uses_running_max() -> None:
    df = intervals([("A", 0, 10), ("A", 2, 3), ("A", 12, 13)])
    assert list(find_gaps(df, tol=0.0).itertuples(index=False, name=None)) == [("A", 10.0, 12.0)]


def test_empty_input() -> None:
    df = intervals([])
    assert find_overlaps(df, tol=0.0).empty
    assert find_gaps(df, tol=0.0).empty


@given(
    st.lists(
        st.tuples(st.integers(0, 50), st.integers(1, 10)).map(
            lambda t: (float(t[0]), float(t[0] + t[1]))
        ),
        max_size=12,
    )
)
def test_overlap_pairs_match_brute_force(spans: list[tuple[float, float]]) -> None:
    df = intervals([("A", a, b) for a, b in spans])
    expected = {
        (i, j)
        for i in range(len(spans))
        for j in range(i + 1, len(spans))
        if max(spans[i][0], spans[j][0]) < min(spans[i][1], spans[j][1])
    }
    got = {
        tuple(sorted(p)) for p in find_overlaps(df, tol=0.0)[["left", "right"]].to_numpy().tolist()
    }
    assert got == expected
