"""Página "Geometalurgia": recuperación de Au, efecto del As y penalidad (tarea 6.1)."""

import math
from typing import Final

import pandas as pd
import streamlit as st
import ui

from minetwin.block_model.resources_io import TOTAL
from minetwin.viz.estimation import GEOMET_LAYERS, LAYERS, VIEWS, View, slice_figure, slice_levels
from minetwin.viz.geomet import arsenic_bins_figure, recoverable_figure, recovery_figure

ALL: Final = "Todos"
CHART: Final = {"displaylogo": False, "displayModeBar": False}


def _number(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", " ") if math.isfinite(value) else "—"


ui.apply_style()
root = str(ui.project_root())
try:
    tables = ui.geomet_tables(root, ui.geomet_version(root))
except FileNotFoundError as exc:
    st.error(f"Faltan las tablas de geometalurgia. {exc}")
    st.stop()
summary, config, cutoff = tables["summary"], ui.geomet_config(root), ui.cutoff_gpt(root)
if summary.empty:
    st.info("No hay bloques clasificados con Au y As.")
    ui.page_footer()
    st.stop()

st.title("Geometalurgia")
st.html(
    '<p class="mt-lede">Cuánto del oro contenido se podría recuperar y cuánto cuesta el arsénico. '
    "En este depósito el As sube con el Au, así que castiga sobre todo al material más rico.</p>"
)
st.warning(
    f"**{ui.DISCLAIMER}.** No hay ensayos metalúrgicos: la curva de recuperación y el balance del "
    "concentrado son supuestos. Sirven para ver la forma del problema, no para comprometer onzas.",
    icon=":material/info:",
)
domains = [d for d in summary["domain"].unique() if d != TOTAL]
label = st.pills("Dominio", [ALL, *domains], default=ALL, key="domain") or ALL
domain = TOTAL if label == ALL else label
at_cutoff = summary[(summary["cutoff_gpt"] - cutoff).abs() < 1e-9]
row = at_cutoff[at_cutoff["domain"] == domain].to_dict("records")[0]
p10, p50, p90 = (float(row[f"recovered_ounces_{p}"]) / 1e3 for p in ("p10", "p50", "p90"))
recovery, arsenic = float(row["recovery_p50"]), float(row["as_ppm_p50"])
ui.figures(
    [
        (_number(100 * recovery, 1), "%", "del Au contenido se recupera (P50)"),
        (
            _number(p50),
            "koz",
            f"recuperables P50 (P10–P90: {_number(p10)} a {_number(p90)})",
        ),
        (_number(arsenic), "ppm", "As medio (P50)"),
        (_number(float(row["penalty_usd_t_p50"]), 2), "USD/t", "penalidad por As (P50)"),
    ]
)
st.html(
    f'<p class="mt-hole">Bloques clasificados sobre {cutoff:g} g/t Au. La banda mide solo la '
    "variabilidad del Au: el As de cada bloque es el mismo en todas las realizaciones. Donde una "
    "realización sube el Au, el As no lo acompaña y la recuperación simulada sale algo optimista: "
    f"con el kriging es {_number(100 * float(row['recovery_ok']), 1)} %, con As medio de "
    f"{_number(float(row['as_ppm_ok']))} ppm.</p>"
)

left, right = st.columns([2, 3])
with left:
    st.subheader("Recuperación supuesta")
    st.html(
        f'<p class="mt-hole">Bajo {config.recovery.as_ref_ppm:g} ppm el As no afecta. Desde ahí se '
        f"pierden {100 * config.recovery.slope_per_decade:g} puntos cada vez que el As se "
        "multiplica por 10.</p>"
    )
    st.plotly_chart(
        recovery_figure(config.recovery, arsenic), width="stretch", config=CHART, key="curve"
    )
with right:
    st.subheader("Dónde está el oro según su As")
    st.html(
        f'<p class="mt-hole">Kriging (OK), sobre {cutoff:g} g/t. La barra completa son las onzas '
        "contenidas.</p>"
    )
    st.plotly_chart(
        arsenic_bins_figure(tables["bins"], domain), width="stretch", config=CHART, key="bins"
    )

st.subheader("Onzas recuperables según la ley de corte")
st.plotly_chart(
    recoverable_figure(summary, domain, cutoff), width="stretch", config=CHART, key="ounces"
)

st.subheader("En el depósito")
try:
    tables_3d = ui.estimation_tables(root, ui.estimation_version(root))
except FileNotFoundError as exc:
    st.error(f"Falta el modelo de bloques. {exc}")
    st.stop()
blocks = tables_3d["blocks"]
LAYER_LABELS: Final = {LAYERS[key]: key for key in GEOMET_LAYERS}
VIEW_LABELS: Final = {spec.label: key for key, spec in VIEWS.items()}
DEFAULT_LAYER, DEFAULT_VIEW = LAYERS["arsenic"], VIEWS["ew"].label
c1, c2 = st.columns([3, 2])
with c1:
    layer_label = st.segmented_control(
        "Capa", list(LAYER_LABELS), default=DEFAULT_LAYER, key="layer"
    )
with c2:
    view_label = st.segmented_control("Vista", list(VIEW_LABELS), default=DEFAULT_VIEW, key="view")
view: View = VIEW_LABELS[view_label or DEFAULT_VIEW]
spec = VIEWS[view]
levels = slice_levels(blocks, view)
coords = dict(zip(levels["index"].astype(int), levels["coord"], strict=True))
start = int(levels["index"].to_numpy()[levels["estimated"].to_numpy().argmax()])
name = {"z": "Cota (msnm)", "x": "Este (m)", "y": "Norte (m)"}[spec.fixed_coord]
index = st.select_slider(
    f"{name} del corte",
    options=list(coords),
    value=start,
    format_func=lambda i: _number(float(coords[i])),
    key=f"slice-{view}",
)
st.plotly_chart(
    slice_figure(
        blocks,
        tables_3d["composites"],
        view,
        int(index),
        LAYER_LABELS[layer_label or DEFAULT_LAYER],
        ui.kriging_config(root).block_size_m,
        None if domain == TOTAL else [domain],
        height=900 if view == "plan" else 520,
        show_composites=False,
    ),
    width="stretch",
    config={"displaylogo": False},
    key="slice",
)

st.subheader("Por dominio")
NUM: Final = st.column_config.NumberColumn
st.dataframe(
    pd.DataFrame(
        {
            "domain": at_cutoff["domain"].replace(TOTAL, ALL),
            "as_ppm": at_cutoff["as_ppm_p50"],
            "recovery": 100 * at_cutoff["recovery_p50"],
            "contained": at_cutoff["ounces_p50"] / 1e3,
            "recovered": at_cutoff["recovered_ounces_p50"] / 1e3,
            "contained_ok": at_cutoff["ounces_ok"] / 1e3,
            "recovered_ok": at_cutoff["recovered_ounces_ok"] / 1e3,
            "penalty": at_cutoff["penalty_usd_t_p50"],
        }
    ),
    hide_index=True,
    width="stretch",
    column_config={
        "domain": "Dominio",
        "as_ppm": NUM("As (ppm)", format="%.0f"),
        "recovery": NUM("Rec. (%)", format="%.1f"),
        "contained": NUM("koz cont. P50", format="%.0f"),
        "recovered": NUM("koz rec. P50", format="%.0f"),
        "contained_ok": NUM("koz cont. OK", format="%.0f"),
        "recovered_ok": NUM("koz rec. OK", format="%.0f"),
        "penalty": NUM("USD/t", format="%.2f"),
    },
)

st.subheader("Si la curva fuera otra")
st.html(
    '<p class="mt-hole">La pendiente es el supuesto que más pesa y no tiene ensayos detrás. Total '
    f"del depósito sobre {cutoff:g} g/t.</p>"
)
sensitivity = tables["sensitivity"]
st.dataframe(
    pd.DataFrame(
        {
            "slope": [
                f"{100 * s:g}" + (" (vigente)" if current else "")
                for s, current in zip(
                    sensitivity["slope_per_decade"], sensitivity["current"], strict=True
                )
            ],
            "recovery": 100 * sensitivity["recovery_ok"],
            "ok": sensitivity["recovered_ounces_ok"] / 1e3,
            "p10": sensitivity["recovered_ounces_p10"] / 1e3,
            "p50": sensitivity["recovered_ounces_p50"] / 1e3,
            "p90": sensitivity["recovered_ounces_p90"] / 1e3,
        }
    ),
    hide_index=True,
    width="stretch",
    column_config={
        "slope": "Puntos por década de As",
        "recovery": NUM("Rec. OK (%)", format="%.1f"),
        "ok": NUM("koz OK", format="%.0f"),
        "p10": NUM("koz P10", format="%.0f"),
        "p50": NUM("koz P50", format="%.0f"),
        "p90": NUM("koz P90", format="%.0f"),
    },
)
penalty = config.penalty
st.html(
    f'<p class="mt-hole">La penalidad supone vender un concentrado con el '
    f"{100 * penalty.mass_pull:g} % de la masa y pagar {penalty.usd_per_step:.2f} USD por tonelada "
    f"de concentrado por cada {penalty.step_pct:g} % de As sobre {penalty.threshold_pct:g} %. "
    f"Sobre {penalty.case_by_case_pct:g} % de As se negocia caso a caso, así que ahí es optimista. "
    "Detalle y fuentes en <code>reports/geometalurgia.md</code> y "
    "<code>configs/geomet.yaml</code>.</p>"
)
ui.page_footer()
