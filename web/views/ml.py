"""Página "ML Lab": ley de Au, dominio y ensayos anómalos con validación espacial (tarea 7.1)."""

import math
from typing import Any, Final

import pandas as pd
import streamlit as st
import ui

from minetwin.io import api_client
from minetwin.io.api_client import ApiError
from minetwin.ml.grade import ALL_DOMAINS
from minetwin.ml.ml_io import (
    ANOMALIES_TABLE,
    BIAS_TABLE,
    BUFFER_TABLE,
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
    buffer_note,
    position_gain,
    scarce_domain_note,
    total_metric,
)
from minetwin.ml.spatial_cv import OFFICIAL_SCHEME
from minetwin.viz.ml import (
    bias_figure,
    buffer_figure,
    confusion_figure,
    dependence_figure,
    detection_figure,
    estimate_figure,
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
    """Uno o más párrafos (separados por una línea en blanco); el % no se separa de su número."""
    whole = text.replace(" %", "\u00a0%")
    first, *more = whole.split("\n\n")
    spaced = "".join(f'<p class="mt-hole" style="margin-top:0.7rem">{part}</p>' for part in more)
    st.html(f'<p class="mt-hole">{first}</p>{spaced}')


def _percent(value: float) -> str:
    return f"{100 * value:+.0f}" if math.isfinite(value) else "—"


def _grade(value: float) -> str:
    """Ley con dos cifras significativas bajo 0.1 g/t: que una ley baja no se lea como cero."""
    return f"{value:.2g}" if 0 < value < 0.1 else _number(value, 2)


def _try_model(serving: dict[str, Any], cutoff_gpt: float) -> None:
    """Formulario de una muestra y la respuesta del modelo que sirve la API."""
    domains = {str(d["domain"]): d for d in serving["domains"]}
    left, right = st.columns([2, 3], gap="large")
    with left:
        a, b = st.columns(2)
        domain = a.selectbox("Dominio", list(domains), key="try_domain")
        # Una clave por dominio: al cambiarlo, el formulario parte de sus valores típicos.
        rock = b.selectbox("Roca", domains[domain]["rock_types"], key=f"try_rock_{domain}")
        sample: dict[str, object] = {"domain": domain, "rock_type": rock}
        cells: list[Any] = []
        for k, item in enumerate(domains[domain]["elements"]):
            # Una fila de columnas por par: en el celular conserva el orden.
            cells += st.columns(2) if k % 2 == 0 else []
            name = str(item["element"])
            symbol = name.split("_")[0].capitalize()
            sample[name] = cells[k].number_input(
                f"{symbol} (ppm)",
                min_value=0.0,
                value=round(float(item["typical_ppm"]), 2),
                format="%.2f",
                key=f"try_{name}_{domain}",
                help=f"En {domain} se entrenó entre {item['min_ppm']:g} y {item['max_ppm']:g} ppm.",
            )
    try:
        answer = api_client.request_json(ui.api_url(), "/ml/predict/au", {"samples": [sample]})
    except ApiError as exc:
        right.error(f"No se pudo predecir: {exc}.")
        return
    found = answer["predictions"][0]
    composites = _number(found["domain_composites"]).replace(" ", "\u00a0")
    with right:
        ui.figures(
            [
                (_grade(found["au_gpt"]), "g/t", "de Au esperado, con tope (media)"),
                (_grade(found["p10_gpt"]), "g/t", "P10, límite inferior del rango"),
                (_grade(found["p90_gpt"]), "g/t", "P90, límite superior del rango"),
                (
                    _percent(found["domain_bias"]),
                    "%",
                    f"de sesgo en {domain} ({composites} compósitos)",
                ),
            ]
        )
        st.plotly_chart(
            estimate_figure(found, cutoff_gpt), width="stretch", config=CHART, key="estimate"
        )
        _note(
            f"El sesgo de arriba es contra el Au con tope. Contra el Au sin tope es de "
            f"{_percent(found['domain_bias_uncapped'])} %."
        )
        if found["warnings"]:
            _note(" ".join(f"{w[0].upper()}{w[1:]}." for w in found["warnings"]))


def _versions(models: dict[str, Any]) -> None:
    """Versiones registradas en MLflow; solo se comparan las de la misma validación."""
    frame = pd.DataFrame(models["versions"])
    current = frame.loc[frame["served"], "evaluation"]
    frame["comparable"] = frame["evaluation"].isin(current)
    frame["created"] = pd.to_datetime(frame["created"])
    st.dataframe(
        frame,
        hide_index=True,
        placeholder="—",
        width="stretch",
        column_order=("version", "served", "r2_block", "comparable", "created"),
        column_config={
            "version": NUM("Versión", format="%d"),
            "served": st.column_config.CheckboxColumn("La sirve la API"),
            "r2_block": NUM("R² con bloques", format="%.3f"),
            "comparable": st.column_config.CheckboxColumn(
                "Comparable", help="Mismos datos y misma validación que la versión que se sirve."
            ),
            "created": st.column_config.DatetimeColumn(
                "Registrada (UTC)", format="DD-MM-YYYY HH:mm"
            ),
        },
    )


ui.apply_style()
root = str(ui.project_root())
tables = ui.require("ml")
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
    f"**{ui.DISCLAIMER}.** Los sondajes son la base de un curso: estos modelos "
    "muestran el método y no sirven en otro depósito.",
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
    _note(
        "El ML no reemplaza al kriging. Necesita el ensayo de Ag, As, Cu y Zn de la misma muestra, "
        "así que sirve para completar Au faltante o revisar ensayos. Donde no hay muestra, el que "
        "estima es el kriging."
    )

    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("Con los datos más lejos")
        st.plotly_chart(
            buffer_figure(tables[BUFFER_TABLE]), width="stretch", config=CHART, key="buffer"
        )
        _note(buffer_note(tables[BUFFER_TABLE], config.grade.rich_blocks))
    with right:
        st.subheader("Sesgo por dominio")
        bias = tables[BIAS_TABLE]
        unknown = [str(d) for d in bias.loc[bias["bias_low"].isna(), "domain"] if d != ALL_DOMAINS]
        if bias["bias_low"].notna().any():
            st.plotly_chart(bias_figure(bias), width="stretch", config=CHART, key="bias")
        few = (
            f" Sin intervalo, por tener menos de {config.grade.min_bias_blocks} bloques: "
            f"{', '.join(unknown)}."
            if unknown
            else ""
        )
        _note(bias_note(bias) + few)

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

    st.header("Probar el modelo")
    models, error = ui.served_models(ui.api_url())
    if models is None or models["serving"] is None:
        missing = (
            f"No se puede probar ahora: {error}."
            if error
            else "Todavía no hay un modelo para usar."
        )
        st.info(f"{missing} Se necesita `make up` y `make ml-track`.", icon=":material/info:")
    else:
        _note(
            "La respuesta viene de la API, con la versión "
            f"{models['serving']['version']} del modelo. Predice el Au con tope, porque así "
            "se entrenó. Los valores iniciales son los típicos de cada dominio. El sesgo se midió "
            "en bloques que el modelo no vio y la predicción no lo corrige."
        )
        _try_model(models["serving"], cutoff)
        st.subheader("Versiones registradas")
        _note(
            "R² sobre todos los compósitos. No es la cifra del inicio de la página, que compara "
            "solo los que el kriging también alcanza."
        )
        if models["registry_available"]:
            _versions(models)
        else:
            st.info(
                "MLflow no responde y no se puede leer la lista. La API usa el modelo ya cargado.",
                icon=":material/info:",
            )

    st.header("Dominio desde la geoquímica")
    left, right = st.columns([2, 3])
    with left:
        st.subheader("Qué confunde")
        _note(
            "Porcentaje de cada dominio logueado (fila), con bloques fuera. "
            + scarce_domain_note(tables[CONFUSION_TABLE])
        )
        st.plotly_chart(
            confusion_figure(tables[CONFUSION_TABLE]),
            width="stretch",
            config=CHART,
            key="confusion",
        )
    with right:
        st.subheader("Tramos para revisar")
        rule = config.domain
        _note(
            f"Tramos de {rule.min_run_m:g} m o más donde la geoquímica da menos de "
            f"{100 * rule.max_logged_probability:.0f} % al dominio logueado y más de "
            f"{100 * rule.min_other_probability:.0f} % a otro."
        )
        st.dataframe(
            review.assign(probability=100 * review["probability"].astype(float)),
            hide_index=True,
            placeholder="—",
            width="stretch",
            height=380,
            column_order=(
                "hole_id",
                "depth_from",
                "length_m",
                "logged",
                "predicted",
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
        placeholder="—",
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
