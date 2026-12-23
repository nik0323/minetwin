"""Página "Rajo": valor de bloque y límite óptimo del rajo por pseudoflow (tarea 6.2)."""

import math
from typing import Final

import pandas as pd
import streamlit as st
import ui

from minetwin.economics.pit_io import SCENARIO_LABELS
from minetwin.viz.estimation import VIEWS, View, slice_figure, slice_levels
from minetwin.viz.pit import add_pit_lines, pit_scene_figure, sensitivity_figure

CHART: Final = {"displaylogo": False, "displayModeBar": False}
GRADES: Final = {"Simulación": "sgs", "Kriging": "ok"}


def _number(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", " ") if math.isfinite(value) else "—"


ui.apply_style()
root = str(ui.project_root())
try:
    tables = ui.pit_tables(root, ui.pit_version(root))
except FileNotFoundError as exc:
    st.error(f"Faltan las tablas del rajo. {exc}")
    st.stop()
economics, geomet = ui.economics_config(root), ui.geomet_config(root)
scenarios, surface = tables["scenarios"], tables["surface"]

st.title("Rajo")
st.html(
    '<p class="mt-lede">Qué material conviene sacar: el rajo de mayor valor que respeta el talud, '
    "calculado bloque a bloque con el oro recuperable, los costos y la penalidad por arsénico.</p>"
)
st.warning(
    f"**{ui.DISCLAIMER}.** No es el valor del proyecto: no descuenta el tiempo ni resta la "
    "inversión. Precio, costos, talud y terreno son supuestos, y todo el recurso es Inferido.",
    icon=":material/info:",
)
if not (scenarios["total_t"] > 0).any():
    st.info("Ningún rajo paga su desmonte con estos supuestos.")
    ui.page_footer()
    st.stop()

c1, c2 = st.columns([2, 3], vertical_alignment="bottom")
with c1:
    grade_label = st.segmented_control(
        "Leyes de diseño", list(GRADES), default="Simulación", key="grade"
    )
with c2:
    unsaleable = st.toggle(
        "Sin vender el As alto",
        help="El material cuyo concentrado tendría más de "
        f"{geomet.penalty.case_by_case_pct:g} % de As va a botadero. Sin marcar, paga una "
        "penalidad.",
        key="unsaleable",
    )
source = GRADES[grade_label or "Simulación"]
scenario = f"{source}_as" if unsaleable else source
row = scenarios[scenarios["scenario"] == scenario].to_dict("records")[0]
ui.figures(
    [
        (
            _number(float(row["ore_t"]) / 1e6),
            "Mt",
            f"de mineral, con {_number(float(row['au_gpt']), 2)} g/t Au según "
            + ("el kriging" if source == "ok" else "la simulación"),
        ),
        (_number(float(row["strip_ratio"]), 1), "", "toneladas de estéril por cada una de mineral"),
        (
            _number(float(row["recovered_ounces_p50"]) / 1e3),
            "koz",
            f"recuperables, P50 (P10–P90: {_number(float(row['recovered_ounces_p10']) / 1e3)} a "
            f"{_number(float(row['recovered_ounces_p90']) / 1e3)})",
        ),
        (
            _number(float(row["value_p50_usd"]) / 1e6),
            "MUSD",
            f"sin descontar ni restar inversión, P50 (P10–P90: "
            f"{_number(float(row['value_p10_usd']) / 1e6)} a "
            f"{_number(float(row['value_p90_usd']) / 1e6)})",
        ),
    ]
)
st.html(
    '<p class="mt-hole">Onzas y valor evalúan este mismo rajo con cada realización de la '
    "simulación. La banda mide solo la variabilidad del Au, no el precio ni los demás "
    "supuestos."
    + (
        " Con las leyes del kriging, el mismo rajo daría "
        f"{_number(float(row['recovered_ounces']) / 1e3)} koz y "
        f"{_number(float(row['value_usd']) / 1e6)} MUSD."
        if source == "ok"
        else ""
    )
    + "</p>"
)

st.subheader("El rajo sobre el terreno")
st.html(
    f'<p class="mt-hole">Hasta {_number(float(row["max_depth_m"]))} m de profundidad y '
    f"{_number(float(row['area_m2']) / 1e4)} ha. Líneas cada 50 m de cota. El terreno se interpoló "
    "desde los sondajes: no hay topografía. El encuadre deja fuera los rajos aislados más "
    "chicos.</p>"
)
st.plotly_chart(
    pit_scene_figure(surface, scenario), width="stretch", config={"displaylogo": False}, key="pit"
)

st.subheader("En sección")
try:
    tables_3d = ui.estimation_tables(root, ui.estimation_version(root))
except FileNotFoundError as exc:
    st.error(f"Falta el modelo de bloques. {exc}")
    st.stop()
st.html(
    '<p class="mt-hole">Ley de Au del kriging y los rajos con el As penalizado. Los bloques sobre '
    "la línea del terreno no existen para el rajo.</p>"
)
blocks = tables_3d["blocks"]
VIEW_LABELS: Final = {VIEWS[key].label: key for key in ("ew", "ns")}
DEFAULT_VIEW: Final = VIEWS["ew"].label
view_label = st.segmented_control("Vista", list(VIEW_LABELS), default=DEFAULT_VIEW, key="view")
view: View = VIEW_LABELS[view_label or DEFAULT_VIEW]
spec = VIEWS[view]
levels = slice_levels(blocks, view)
coords = dict(zip(levels["index"].astype(int), levels["coord"], strict=True))
# Parte en el corte con más excavación.
dug = (surface["terrain_m"] - surface["sgs_m"]).groupby(surface[spec.fixed_coord]).sum()
deepest = dug.index.to_numpy(dtype=float)[dug.to_numpy().argmax()]
start = min(coords, key=lambda i: abs(float(coords[i]) - float(deepest)))
name = {"x": "Este (m)", "y": "Norte (m)"}[spec.fixed_coord]
index = st.select_slider(
    f"{name} del corte",
    options=list(coords),
    value=start,
    format_func=lambda i: _number(float(coords[i])),
    key=f"slice-{view}",
)
st.plotly_chart(
    add_pit_lines(
        slice_figure(
            blocks,
            tables_3d["composites"],
            view,
            int(index),
            "ok",
            ui.kriging_config(root).block_size_m,
            height=480,
            show_composites=False,
        ),
        surface,
        view,
        float(coords[int(index)]),
    ),
    width="stretch",
    config={"displaylogo": False},
    key="section",
)

st.subheader("Los cuatro rajos")
st.html(
    '<p class="mt-hole">Sin poder vender el As alto se pierde la parte más rica. Es un extremo: '
    "mezclar podría salvar una parte. Las leyes, onzas y valores son los de diseño de cada "
    "rajo. La simulación da menos que en Recursos porque aquí cada bloque se destina una sola vez, "
    "con su ley media, y no conociendo la ley de cada realización.</p>"
)
NUM: Final = st.column_config.NumberColumn
st.dataframe(
    pd.DataFrame(
        {
            "name": scenarios["scenario"].map(SCENARIO_LABELS),
            "ore": scenarios["ore_t"] / 1e6,
            "strip": scenarios["strip_ratio"],
            "au": scenarios["au_gpt"],
            "ounces": scenarios["recovered_ounces"] / 1e3,
            "value": scenarios["value_usd"] / 1e6,
            "arsenic": scenarios["as_concentrate_pct"],
        }
    ),
    hide_index=True,
    width="stretch",
    column_config={
        "name": "Rajo",
        "ore": NUM("Mineral (Mt)", format="%.0f"),
        "strip": NUM("Estéril/mineral", format="%.1f"),
        "au": NUM("Au (g/t)", format="%.2f"),
        "ounces": NUM("koz recuperables", format="%.0f"),
        "value": NUM("Valor (MUSD)", format="%.0f"),
        "arsenic": NUM("As del concentrado (%)", format="%.2f"),
    },
)

st.subheader("Si los supuestos fueran otros")
base = scenarios[scenarios["scenario"] == source].to_dict("records")[0]
st.html(
    '<p class="mt-hole">Cada barra cambia un solo supuesto y vuelve a optimizar el rajo, con el As '
    f"penalizado. Parte de {_number(float(base['value_usd']) / 1e6)} MUSD con el oro a "
    f"{_number(economics.revenue.price_usd_oz)} USD/oz.</p>"
)
st.plotly_chart(
    sensitivity_figure(tables["sensitivity"], source, economics),
    width="stretch",
    config=CHART,
    key="sensitivity",
)
st.html(
    '<p class="mt-hole">Fuentes y supuestos en <code>configs/economics.yaml</code>; método y '
    "tablas completas en <code>reports/rajo.md</code>.</p>"
)
ui.page_footer()
