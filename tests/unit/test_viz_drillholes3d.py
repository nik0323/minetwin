"""Pruebas del visor 3D de sondajes (`minetwin.viz.drillholes3d`)."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytest

from minetwin.viz.drillholes3d import (
    SEGMENT_COLUMNS,
    ViewerFilter,
    build_segments,
    core_log_figure,
    drillhole_figure,
    filter_segments,
    focus_bounds,
    richest_hole,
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
    assert names == ["Sin ensayo", "Au (g/t)", "Bajo el límite de detección", "Collares"]
    # Los grises se explican en la leyenda, no solo en el tooltip.
    assert fig.data[0].showlegend
    assert fig.data[2].showlegend
    grade = fig.data[1]
    # 2 tramos con ley sobre el límite, 3 puntos cada uno (inicio, fin, corte).
    assert len(grade.x) == 6
    assert isinstance(grade.x, np.ndarray)  # Plotly lo envía como arreglo binario
    assert np.isnan(grade.x[2])
    assert grade.line.cmin == -2
    assert grade.line.cmax == 1
    assert fig.data[2].line.color == BELOW_DL_COLOR
    assert fig.layout.scene.aspectmode == "data"


def test_drillhole_figure_draws_layers_before_the_collars() -> None:
    layer = go.Mesh3d(x=[0, 1, 0], y=[0, 0, 1], z=[0, 0, 0], i=[0], j=[1], k=[2], name="Sólido BX")
    fig = drillhole_figure(
        _segments(), _traces(), _summary(), color_by="au", colors=COLORS, layers=[layer]
    )
    assert [t.name for t in fig.data][-2:] == ["Sólido BX", "Collares"]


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
    assert [t.name for t in fig.data] == ["Sin ensayo", "Collares"]


def test_core_log_figure() -> None:
    fig = core_log_figure(_segments(), "A", colors=COLORS, cutoff_gpt=0.5)
    rock = [t for t in fig.data if t.type == "bar" and t.xaxis == "x"]
    # Breccia 2–6 y 6–10 son contiguos: se unen en un bloque (Marble + Breccia).
    assert [(t.base[0], t.y[0]) for t in rock] == [(0.0, 2.0), (2.0, 8.0)]
    assert [(t.name, t.showlegend) for t in rock] == [("Marble", True), ("Breccia", True)]
    grade = [t for t in fig.data if t.xaxis == "x2"]
    assert len(grade) == 1
    tips = np.asarray(grade[0].x) + np.asarray(grade[0].base)
    assert list(tips) == pytest.approx([0.005, 1.5])  # el censurado se dibuja en el piso del eje
    assert list(grade[0].width) == [2.0, 4.0]
    assert fig.layout.yaxis.autorange == "reversed"
    assert fig.layout.xaxis2.type == "log"
    assert list(fig.layout.xaxis2.tickvals) == pytest.approx([0.01, 0.1, 1.0, 10.0])


def _cluster() -> tuple[pd.DataFrame, pd.DataFrame]:
    """40 collares agrupados (uno de ellos con un sondaje profundo) y uno lejano."""
    rng = np.random.default_rng(3)
    xy = rng.uniform(0, 100, (40, 2))
    collars = pd.DataFrame(
        {"hole_id": [f"H{i}" for i in range(40)], "x_m": xy[:, 0], "y_m": xy[:, 1]}
    )
    far = pd.DataFrame({"hole_id": ["FAR"], "x_m": [5000.0], "y_m": [5000.0]})
    collars = pd.concat([collars, far], ignore_index=True)
    rows = []
    for hole, x, y in collars[["hole_id", "x_m", "y_m"]].itertuples(index=False):
        depth = 900.0 if hole == "H0" else 50.0
        rows += [
            {"hole_id": hole, "x": x, "y": y, "z": 1000.0},
            {"hole_id": hole, "x": x + 30.0, "y": y, "z": 1000.0 - depth},
        ]
    return collars, pd.DataFrame(rows)


def test_focus_bounds_drops_far_collars_but_keeps_whole_core_holes() -> None:
    collars, traces = _cluster()
    bounds = focus_bounds(collars, traces)
    assert bounds["x"][1] < 500  # el collar lejano queda fuera
    assert bounds["z"][0] < 100  # el sondaje profundo del núcleo entra completo
    core = traces[traces["hole_id"] != "FAR"]
    for axis in ("x", "y", "z"):
        assert bounds[axis][0] <= core[axis].min()
        assert bounds[axis][1] >= core[axis].max()


def test_focus_bounds_few_collars_falls_back_to_all_and_never_zero_span() -> None:
    # Dos collares en la misma Y: los cuantiles los dejan fuera a ambos y la Y no tiene rango.
    bounds = focus_bounds(_summary(), _traces())
    assert bounds["x"][0] <= 0.0
    assert bounds["x"][1] >= 50.0
    assert bounds["y"][1] - bounds["y"][0] >= 1.0
    assert all(np.isfinite(v) for pair in bounds.values() for v in pair)


def test_drillhole_figure_focus_sets_manual_ranges() -> None:
    bounds = {"x": (0.0, 100.0), "y": (-10.0, 10.0), "z": (80.0, 110.0)}
    fig = drillhole_figure(
        _segments(), _traces(), _summary(), color_by="au", colors=COLORS, bounds=bounds
    )
    scene = fig.layout.scene
    assert scene.aspectmode == "manual"
    assert tuple(scene.xaxis.range) == (0.0, 100.0)
    assert scene.aspectratio.x == pytest.approx(1.0)
    assert scene.aspectratio.y == pytest.approx(0.2)


def test_core_log_figure_marks_censored_grades() -> None:
    fig = core_log_figure(_segments(), "A", colors=COLORS, cutoff_gpt=0.5)
    grade = next(t for t in fig.data if t.xaxis == "x2")
    labels = [str(row[3]) for row in grade.customdata]
    assert labels == ["bajo el límite de detección", "1.500 g/t"]
    assert isinstance(grade.customdata[1][1], float)  # profundidades numéricas para el formato


def test_core_log_figure_hole_without_assays_or_rock() -> None:
    segments = _segments().assign(au_gpt=np.nan, domain=None)
    fig = core_log_figure(segments, "A", colors=COLORS, cutoff_gpt=0.5)
    assert [t.xaxis for t in fig.data] == ["x2"]


def test_core_log_figure_unknown_hole() -> None:
    with pytest.raises(ValueError, match="ZZ"):
        core_log_figure(_segments(), "ZZ", colors=COLORS, cutoff_gpt=0.5)


def test_richest_hole_has_most_metres_above_cutoff() -> None:
    assert richest_hole(_segments(), cutoff_gpt=0.2) == "B"  # B: 10 m a 0.3; A: 4 m a 1.5
    assert richest_hole(_segments(), cutoff_gpt=1.0) == "A"
    assert richest_hole(_segments(), cutoff_gpt=100.0) is None


def test_focus_bounds_without_matching_traces_frames_everything() -> None:
    collars = _summary().assign(hole_id=["X", "Y"])
    bounds = focus_bounds(collars, _traces())
    assert bounds["z"][0] <= 90.0
    assert bounds["z"][1] >= 100.0
