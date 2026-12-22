"""Página "Recursos": inventario clasificado y curvas tonelaje-ley con bandas (tarea 5.3)."""

import math
from typing import Final

import pandas as pd
import streamlit as st
import ui

from minetwin.block_model.resources_io import CLASS_GROUPS, TOTAL
from minetwin.viz.resources import (
    OK_COLOR,
    PANELS,
    SGS_BAND,
    SGS_COLOR,
    grade_tonnage_figure,
    probability_figure,
)

ALL: Final = "Todos"
DEFAULT: Final = "Clasificado"


def _number(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", " ")


ui.apply_style()
root = str(ui.project_root())
try:
    tables = ui.resources_tables(root, ui.resources_version(root))
except FileNotFoundError as exc:
    st.error(f"Faltan las tablas de recursos. {exc}")
    st.stop()
summary = tables["summary"]
if summary.empty:
    st.info("No hay bloques simulados: ningún dominio tiene variograma y muestras suficientes.")
    ui.page_footer()
    st.stop()
project_cutoff = ui.cutoff_gpt(root)

st.title("Recursos")
st.html(
    '<p class="mt-lede">Cuánto material hay sobre una ley de corte, con qué ley y cuántas onzas. '
    "La banda va del percentil 10 al 90 de las realizaciones de la simulación.</p>"
)
st.warning(
    f"**{ui.DISCLAIMER}.** Inventario sin pit ni economía, con densidades supuestas. La banda mide "
    "solo la variabilidad de la ley: no incluye el error de la densidad, de los sólidos ni del "
    "variograma, así que la incertidumbre real es mayor.",
    icon=":material/info:",
)

domains = [d for d in summary["domain"].unique() if d != TOTAL]
left, right = st.columns([2, 3])
with left:
    domain_label = st.pills("Dominio", [ALL, *domains], default=ALL, key="domain") or ALL
with right:
    cutoffs = sorted(float(c) for c in summary["cutoff_gpt"].unique())
    cutoff = st.select_slider(
        "Ley de corte (g/t Au)",
        options=cutoffs,
        value=min(cutoffs, key=lambda c: abs(c - project_cutoff)),
        format_func=lambda v: f"{v:g}",
        key="cutoff",
    )
category = (
    st.segmented_control("Categoría", list(CLASS_GROUPS), default=DEFAULT, key="category")
    or DEFAULT
)
domain = TOTAL if domain_label == ALL else domain_label
here = summary[(summary["domain"] == domain) & (summary["cutoff_gpt"] == cutoff)]
rows = {str(r["category"]): r for r in here.to_dict("records")}


def _figure(metric: str, unit: str, label: str, digits: int) -> tuple[str, str, str]:
    """Cifra P50 con su rango P10–P90 en el rótulo."""
    scale = PANELS[metric][1]
    p10, p50, p90 = (float(rows[category][f"{metric}_{p}"]) * scale for p in ("p10", "p50", "p90"))
    if not math.isfinite(p50):
        return "—", "", f"{label}: sin material sobre el corte"
    band = f"{_number(p10, digits)} a {_number(p90, digits)}"
    return _number(p50, digits), unit, f"{label} P50 (P10–P90: {band})"


classified = float(rows["Clasificado"]["tonnes_mean"])
inferred = float(rows["Inferido"]["tonnes_mean"])
ui.figures(
    [
        _figure("tonnes", "Mt", "toneladas", 1),
        _figure("grade_gpt", "g/t", "ley media", 2),
        _figure("ounces", "koz", "metal", 0),
        (
            f"{100 * inferred / classified:.0f}" if classified else "—",
            "%" if classified else "",
            "del tonelaje clasificado es Inferido",
        ),
    ]
)

st.subheader("Curvas tonelaje-ley")
st.html(
    '<p class="mt-hole">La línea vertical es la ley de corte elegida. El kriging (OK) suaviza los '
    "extremos y promedia los datos de alrededor; la simulación parte de la distribución de todo el "
    "dominio. Por dominio pueden diferir bastante aunque el total se parezca.</p>"
)
KEYS: Final = (
    (f"background:{SGS_BAND};height:12px", "Simulación P10–P90"),
    (f"border-top:2px solid {SGS_COLOR}", "Simulación P50"),
    (f"border-top:2px dashed {OK_COLOR}", "Kriging OK"),
)
st.html(
    '<div style="display:flex;flex-wrap:wrap;gap:4px 20px;font-size:14px">'
    + "".join(
        '<span style="display:inline-flex;align-items:center;gap:8px">'
        f'<span style="display:inline-block;width:28px;{style}"></span>{label}</span>'
        for style, label in KEYS
    )
    + "</div>"
)
for column, metric in zip(st.columns(len(PANELS)), PANELS, strict=True):
    with column:
        st.plotly_chart(
            grade_tonnage_figure(summary, domain, category, metric, float(cutoff)),
            width="stretch",
            config={"displaylogo": False, "displayModeBar": False},
            key=f"curve-{metric}",
        )

st.subheader("Por categoría")
criteria = ui.resources_config(root).classification
measured, indicated = criteria.measured, criteria.indicated
st.html(
    f'<p class="mt-hole">Sobre {cutoff:g} g/t. Medido exige sondajes a '
    f"{measured.max_spacing_m:g} m en promedio, {measured.min_holes} o más en la estimación y un "
    f"error de hasta ±{100 * measured.max_error:.0f} % ({100 * criteria.confidence:.0f} % de "
    f"confianza) en la ley de un trimestre de producción. Indicado: {indicated.max_spacing_m:g} m, "
    f"{indicated.min_holes} sondajes y ±{100 * indicated.max_error:.0f} % en un año. Inferido "
    f"llega a {criteria.inferred_max_distance_m:g} m del sondaje más cercano.</p>"
)
empty = [n for n in ("Medido", "Indicado") if float(rows[n]["tonnes_mean"]) == 0]
if empty:
    st.html(
        f'<p class="mt-hole"><strong>Ningún bloque sobre el corte llega a {" ni a ".join(empty)}'
        "</strong> con estos criterios. El reporte muestra cuál los limita y qué pasaría con más "
        "tolerancia.</p>"
    )
table = pd.DataFrame(
    [
        {"category": name}
        | {
            f"{metric}_{p}": float(rows[name][f"{metric}_{p}"]) * scale
            for metric, (_, scale, _) in PANELS.items()
            for p in ("p10", "p50", "p90")
        }
        for name in CLASS_GROUPS
    ]
)
formats = {"tonnes": ("Mt", "%.1f"), "grade_gpt": ("g/t", "%.2f"), "ounces": ("koz", "%.0f")}
st.dataframe(
    table,
    hide_index=True,
    placeholder="—",
    width="stretch",
    column_config={"category": "Categoría"}
    | {
        f"{metric}_{p}": st.column_config.NumberColumn(f"{unit} {p.upper()}", format=fmt)
        for metric, (unit, fmt) in formats.items()
        for p in ("p10", "p50", "p90")
    },
)

st.subheader(f"Certeza de superar {project_cutoff:g} g/t")
st.html(
    '<p class="mt-hole">Toneladas de los bloques que superan la ley de corte del proyecto en al '
    "menos ese porcentaje de las realizaciones. Hacia la derecha queda solo el material casi "
    "seguro.</p>"
)
st.plotly_chart(
    probability_figure(tables["probability"], domain, category),
    width="stretch",
    config={"displaylogo": False},
    key="probability",
)
st.html(
    '<p class="mt-hole">Criterios, densidades y sensibilidad en <code>reports/recursos.md</code>.'
    "</p>"
)
ui.page_footer()
