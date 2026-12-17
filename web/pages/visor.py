"""Visor 3D de sondajes: trazas coloreadas por ley de Au o por dominio, filtros y registro."""

from typing import Final

import streamlit as st
import ui

from minetwin.viz.drillholes3d import (
    ColorBy,
    ViewerFilter,
    core_log_figure,
    drillhole_figure,
    filter_segments,
    focus_bounds,
    richest_hole,
    selection_summary,
)

GRADE_STEPS: Final = (0.0, 0.1, 0.3, 0.5, 1.0, 3.0, 10.0)
COLOR_MODES: Final[dict[str, ColorBy]] = {"Ley de Au": "au", "Dominio": "domain"}
FRAMES: Final = ("Núcleo", "Todo")


def _number(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", " ")


ui.apply_style()
root = str(ui.project_root())
try:
    data = ui.viewer_data(root)
except FileNotFoundError as exc:
    st.error(f"Faltan las tablas del visor. {exc}")
    st.stop()
cutoff = ui.cutoff_gpt(root)

with st.sidebar:
    mode = st.segmented_control("Colorear por", list(COLOR_MODES), default="Ley de Au", key="mode")
    campaigns = st.pills(
        "Campañas",
        list(data.campaigns),
        selection_mode="multi",
        default=list(data.campaigns),
        key="campaigns",
    )
    domains = st.pills(
        "Dominios",
        list(data.colors),
        selection_mode="multi",
        default=list(data.colors),
        key="domains",
    )
    frame = st.segmented_control(
        "Encuadre",
        list(FRAMES),
        default=FRAMES[0],
        key="frame",
        help="El núcleo deja fuera de cuadro los pocos sondajes alejados del resto, como la serie "
        "de collares con coordenadas sospechosas (regla Q12 de calidad).",
    )
    min_au = st.select_slider(
        "Ley mínima de Au",
        options=GRADE_STEPS,
        value=0.0,
        format_func=lambda v: "todas" if v == 0 else f"{v:g} g/t",
        key="min_au",
    )
ui.sidebar_footer()

viewer_filter = ViewerFilter(
    campaigns=frozenset(campaigns or ()),
    domains=frozenset(domains or ()),
    min_au_gpt=float(min_au),
)
selected = filter_segments(data.segments, viewer_filter)
summary = selection_summary(selected, cutoff)

st.title("Visor de sondajes")
st.html(
    '<p class="mt-lede">264 sondajes de un proyecto aurífero con firma Au-Ag-As, desurveyados por '
    "curvatura mínima. Gira la escena con el mouse, acerca con la rueda y pasa sobre un tramo "
    "para ver su ley, profundidad y dominio.</p>"
)

bounds = focus_bounds(data.traces) if frame != FRAMES[1] else None
figure = drillhole_figure(
    selected, data.traces, data.collars, COLOR_MODES[mode or "Ley de Au"], data.colors, bounds
)
st.plotly_chart(figure, width="stretch", config={"displaylogo": False}, key="scene")

au = "—" if summary.au_wavg_gpt != summary.au_wavg_gpt else _number(summary.au_wavg_gpt, 2)
ui.figures(
    [
        (_number(summary.holes), "", "sondajes en la selección"),
        (_number(summary.assayed_m), "m", "ensayados"),
        (_number(summary.metres_above_cutoff), "m", f"con Au de {cutoff:g} g/t o más"),
        (au, "g/t", "Au medio ponderado por largo"),
    ]
)

st.subheader("Registro del sondaje")
holes = sorted(data.collars["hole_id"].astype(str))
default = richest_hole(selected, cutoff) or holes[0]
hole = st.selectbox(
    "Sondaje",
    holes,
    index=holes.index(default),
    help="Por defecto, el sondaje de la selección con más metros sobre la ley de corte.",
    key="hole",
)
collar = data.collars[data.collars["hole_id"] == hole].to_dict("records")[0]
st.html(
    f'<p class="mt-hole">Campaña {int(collar["campaign"])}, '
    f"{_number(float(collar['max_depth_m']), 1)} m de largo, dominio principal "
    f"{collar['main_domain']}. La línea punteada marca la ley de corte de {cutoff:g} g/t.</p>"
)
st.plotly_chart(
    core_log_figure(data.segments, hole, data.colors, cutoff),
    width="stretch",
    config={"displaylogo": False},
    key="core_log",
)
