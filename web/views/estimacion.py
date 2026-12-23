"""Página "Estimación": plantas y secciones del modelo de bloques por kriging (tarea 4.2)."""

from typing import Final

import streamlit as st
import ui

from minetwin.viz.estimation import (
    LAYERS,
    VIEWS,
    Layer,
    View,
    available_layers,
    slice_figure,
    slice_levels,
)


def _number(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", " ")


ui.apply_style()
root = str(ui.project_root())
try:
    tables = ui.estimation_tables(root, ui.estimation_version(root))
except FileNotFoundError as exc:
    st.error(f"Falta el modelo de bloques. {exc}")
    st.stop()
config = ui.kriging_config(root)
blocks, summary, composites = tables["blocks"], tables["summary"], tables["composites"]
estimated = summary[summary["estimated_blocks"] > 0]
if estimated.empty:
    st.info("Ningún dominio tiene modelo de variograma: no hay bloques estimados que mostrar.")
    ui.page_footer()
    st.stop()

st.title("Estimación")
bx, by, bz = config.block_size_m
st.html(
    '<p class="mt-lede">Ley de Au de cada bloque de '
    f"{bx:g} × {by:g} × {bz:g} m estimada por kriging ordinario (OK) y simple (SK) con los "
    "compósitos de su dominio. Los puntos son los compósitos a menos de medio bloque del plano, "
    "con la misma escala de color.</p>"
)
volume = float((summary["estimated_blocks"] * bx * by * bz).sum())
ok_gpt = float(
    (estimated["ok_mean"] * estimated["estimated_blocks"]).sum()
    / estimated["estimated_blocks"].sum()
    / 1000.0
)
efficiency = float(
    (estimated["mean_efficiency"] * estimated["estimated_blocks"]).sum()
    / estimated["estimated_blocks"].sum()
)
ui.figures(
    [
        (_number(float(summary["estimated_blocks"].sum())), "", "bloques estimados"),
        (_number(volume / 1e6, 0), "Mm³", "volumen estimado"),
        (f"{ok_gpt:.2f}", "g/t", "Au medio OK (sin ley de corte)"),
        (f"{efficiency:.2f}", "", "eficiencia media de kriging"),
    ]
)

VIEW_LABELS: Final = {spec.label: key for key, spec in VIEWS.items()}
LAYER_LABELS: Final = {LAYERS[key]: key for key in available_layers(blocks)}
domains = list(estimated["domain"])
c1, c2 = st.columns([2, 3])
with c1:
    view_label = st.segmented_control("Vista", list(VIEW_LABELS), default="Planta", key="view")
with c2:
    layer_label = st.selectbox("Capa", list(LAYER_LABELS), index=0, key="layer")
chosen = st.multiselect("Dominios", domains, default=domains, key="domains")
view: View = VIEW_LABELS[view_label or "Planta"]
layer: Layer = LAYER_LABELS[layer_label or "Ley OK"]
levels = slice_levels(blocks, view)
spec = VIEWS[view]
unit = "msnm" if spec.fixed_coord == "z" else "m"
name = {"z": "Cota", "x": "Este", "y": "Norte"}[spec.fixed_coord]
# Por omisión, el corte con más bloques estimados.
start = int(levels["index"].to_numpy()[levels["estimated"].to_numpy().argmax()])
coords = dict(zip(levels["index"].astype(int), levels["coord"], strict=True))
index = st.select_slider(
    f"{name} del corte ({unit})",
    options=list(coords),
    value=start,
    format_func=lambda i: _number(float(coords[i])),
    key=f"slice-{view}",
)
notes = {
    "ok": "Escala logarítmica de oro: gris = ley baja, oro claro = ley alta.",
    "sk": "SK usa la media desagrupada del dominio: lejos de los datos tiende a ella.",
    "std": "σ OK: desviación estándar del kriging ordinario (g/t); más clara = más incertidumbre.",
    "efficiency": "Eficiencia de kriging: azul = bloque bien informado; rojo = extrapolado "
    "(eficiencia negativa).",
    "etype": "E-type del kriging de indicadores: ley esperada de la distribución local de "
    "cada bloque, menos sensible a las leyes extremas que el OK.",
    "prob": f"Probabilidad de que el bloque supere la ley de corte del proyecto "
    f"({ui.cutoff_gpt(root):g} g/t), según el kriging de indicadores.",
    "sgs_p50": "Mediana de las realizaciones de la simulación gaussiana secuencial.",
    "sgs_range": "Ancho de la incertidumbre del bloque entre realizaciones (P90 − P10, g/t): más "
    "claro = más incierto.",
    "category": "Categoría por distancia a los sondajes, sondajes usados e incertidumbre de la "
    "simulación; más claro = más confianza. Criterios en la página Recursos.",
    "arsenic": "As por kriging ordinario (ppm), escala logarítmica: más claro = más As. Donde el "
    "kriging no llega se usa la media del dominio.",
    "recovery": "Recuperación metalúrgica de Au supuesta según el As del bloque: más clara "
    "= mejor. No hay ensayos; ver la página Geometalurgia.",
    "penalty": "Penalidad por As en USD por tonelada de mineral tratado: más clara = más cara.",
    "sgs_prob": f"Fracción de realizaciones en que el bloque supera la ley de corte "
    f"({ui.cutoff_gpt(root):g} g/t).",
}
st.html(f'<p class="mt-hole">{notes[layer]}</p>')
st.plotly_chart(
    slice_figure(
        blocks,
        composites,
        view,
        int(index),
        layer,
        config.block_size_m,
        chosen,
        # La planta es alargada en N-S (línea de sondajes de 2008 hacia el norte).
        height=900 if view == "plan" else 560,
    ),
    width="stretch",
    config={"displaylogo": False},
    key="slice",
)

st.subheader("Resumen por dominio")
table = summary.assign(
    volume_mm3=summary["volume_m3"] / 1e6,
    composite_gpt=summary["composite_mean"] / 1000,
    declustered_gpt=summary["declustered_mean"] / 1000,
    ok_gpt=summary["ok_mean"] / 1000,
    sk_gpt=summary["sk_mean"] / 1000,
)[
    [
        "domain",
        "estimated_blocks",
        "volume_mm3",
        "composites",
        "composite_gpt",
        "declustered_gpt",
        "ok_gpt",
        "sk_gpt",
        "mean_efficiency",
        "mean_slope",
    ]
]
st.dataframe(
    table,
    hide_index=True,
    width="stretch",
    column_config={
        "domain": "Dominio",
        "estimated_blocks": st.column_config.NumberColumn("Bloques", format="%d"),
        "volume_mm3": st.column_config.NumberColumn("Mm³", format="%.1f"),
        "composites": st.column_config.NumberColumn("Comp.", format="%d"),
        "composite_gpt": st.column_config.NumberColumn("Comp. (g/t)", format="%.3f"),
        "declustered_gpt": st.column_config.NumberColumn("Desagr. (g/t)", format="%.3f"),
        "ok_gpt": st.column_config.NumberColumn("OK (g/t)", format="%.3f"),
        "sk_gpt": st.column_config.NumberColumn("SK (g/t)", format="%.3f"),
        "mean_efficiency": st.column_config.NumberColumn("Eficiencia", format="%.2f"),
        "mean_slope": st.column_config.NumberColumn("Pendiente", format="%.2f"),
    },
)
st.html(
    '<p class="mt-hole">La media OK difiere de la desagrupada porque los bloques cubren todo el '
    "sólido (también lejos de las muestras) y los compósitos se agrupan donde hay ley; la "
    "validación del modelo (4.3) lo revisa. Detalle en <code>reports/estimacion.md</code>.</p>"
)
ui.page_footer()
