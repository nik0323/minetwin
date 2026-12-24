"""Página "Validación": swaths, validación cruzada y QKNA del modelo de bloques (tarea 4.3)."""

from typing import Final

import numpy as np
import streamlit as st
import ui

from minetwin.viz.validation import crossval_figure, qkna_figure, swath_figure

ui.apply_style()
root = str(ui.project_root())
tables = ui.require("validation")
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
        (f"{100 * float(metrics['skill']):+.0f}", "%", "ganancia frente a usar la media"),
        (f"{float(metrics['z_variance']):.2f}", "", "varianza del error estandarizado"),
    ]
)
low, high = float(row["difference_low"]), float(row["difference_high"])
verdict = []
if np.isfinite(low + high):
    verdict.append(
        "Por el azar de qué plataformas se perforaron, la diferencia real con el vecino más "
        "cercano iría más o menos de "
        f"{100 * low:+.0f} a {100 * high:+.0f} % (P5–P95): "
        + (
            "incluye el 0, así que los datos no alcanzan para decir que el modelo está sesgado."
            if low <= 0 <= high
            else "no incluye el 0, así que el muestreo por sí solo no la explica."
        )
    )
if float(metrics["skill"]) <= 0:
    advice = (
        " Pasa incluso con los demás sondajes de la plataforma: conviene leer este dominio por su "
        "ley media más que bloque a bloque."
        if scheme == "hole"
        else " Los bloques sí usan los datos de su plataforma: esto mide qué pasa lejos de ellos."
    )
    verdict.append(
        f"Sin su {scheme_label.lower()}, el kriging no predice un compósito mejor que la media de "
        f"los demás.{advice}"
    )
if verdict:
    st.html(f'<p class="mt-note">{" ".join(verdict)}</p>')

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
        f"logarítmica. Pendiente {float(metrics['slope']):.2f}: bajo 1 hay sesgo condicional (las "
        "estimaciones altas quedan sobre la ley real y las bajas, por debajo).</p>"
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
