"""Página "ML Lab": ley de Au, dominio y ensayos anómalos con validación espacial (tarea 7.1)."""

import math
from typing import Final

import pandas as pd
import streamlit as st
import ui

from minetwin.ml.grade import ALL_DOMAINS
from minetwin.ml.ml_io import (
    ANOMALIES_TABLE,
    CONFUSION_TABLE,
    DETECTION_TABLE,
    DOMAIN_METRICS_TABLE,
    FEATURE_LABELS,
    GRADE_METRICS_TABLE,
    INTERVALS_TABLE,
    PREDICTIONS_TABLE,
    REVIEW_TABLE,
    SHAP_TABLE,
    bias_note,
    far_note,
    position_gain,
    total_metric,
)
from minetwin.ml.spatial_cv import OFFICIAL_SCHEME
from minetwin.viz.ml import (
    confusion_figure,
    dependence_figure,
    detection_figure,
    importance_figure,
    profile_figure,
    richest_holes,
    scatter_figure,
    scheme_figure,
)

ALL: Final = "Todos"
CHART: Final = {"displaylogo": False, "displayModeBar": False}
NUM: Final = st.column_config.NumberColumn


def _number(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", " ") if math.isfinite(value) else "—"


def _note(text: str) -> None:
    st.html(f'<p class="mt-hole">{text}</p>')


ui.apply_style()
root = str(ui.project_root())
try:
    tables = ui.ml_tables(root, ui.ml_version(root))
except FileNotFoundError as exc:
    st.error(f"Faltan las tablas de machine learning. {exc}")
    st.stop()
config, cutoff = ui.ml_config(root), ui.cutoff_gpt(root)
metrics, predictions = tables[GRADE_METRICS_TABLE], tables[PREDICTIONS_TABLE]

st.title("ML Lab")
st.html(
    '<p class="mt-lede">Tres usos de machine learning en los sondajes: predecir el oro donde falta '
    "el ensayo, revisar el logueo con la geoquímica y encontrar ensayos raros. La ley y "
    "el dominio se miden en zonas que el modelo no vio; los ensayos raros, con errores "
    "inyectados.</p>"
)
st.warning(
    f"**{ui.DISCLAIMER}.** Los sondajes son sintéticos: estos modelos muestran el método y no "
    "sirven en otro depósito.",
    icon=":material/info:",
)
if metrics.empty:
    st.info("No hay suficientes grupos espaciales para validar los modelos de ley y de dominio.")
else:
    r2 = total_metric(metrics, "r2").T.to_dict()
    auc = total_metric(metrics, "auc").T.to_dict()
    domains_r = tables[DOMAIN_METRICS_TABLE].set_index("scheme")["balanced_accuracy"].to_dict()
    review = tables[REVIEW_TABLE]
    ui.figures(
        [
            (
                _number(r2["geochem"][OFFICIAL_SCHEME], 2),
                "R²",
                "de la ley de Au con ML, fuera del bloque (al azar: "
                f"{_number(r2['geochem']['random'], 2)})",
            ),
            (
                _number(100 * auc["geochem"][OFFICIAL_SCHEME]),
                "%",
                f"de las veces da más ley al compósito que supera {cutoff:g} g/t que al que no",
            ),
            (
                _number(100 * float(domains_r[OFFICIAL_SCHEME])),
                "%",
                "de acierto promedio por dominio",
            ),
            (
                _number(float(review["length_m"].sum())),
                "m",
                "de sondaje donde la geoquímica contradice el logueo",
            ),
        ]
    )

    st.header("Ley de Au desde la geoquímica")
    st.subheader("Cuánto vale la predicción fuera de la zona conocida")
    _note(
        "Al azar, la muestra vecina queda en el entrenamiento y todo parece funcionar. Al dejar "
        f"fuera sondajes, plataformas y bloques de {config.cv.block_m:g} m se ve lo que el modelo "
        "sabe de verdad. Las barras van del peor al mejor de "
        f"{config.cv.repeats} repartos."
    )
    st.plotly_chart(scheme_figure(metrics), width="stretch", config=CHART, key="schemes")
    near, far = position_gain(metrics)
    if near >= config.grade.noticeable_gain > far:
        _note(
            f"Con todos los compósitos, agregar la posición suma {near:.2f} de R² al azar y "
            f"{far:+.2f} con bloques: la mejora desaparece fuera del bloque."
        )
    _note(far_note(metrics, predictions, config.cv.block_m))
    _note(
        "El ML no reemplaza al kriging. Necesita el ensayo de Ag, As, Cu y Zn de la misma muestra, "
        "así que sirve para completar Au faltante o revisar ensayos. Donde no hay muestra, el que "
        "estima es el kriging. " + bias_note(metrics)
    )

    left, right = st.columns([2, 3])
    names = sorted(predictions["domain"].unique())
    with left:
        st.subheader("Predicho y ensayado")
        label = st.pills("Dominio", [ALL, *names], default=ALL, key="domain") or ALL
        st.plotly_chart(
            scatter_figure(predictions, None if label == ALL else label),
            width="stretch",
            config=CHART,
            key="scatter",
        )
    with right:
        st.subheader("A lo largo de un sondaje")
        hole = st.selectbox("Sondaje, del más rico al más pobre", richest_holes(predictions))
        st.plotly_chart(
            profile_figure(predictions, str(hole), height=420),
            width="stretch",
            config=CHART,
            key="profile",
        )
    total = tables[INTERVALS_TABLE].set_index("domain").loc[ALL_DOMAINS].to_dict()
    _note(
        f"El rango contiene el {100 * float(total['coverage']):.0f} % de los ensayos (se buscaba "
        f"{100 * config.grade.coverage:.0f} %), pero es ancho: P90 es típicamente "
        f"{float(total['median_ratio']):.0f} veces P10. El modelo ordena bien las leyes; no "
        "reemplaza un ensayo."
    )

    left, right = st.columns([2, 3])
    with left:
        st.subheader("Qué variables pesan")
        _note("Factor medio por el que cada una sube o baja la ley.")
        st.plotly_chart(
            importance_figure(tables[SHAP_TABLE]), width="stretch", config=CHART, key="importance"
        )
    with right:
        st.subheader("Efecto de cada elemento")
        elements = {FEATURE_LABELS.get(e, e): e for e in config.grade.elements}
        default = "As" if "As" in elements else next(iter(elements))
        element = st.segmented_control("Elemento", list(elements), default=default, key="element")
        st.plotly_chart(
            dependence_figure(tables[SHAP_TABLE], elements[element or default]),
            width="stretch",
            config=CHART,
            key="dependence",
        )

    st.header("Dominio desde la geoquímica")
    left, right = st.columns([2, 3])
    with left:
        st.subheader("Qué confunde")
        _note("Porcentaje de cada dominio logueado (fila), con bloques fuera.")
        st.plotly_chart(
            confusion_figure(tables[CONFUSION_TABLE]),
            width="stretch",
            config=CHART,
            key="confusion",
        )
    with right:
        st.subheader("Tramos para revisar")
        rule = config.domain
        suspect = review[review["suspect_collar"]]
        _note(
            f"Tramos de {rule.min_run_m:g} m o más donde la geoquímica da menos de "
            f"{100 * rule.max_logged_probability:.0f} % al dominio logueado y más de "
            f"{100 * rule.min_other_probability:.0f} % a otro. {len(suspect)} de {len(review)} "
            "están en sondajes con coordenadas sospechosas, aunque el modelo no usa coordenadas."
        )
        st.dataframe(
            review.assign(probability=100 * review["probability"].astype(float)),
            hide_index=True,
            width="stretch",
            height=380,
            column_order=(
                "hole_id",
                "depth_from",
                "length_m",
                "logged",
                "predicted",
                "suspect_collar",
                "probability",
                "depth_to",
            ),
            column_config={
                "hole_id": "Sondaje",
                "depth_from": NUM("Desde (m)", format="%.1f"),
                "depth_to": NUM("Hasta (m)", format="%.1f"),
                "length_m": NUM("Largo (m)", format="%.1f"),
                "logged": "Logueado",
                "predicted": "Geoquímica",
                "probability": NUM("Prob. (%)", format="%.0f"),
                "suspect_collar": st.column_config.CheckboxColumn("Collar sospechoso"),
            },
        )

st.header("Ensayos raros")
detection, anomalies = tables[DETECTION_TABLE], tables[ANOMALIES_TABLE]
if detection.empty:
    st.info("No hay suficientes ensayos para buscar anomalías.")
    ui.page_footer()
    st.stop()
rule_a = config.anomaly
left, right = st.columns([2, 3])
with left:
    st.subheader("Qué errores encuentra")
    _note(
        f"Se alteró el {100 * rule_a.injected_share:g} % de las muestras y se revisa el "
        f"{100 * rule_a.review_share:g} % más raro. La línea punteada es lo que daría el azar."
    )
    st.plotly_chart(
        detection_figure(detection, rule_a.review_share),
        width="stretch",
        config=CHART,
        key="detect",
    )
with right:
    st.subheader("Los más raros")
    _note(
        f"Cada muestra frente a las {2 * rule_a.neighbors} más cercanas de su sondaje. Rara no es "
        "errónea: puede ser una veta angosta de alta ley. La lista junta los primeros de "
        "ambos métodos."
    )
    st.dataframe(
        pd.DataFrame(
            {
                "hole_id": anomalies["hole_id"],
                "depth_from": anomalies["depth_from"],
                "domain": anomalies["domain"],
                "element": anomalies["element"].str.split("_").str[0].str.capitalize(),
                "times": anomalies["times_neighbors"],
                "au": anomalies["au_ppb"] / 1000,
                "as": anomalies["as_ppm"],
                "sample_id": anomalies["sample_id"],
            }
        ),
        hide_index=True,
        width="stretch",
        height=380,
        column_config={
            "hole_id": "Sondaje",
            "sample_id": "Muestra",
            "depth_from": NUM("Desde (m)", format="%.1f"),
            "domain": "Dominio",
            "element": "Elemento",
            "times": NUM("× vecinas", format="%.3g"),
            "au": NUM("Au (g/t)", format="%.3f"),
            "as": NUM("As (ppm)", format="%.0f"),
        },
    )
_note("Detalle en <code>reports/ml.md</code> y supuestos en <code>configs/ml.yaml</code>.")
ui.page_footer()
