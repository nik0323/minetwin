"""Pruebas del visor 3D de sondajes (`minetwin.viz.drillholes3d`)."""

import numpy as np
import pandas as pd
import pytest

from minetwin.viz.drillholes3d import (
    SEGMENT_COLUMNS,
    ViewerFilter,
    build_segments,
    core_log_figure,
    drillhole_figure,
    filter_segments,
    selection_summary,
)
from minetwin.viz.theme import BELOW_DL_COLOR, DOMAIN_PALETTE


def _traces() -> pd.DataFrame:
    # Dos sondajes verticales de 10 m: A en (0, 0, 100) y B en (50, 0, 100).
    rows = []
    for hole, x in (("A", 0.0), ("B", 50.0)):
        for depth in (0.0, 10.0):
            rows.append(
                {
                    "hole_id": hole,
                    "depth": depth,
                    "x": x,
                    "y": 0.0,
                    "z": 100.0 - depth,
                    "azimuth": 0.0,
                    "dip": -90.0,
                }
            )
    return pd.DataFrame(rows)


def _merged() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "hole_id": ["A", "A", "A", "B"],
            "depth_from": [0.0, 2.0, 6.0, 0.0],
            "depth_to": [2.0, 6.0, 10.0, 10.0],
            "sample_id": ["s1", "s2", None, "s4"],
            "au_ppb": [2.5, 1500.0, np.nan, 300.0],
            "au_below_dl": pd.array([True, False, pd.NA, False], dtype="boolean"),
            "domain": ["Marble", "Breccia", "Breccia", "Skarn"],
        }
    )


def _summary() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "hole_id": ["A", "B"],
            "campaign": [2005, 2008],
            "x_m": [0.0, 50.0],
            "y_m": [0.0, 0.0],
            "z_msnm": [100.0, 100.0],
        }
    )


COLORS = {"Marble": DOMAIN_PALETTE[3], "Skarn": DOMAIN_PALETTE[4], "Breccia": DOMAIN_PALETTE[5]}


def _segments() -> pd.DataFrame:
    return build_segments(_merged(), _traces(), _summary())


def test_build_segments_locates_both_ends() -> None:
    seg = _segments()
    assert tuple(seg.columns) == SEGMENT_COLUMNS
    first = seg.iloc[1]  # A 2–6 m
    assert (first["z0"], first["z1"]) == pytest.approx((98.0, 94.0))
    assert first["au_gpt"] == pytest.approx(1.5)
    assert seg["campaign"].tolist() == [2005, 2005, 2005, 2008]
    assert bool(seg.iloc[0]["au_below_dl"])
    assert np.isnan(seg.iloc[2]["au_gpt"])


def test_filter_segments_by_campaign_domain_and_grade() -> None:
    seg = _segments()
    assert len(filter_segments(seg, ViewerFilter())) == 4
    assert filter_segments(seg, ViewerFilter(campaigns=frozenset({2008})))["hole_id"].tolist() == [
        "B"
    ]
    breccia = filter_segments(seg, ViewerFilter(domains=frozenset({"Breccia"})))
    assert breccia["depth_from"].tolist() == [2.0, 6.0]
    rich = filter_segments(seg, ViewerFilter(min_au_gpt=1.0))
    assert rich["depth_from"].tolist() == [2.0]


def test_selection_summary() -> None:
    summary = selection_summary(_segments(), cutoff_gpt=0.5)
    assert summary.holes == 2
    assert summary.assayed_m == pytest.approx(16.0)  # 2 + 4 + 10 m con ensayo
    assert summary.metres_above_cutoff == pytest.approx(4.0)
    # (2·0.0025 + 4·1.5 + 10·0.3) / 16
    assert summary.au_wavg_gpt == pytest.approx((2 * 0.0025 + 4 * 1.5 + 10 * 0.3) / 16)


def test_selection_summary_empty() -> None:
    summary = selection_summary(_segments().iloc[0:0], cutoff_gpt=0.5)
    assert summary.holes == 0
    assert np.isnan(summary.au_wavg_gpt)


def test_drillhole_figure_by_grade() -> None:
    fig = drillhole_figure(_segments(), _traces(), _summary(), color_by="au", colors=COLORS)
    names = [t.name for t in fig.data]
    assert names == ["Trazas", "Au (g/t)", "Bajo el límite de detección", "Collares"]
    grade = fig.data[1]
    # 2 tramos con ley sobre el límite, 3 puntos cada uno (inicio, fin, corte).
    assert len(grade.x) == 6
    assert grade.x[2] is None
    assert grade.line.cmin == -2
    assert grade.line.cmax == 1
    assert fig.data[2].line.color == BELOW_DL_COLOR
    assert fig.layout.scene.aspectmode == "data"


def test_drillhole_figure_by_domain() -> None:
    fig = drillhole_figure(_segments(), _traces(), _summary(), color_by="domain", colors=COLORS)
    by_name = {t.name: t for t in fig.data}
    assert {"Breccia", "Marble", "Skarn"} <= set(by_name)
    assert by_name["Skarn"].line.color == COLORS["Skarn"]


def test_drillhole_figure_skips_domains_without_segments() -> None:
    colors = {**COLORS, "QDP": DOMAIN_PALETTE[6]}
    fig = drillhole_figure(_segments(), _traces(), _summary(), color_by="domain", colors=colors)
    assert "QDP" not in {t.name for t in fig.data}


def test_drillhole_figure_empty_selection_keeps_context() -> None:
    fig = drillhole_figure(
        _segments().iloc[0:0], _traces(), _summary(), color_by="au", colors=COLORS
    )
    assert [t.name for t in fig.data] == ["Trazas", "Collares"]


def test_core_log_figure() -> None:
    fig = core_log_figure(_segments(), "A", colors=COLORS, cutoff_gpt=0.5)
    bars = [t for t in fig.data if t.type == "bar"]
    assert len(bars) == 3  # un bloque por tramo con dominio
    assert fig.layout.yaxis.autorange == "reversed"
    assert fig.layout.xaxis2.type == "log"


def test_core_log_figure_unknown_hole() -> None:
    with pytest.raises(ValueError, match="ZZ"):
        core_log_figure(_segments(), "ZZ", colors=COLORS, cutoff_gpt=0.5)
