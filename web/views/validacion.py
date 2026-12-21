"""Página "Validación": swaths, validación cruzada y QKNA del modelo de bloques (tarea 4.3)."""

from typing import Final

import streamlit as st
import ui

from minetwin.viz.validation import crossval_figure, qkna_figure, swath_figure

ui.apply_style()
root = str(ui.project_root())
try:
    tables = ui.validation_tables(root, ui.validation_version(root))
except FileNotFoundError as exc:
    st.error(f"Faltan las tablas de validación. {exc}")
    st.stop()
summary = tables["global"]
if summary.empty:
    st.info("No hay bloques estimados con modelo de variograma: nada que validar.")
    ui.page_footer()
    st.stop()

st.title("Validación")
st.html(
    '<p class="mt-lede">¿Reproduce el kriging los datos? Se compara con el vecino más cercano '
    "(la referencia sin suavizar), franja por franja y estimando cada compósito sin su sondaje "
    "o su plataforma.</p>"
)
SCHEMES: Final = {"Sondaje": "hole", "Plataforma": "pad"}
AXES: Final = {"Este (X)": "x", "Norte (Y)": "y", "Cota (Z)": "z"}
domains = list(summary["domain"])
domain = st.pills("Dominio", domains, default=domains[0], key="domain") or domains[0]
row = summary.set_index("domain").loc[domain]
cv = tables["summary"]
available = [label for label, key in SCHEMES.items() if key in set(cv["scheme"])]
scheme_label = (
    st.segmented_control("Dejar fuera", available, default=available[0], key="scheme")
    or available[0]
)
scheme = SCHEMES[scheme_label]
metrics = cv[(cv["domain"] == domain) & (cv["scheme"] == scheme)].iloc[0]
ui.figures(
    [
        (f"{100 * float(row['difference']):+.1f}", "%", "media OK frente al vecino más cercano"),
        (f"{float(row['variance_ratio']):.2f}", "", "razón de varianzas OK / NN"),
        (f"{float(metrics['slope']):.2f}", "", "pendiente de la validación cruzada"),
        (f"{float(metrics['z_variance']):.2f}", "", "varianza del error estandarizado"),
    ]
)

st.subheader("Swath plots")
axis_label = st.segmented_control("Eje", list(AXES), default="Este (X)", key="axis") or "Este (X)"
st.html(
    '<p class="mt-hole">Media por franja de los bloques OK y del vecino más cercano, y de los '
    "compósitos que caen en la franja. El OK debe seguir al vecino más cercano sin quedar "
    "siempre por encima o por debajo.</p>"
)
st.plotly_chart(
    swath_figure(tables["swaths"], domain, AXES[axis_label]),
    width="stretch",
    config={"displaylogo": False},
    key="swath",
)

left, right = st.columns([3, 2])
with left:
    st.subheader("Validación cruzada")
    st.html(
        f'<p class="mt-hole">Cada compósito estimado sin su {scheme_label.lower()}, en escala '
        "logarítmica. Con la nube más plana que la recta 1:1 hay sesgo condicional (pendiente "
        "bajo 1).</p>"
    )
    st.plotly_chart(
        crossval_figure(tables["crossval"], domain, scheme),
        width="stretch",
        config={"displaylogo": False},
        key="crossval",
    )
with right:
    st.subheader("Vecindario (QKNA)")
    used = ui.kriging_config(root).search.max_samples
    st.html(
        '<p class="mt-hole">Eficiencia y pendiente medias de una muestra de bloques según el '
        f"máximo de muestras. La línea punteada marca el vecindario usado ({used}): si la curva "
        "ya es plana ahí, más muestras no mejoran el modelo.</p>"
    )
    st.plotly_chart(
        qkna_figure(tables["qkna"], domain, used, height=420),
        width="stretch",
        config={"displaylogo": False},
        key="qkna",
    )
st.html(
    '<p class="mt-hole">Detalle por dominio y avisos en <code>reports/validation.md</code>.</p>'
)
ui.page_footer()
