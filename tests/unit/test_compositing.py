"""Pruebas de los compósitos por dominio (`minetwin.drillholes.compositing`)."""

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from minetwin.drillholes.compositing import (
    build_composites,
    cap_samples,
    domain_runs,
    metal_balance,
)

TOL = 0.001


def frame(rows: list[tuple[str, float, float, str | None, float | None]]) -> pd.DataFrame:
    """Intervalos `(sondaje, desde, hasta, dominio, au)`; Ag = 2·Au; todos con muestra."""
    out = pd.DataFrame(rows, columns=["hole_id", "depth_from", "depth_to", "domain", "au_ppb"])
    out["au_ppb"] = out["au_ppb"].astype(float)
    out["ag_ppm"] = out["au_ppb"] * 2
    out["au_ppb_cap"] = out["au_ppb"]
    out["ag_ppm_cap"] = out["ag_ppm"]
    out["sample_id"] = [None if pd.isna(v) else f"S{i}" for i, v in enumerate(out["au_ppb"])]
    out["was_capped"] = False
    return out


ELEMENTS = ("au_ppb", "ag_ppm")


def composites(intervals: pd.DataFrame, length_m: float, min_coverage: float = 0.5) -> pd.DataFrame:
    return build_composites(intervals, ELEMENTS, length_m, min_coverage, TOL)


def test_domain_runs_break_at_contacts_gaps_and_unlogged_intervals() -> None:
    intervals = frame(
        [
            ("H1", 0, 2, "A", 1),
            ("H1", 2, 4, "A", 1),
            ("H1", 4, 6, "B", 1),
            ("H1", 6, 8, None, 1),  # sin litología: corta y no entra
            ("H1", 8, 10, "B", 1),
            ("H1", 12, 14, "B", 1),  # hueco de 2 m: corta
            ("H2", 0, 3, "B", 1),
        ]
    )
    runs = domain_runs(intervals, TOL)
    got = list(runs[["hole_id", "domain", "depth_from", "depth_to"]].itertuples(index=False))
    assert [tuple(r) for r in got] == [
        ("H1", "A", 0.0, 4.0),
        ("H1", "B", 4.0, 6.0),
        ("H1", "B", 8.0, 10.0),
        ("H1", "B", 12.0, 14.0),
        ("H2", "B", 0.0, 3.0),
    ]


def test_domain_runs_tolerate_tiny_gaps() -> None:
    intervals = frame([("H1", 0, 2, "A", 1), ("H1", 2.0005, 4, "A", 1)])
    assert len(domain_runs(intervals, TOL)) == 1


def test_best_fit_splits_a_run_into_equal_composites() -> None:
    out = composites(frame([("H1", 0, 10, "A", 1)]), length_m=4.0)
    assert len(out) == 3  # round(10 / 4) = 2.5 → 3 (redondeo hacia arriba en el medio)
    np.testing.assert_allclose(out["length"], 10 / 3)
    np.testing.assert_allclose(out["depth_from"], [0, 10 / 3, 20 / 3])
    short = composites(frame([("H1", 0, 1, "A", 1)]), length_m=4.0)
    assert short["length"].tolist() == [1.0]  # tramo más corto que L: un compósito


def test_grades_are_weighted_by_the_overlapping_length() -> None:
    out = composites(frame([("H1", 0, 1, "A", 1.0), ("H1", 1, 4, "A", 4.0)]), length_m=2.0)
    assert out["au_ppb"].tolist() == pytest.approx([2.5, 4.0])
    assert out["ag_ppm"].tolist() == pytest.approx([5.0, 8.0])
    assert out["n_samples"].tolist() == [2, 1]
    assert out["len_au_ppb"].tolist() == pytest.approx([2.0, 2.0])


def test_unassayed_length_lowers_coverage_and_is_not_diluted() -> None:
    intervals = frame(
        [("H1", 0, 1.5, "A", None), ("H1", 1.5, 2, "A", 8.0), ("H1", 2, 4, "A", None)]
    )
    out = composites(intervals, length_m=2.0)
    assert out["au_ppb"].iloc[0] == pytest.approx(8.0)  # sin dilución por el tramo sin ensayo
    assert out["length_coverage"].tolist() == pytest.approx([0.25, 0.0])
    assert out["estimable"].tolist() == [False, False]
    assert np.isnan(out["au_ppb"].iloc[1])
    assert out["n_samples"].tolist() == [1, 0]


def test_estimable_follows_min_coverage() -> None:
    intervals = frame([("H1", 0, 1, "A", 1.0), ("H1", 1, 2, "A", None)])
    assert composites(intervals, 2.0, min_coverage=0.5)["estimable"].tolist() == [True]
    assert composites(intervals, 2.0, min_coverage=0.6)["estimable"].tolist() == [False]


def test_was_capped_marks_composites_with_a_capped_sample() -> None:
    intervals = frame([("H1", 0, 2, "A", 1.0), ("H1", 2, 4, "A", 50.0)])
    intervals.loc[1, ["au_ppb_cap", "was_capped"]] = [10.0, True]
    out = composites(intervals, length_m=2.0)
    assert out["was_capped"].tolist() == [False, True]
    assert out["au_ppb_cap"].tolist() == pytest.approx([1.0, 10.0])
    assert out["au_ppb"].tolist() == pytest.approx([1.0, 50.0])


def test_build_composites_rejects_missing_columns() -> None:
    with pytest.raises(ValueError, match="ag_ppm_cap"):
        build_composites(
            frame([("H1", 0, 2, "A", 1)]).drop(columns="ag_ppm_cap"), ELEMENTS, 2.0, 0.5, TOL
        )


def test_cap_samples_uses_the_effective_cap_of_each_lithology() -> None:
    samples = pd.DataFrame(
        {
            "domain": ["Breccia", "Breccia", "Marble", None],
            "au_ppb": [100.0, 5.0, 100.0, 100.0],
            "ag_ppm": [9.0, np.nan, 9.0, 9.0],
        }
    )
    caps = pd.DataFrame(
        {
            "domain": ["Breccia", "Breccia", "Marble", "Marble"],
            "element": ["au_ppb", "ag_ppm", "au_ppb", "ag_ppm"],
            "cap_value": [50.0, 3.0, 10.0, 1.0],
            "cap_effective": [True, True, False, True],
        }
    )
    out = cap_samples(samples, caps, ELEMENTS)
    assert out["au_ppb_cap"].tolist() == [50.0, 5.0, 100.0, 100.0]  # Marble Au sin tope efectivo
    assert out["ag_ppm_cap"].iloc[[0, 2, 3]].tolist() == [3.0, 1.0, 9.0]
    assert np.isnan(out["ag_ppm_cap"].iloc[1])
    assert out["was_capped"].tolist() == [True, False, True, False]
    assert out["au_ppb"].tolist() == samples["au_ppb"].tolist()  # no toca las leyes originales


def test_metal_balance_reports_both_sides_per_domain() -> None:
    intervals = frame([("H1", 0, 1, "A", 1.0), ("H1", 1, 4, "A", 4.0), ("H1", 4, 5, "B", 2.0)])
    balance = metal_balance(intervals, composites(intervals, 2.0), ELEMENTS)
    au_a = balance[(balance["domain"] == "A") & (balance["element"] == "au_ppb")].iloc[0]
    assert au_a["metal_samples"] == pytest.approx(13.0)
    assert au_a["metal_composites"] == pytest.approx(13.0)
    assert au_a["relative_error"] == pytest.approx(0.0)
    assert set(balance["element"]) == {"au_ppb", "ag_ppm", "au_ppb_cap", "ag_ppm_cap"}


@st.composite
def random_hole(draw: st.DrawFn) -> pd.DataFrame:
    """Un sondaje con intervalos contiguos o con huecos, dominios y leyes al azar."""
    n = draw(st.integers(min_value=1, max_value=25))
    rows = []
    depth = 0.0
    for i in range(n):
        depth += draw(st.sampled_from([0.0, 0.0, 0.0, 1.5]))  # a veces un hueco
        length = draw(st.floats(min_value=0.1, max_value=7.0))
        domain = draw(st.sampled_from(["A", "B", "C", None]))
        value = draw(st.one_of(st.none(), st.floats(min_value=0.0, max_value=1e4)))
        rows.append(("H1", depth, depth + length, domain, value))
        depth += length
        del i
    return frame(rows)


@settings(max_examples=150, deadline=None)
@given(intervals=random_hole(), length_m=st.sampled_from([1.0, 2.0, 4.0, 6.0]))
def test_property_metal_is_conserved_and_contacts_are_never_crossed(
    intervals: pd.DataFrame, length_m: float
) -> None:
    out = composites(intervals, length_m)
    balance = metal_balance(intervals, out, ELEMENTS)
    np.testing.assert_allclose(
        balance["metal_composites"], balance["metal_samples"], rtol=1e-9, atol=1e-6
    )
    # Cada compósito cae entero dentro de intervalos de su dominio, sin cruzar un contacto.
    logged = intervals[intervals["domain"].notna()]
    for comp in out.to_dict("records"):
        start, end = float(comp["depth_from"]), float(comp["depth_to"])
        inside = logged[(logged["depth_to"] > start + 1e-9) & (logged["depth_from"] < end - 1e-9)]
        assert set(inside["domain"]) == {comp["domain"]}
        covered = (
            inside["depth_to"].clip(upper=end) - inside["depth_from"].clip(lower=start)
        ).sum()
        assert covered == pytest.approx(comp["length"])
    # Largo regular: nunca más de 1.5 L; al menos 0.75 L si el tramo dio dos o más compósitos.
    assert (out["length"] < 1.5 * length_m + 1e-9).all()
    runs = out.groupby(["hole_id", "run_id"])["length"].transform("size")
    assert (out.loc[runs >= 2, "length"] >= 0.75 * length_m - 1e-9).all()


def test_intervals_without_domain_give_no_composites() -> None:
    out = composites(frame([("H1", 0, 2, None, 1.0)]), length_m=2.0)
    assert out.empty
    assert "estimable" in out.columns
    balance = metal_balance(frame([("H1", 0, 2, None, 1.0)]), out, ELEMENTS)
    assert balance.empty
