"""Visor 3D de sondajes: trazas coloreadas por ley de Au o por dominio, filtros y registro."""

from typing import Final

import streamlit as st
import ui

from minetwin.economics.plan_io import SENSITIVITY_SCENARIO
from minetwin.viz.block_model3d import BLOCK_LAYERS, OK_FILTERED, BlockLayer
from minetwin.viz.drillholes3d import (
    ColorBy,
    ViewerFilter,
    core_log_figure,
    filter_segments,
    richest_hole,
    selection_summary,
)
from minetwin.viz.solids import solids_help

GRADE_STEPS: Final = (0.0, 0.1, 0.3, 0.5, 1.0, 3.0, 10.0)
BLOCK_GRADES: Final = (0.0, 0.3, 0.5, 1.0, 3.0)
BLOCK_PROBABILITIES: Final = (0.1, 0.3, 0.5, 0.7, 0.9)
HIDDEN: Final = "Oculto"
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
solids_version = ui.solids_version(root)
available_solids = list(ui.solids(root, solids_version))
blocks_version = ui.estimation_version(root)  # 0 si no hay modelo de bloques (`make kriging`)
plan_version = ui.plan_version(root)  # 0 si no hay plan minero (`make plan`)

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
        "de collares con coordenadas sospechosas (regla Q12 de calidad). Esa serie se "
        "muestra, pero no entra a los sólidos ni a la estimación.",
    )
    solid_choice = (
        st.pills(
            "Sólidos de dominio",
            available_solids,
            selection_mode="multi",
            default=available_solids[:1],  # el primer dominio de configs/domains.yaml (BX)
            key="solids",
            help=solids_help(ui.domains_config(root)),
        )
        if available_solids
        else []
    )
    block_layer: BlockLayer | None = None
    block_threshold = 0.0
    if block_layers := ui.block_layers(root, blocks_version):
        block_labels = {BLOCK_LAYERS[key]: key for key in block_layers}
        chosen_label = st.selectbox(
            "Modelo de bloques",
            [HIDDEN, *block_labels],
            key="blocks",
            help="Celdas de 20 m con la media de sus bloques de 10 × 10 × 5 m. Es solo visual: "
            "toneladas y leyes salen de los bloques. P10, P50 y P90 son percentiles entre las "
            "realizaciones de la simulación.",
        )
        block_layer = block_labels.get(chosen_label)
        if block_layer == "sgs_prob":
            block_threshold = st.select_slider(
                f"Probabilidad mínima de superar {cutoff:g} g/t",
                options=BLOCK_PROBABILITIES,
                value=0.5,
                format_func=lambda v: f"{100 * v:.0f} %",
                key="block_probability",
            )
        elif block_layer is not None:
            block_threshold = st.select_slider(
                "Ley OK mínima de los bloques"
                if block_layer in OK_FILTERED
                else "Ley mínima de los bloques",
                options=BLOCK_GRADES,
                value=0.5,
                format_func=lambda v: "todas" if v == 0 else f"{v:g} g/t",
                key="block_grade",
            )
    show_pit = (
        plan_version > 0
        and f"{SENSITIVITY_SCENARIO}_m" in ui.plan_tables(root, plan_version)["surface"]
        and st.toggle(
            "Rajo por fases",
            key="pit",
            help="Rajo final del plan de mayor VAN, con las leyes medias de la simulación. Más "
            "claro es más temprano. Detalle en la página Plan y VAN.",
        )
    )
    min_au = st.select_slider(
        "Ley mínima de Au",
        options=GRADE_STEPS,
        value=0.0,
        format_func=lambda v: "todas" if v == 0 else f"{v:g} g/t",
        key="min_au",
    )

# Con todas las opciones marcadas no se filtra: así no se pierden los tramos sin litología.
campaign_key = None if set(campaigns or ()) == set(data.campaigns) else tuple(sorted(campaigns))
domain_key = None if set(domains or ()) == set(data.colors) else tuple(sorted(domains))
viewer_filter = ViewerFilter(
    campaigns=None if campaign_key is None else frozenset(campaign_key),
    domains=None if domain_key is None else frozenset(domain_key),
    min_au_gpt=float(min_au),
)
selected = filter_segments(data.segments, viewer_filter)
summary = selection_summary(selected, cutoff)

st.title("Visor de sondajes")
st.html(
    f'<p class="mt-lede">{len(data.collars)} sondajes de un proyecto aurífero con firma Au-Ag-As, '
    "desurveyados por curvatura mínima. Gira la escena con el mouse, acerca con la rueda y pasa "
    "sobre un tramo para ver su ley, profundidad y dominio. Los sólidos muestran los dominios de "
    "estimación modelados entre sondajes; el modelo de bloques, la ley estimada y su "
    "incertidumbre.</p>"
)

figure = ui.scene_figure(
    root,
    COLOR_MODES[mode or "Ley de Au"],
    campaign_key,
    domain_key,
    float(min_au),
    frame != FRAMES[1],
    tuple(d for d in available_solids if d in (solid_choice or ())),
    solids_version,
    block_layer,
    float(block_threshold),
    blocks_version,
    SENSITIVITY_SCENARIO if show_pit else None,
    plan_version,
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


@st.fragment
def core_log(default: str) -> None:
    """Registro del sondaje: cambiar de sondaje no vuelve a correr la escena 3D."""
    st.subheader("Registro del sondaje")
    holes = sorted(data.collars["hole_id"].astype(str))
    hole = st.selectbox(
        "Sondaje",
        holes,
        index=holes.index(default),
        help="Al abrir la página se muestra el sondaje con más metros sobre la ley de corte.",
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


core_log(richest_hole(data.segments, cutoff) or sorted(data.collars["hole_id"].astype(str))[0])
ui.page_footer()
