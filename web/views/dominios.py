"""Página "Dominios": leyes por dominio y contactos duros o blandos entre dominios (tarea 3.1)."""

from typing import Final

import streamlit as st
import ui

from minetwin.viz.domains import contact_profile_figure, domain_boxplot, estimation_domain_colors

LEVELS: Final = {"Estimación": "estimación", "Litológico": "litológico"}
VERDICTS: Final = {
    "duro": "La ley salta en el borde: cada dominio se estima solo con sus muestras.",
    "blando": "La ley cambia de a poco hacia el borde: se pueden compartir muestras cerca del "
    "contacto.",
    "sin contraste": "Las leyes de los dos lados son parecidas: el borde no cambia la ley.",
    "invertido": "Cerca del borde manda el otro lado: la ley se invierte junto al contacto. Hay "
    "que revisarlo antes de estimar.",
    "anomalía de contacto": "Lejos del borde las leyes se parecen, pero junto al contacto una "
    "cambia: hay un enriquecimiento o empobrecimiento solo en el borde.",
    "sin datos": "Hay pocos contactos o pocos metros para clasificar este par.",
}

ui.apply_style()
root = str(ui.project_root())
try:
    tables = ui.domain_tables(root)
except FileNotFoundError as exc:
    st.error(f"Faltan las tablas de dominios. {exc}")
    st.stop()
config = ui.domains_config(root)
lith_colors = ui.viewer_data(root).colors
colors = {**lith_colors, **estimation_domain_colors(config, lith_colors)}

st.title("Dominios de estimación")
st.html(
    '<p class="mt-lede">Qué rocas se estiman juntas y cómo se tratan sus bordes. En un contacto '
    "duro la ley salta y el kriging no debe mezclar muestras de los dos lados; en uno blando la "
    "ley cambia de a poco y se pueden compartir cerca del borde.</p>"
)
level_label = st.segmented_control(
    "Nivel", list(LEVELS), default="Estimación", key="level", label_visibility="collapsed"
)
level = LEVELS[level_label or "Estimación"]

st.subheader("Ley de Au por dominio")
st.html(
    '<p class="mt-hole">Caja de P25 a P75 con la mediana, bigotes de P10 a P90 y la media como '
    "línea discontinua; ponderado por largo, sin topes. El piso de las cajas de baja ley es el "
    "Au censurado imputado (la mitad del límite de detección).</p>"
)
st.plotly_chart(
    domain_boxplot(tables["domain_grade_stats"], level, colors),
    width="stretch",
    config={"displaylogo": False},
    key="box",
)

st.subheader("Contactos")
classes = tables["contact_classes"]
classes = classes[classes["level"] == level].reset_index(drop=True)
st.dataframe(
    classes[["pair", "n_contacts", "contrast_far", "contrast_near", "retention", "kind"]],
    hide_index=True,
    width="stretch",
    column_config={
        "pair": st.column_config.TextColumn("Par"),
        "n_contacts": st.column_config.NumberColumn("Contactos"),
        "contrast_far": st.column_config.NumberColumn("Contraste lejos", format="%.2f"),
        "contrast_near": st.column_config.NumberColumn("Contraste cerca", format="%.2f"),
        "retention": st.column_config.NumberColumn("Retención", format="%.2f"),
        "kind": st.column_config.TextColumn("Tipo"),
    },
)

pairs = classes["pair"].tolist()
if pairs:
    pair = st.selectbox(
        "Perfil del contacto",
        pairs,
        index=0,
        help="Los pares van ordenados por número de contactos.",
        key=f"pair-{level}",
    )
    row = classes[classes["pair"] == pair].iloc[0]
    st.html(f'<p class="mt-callout"><b>{row["kind"].capitalize()}.</b> {VERDICTS[row["kind"]]}</p>')
    near_m = config.contacts.near_m
    st.plotly_chart(
        contact_profile_figure(tables["contact_profiles"], level, pair, near_m, colors),
        width="stretch",
        config={"displaylogo": False},
        key="profile",
    )
    st.html(
        f'<p class="mt-hole">La franja sombreada son los {near_m:g} m más cercanos al contacto a '
        "cada lado. Distancias a lo largo del sondaje.</p>"
    )
ui.page_footer()
