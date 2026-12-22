"""Página "Simulación": validación de las realizaciones SGS (tarea 5.2)."""

from typing import Final

import streamlit as st
import ui

from minetwin.viz.simulation import Space, histogram_figure, variogram_figure


def _number(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", " ")


ui.apply_style()
root = str(ui.project_root())
try:
    tables = ui.simulation_tables(root, ui.simulation_version(root))
except FileNotFoundError as exc:
    st.error(f"Faltan las tablas de la simulación. {exc}")
    st.stop()
summary = tables["summary"]
if summary.empty:
    st.info("No hay dominios simulados: corre `make sgs` y `make sgs-validation`.")
    ui.page_footer()
    st.stop()

st.title("Simulación")
st.html(
    '<p class="mt-lede">La simulación gaussiana secuencial genera 100 modelos equiprobables de '
    "la ley. Cada uno debe reproducir la distribución de los datos y su variograma: aquí se "
    "comprueba con realizaciones a soporte de nodo (5 × 5 × 5 m), en normal scores.</p>"
)
SPACES: Final[dict[str, Space]] = {"Normal scores": "ns", "Ley (g/t)": "grade"}
domains = list(summary["domain"])
domain = st.pills("Dominio", domains, default=domains[0], key="domain") or domains[0]
row = summary[summary["domain"] == domain].to_dict("records")[0]
ui.figures(
    [
        (f"{float(row['ns_mean']):+.2f}", "", "media de los normal scores (≈ 0)"),
        (f"{float(row['ns_variance']):.2f}", "", "varianza de los normal scores (≈ 1)"),
        (
            f"{100 * float(row['variogram_error']):.0f}",
            "%",
            "error de reproducción del variograma",
        ),
        (
            _number(float(row["grade_mean_sim"]) / 1000, 3),
            "g/t",
            f"Au medio simulado (datos {float(row['grade_mean_data']) / 1000:.3f})",
        ),
    ]
)

st.subheader("Variograma")
st.html(
    '<p class="mt-hole">La banda es el rango P10–P90 de los variogramas de las realizaciones; '
    "la línea, su media. Debe seguir al modelo de la variografía (línea punteada) y a los "
    "puntos experimentales de los datos.</p>"
)
st.plotly_chart(
    variogram_figure(tables["variogram"], domain),
    width="stretch",
    config={"displaylogo": False},
    key="variogram",
)

st.subheader("Histograma")
label = st.segmented_control("Espacio", list(SPACES), default="Normal scores", key="space")
space = SPACES[label or "Normal scores"]
st.html(
    '<p class="mt-hole">Cuantiles y media de cada realización (puntos) frente a la referencia '
    "(rombo): N(0, 1) en normal scores o la distribución desagrupada de los compósitos en ley."
    "</p>"
)
st.plotly_chart(
    histogram_figure(tables["histogram"], domain, space),
    width="stretch",
    config={"displaylogo": False},
    key="histogram",
)
st.html(
    '<p class="mt-hole">Detalle en <code>reports/sgs.md</code> y '
    "<code>reports/sgs_validation.md</code>.</p>"
)
ui.page_footer()
