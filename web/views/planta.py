"""Página "Planta": sensor virtual de sílice con datos públicos de flotación (tarea 10.1)."""

from typing import Final

import pandas as pd
import streamlit as st
import ui

from minetwin.plant.plant_io import (
    DRIFT_TABLE,
    GAIN_TABLE,
    HOURS_TABLE,
    METRICS_TABLE,
    MONTHLY_TABLE,
    OK,
    ORIGIN,
    coverage_note,
    drift_note,
    lab_note,
    leak_note,
    metric,
    number,
    sensors_note,
    stopped_lab_note,
)
from minetwin.plant.soft_sensor import MAIN
from minetwin.viz.plant import delay_figure, drift_figure, forecast_figure, models_figure

CHART: Final = {"displaylogo": False, "displayModeBar": False}
NUM: Final = st.column_config.NumberColumn
WINDOW_H: Final = 72
# Horas de planta que avanza cada cuadro del replay.
STEP_H: Final = 2


def _note(text: str) -> None:
    whole = text.replace(" %", "\u00a0%")
    st.html(f'<p class="mt-hole">{whole}</p>')


ui.apply_style()
tables = ui.require("plant")
config = ui.plant_config(str(ui.project_root()))
hours, metrics, gain = tables[HOURS_TABLE], tables[METRICS_TABLE], tables[GAIN_TABLE]
drift, monthly = tables[DRIFT_TABLE], tables[MONTHLY_TABLE]
delay = config.lab_delay_h

st.title("Planta")
st.html(
    '<p class="mt-lede">El laboratorio tarda en informar la sílice del concentrado. Un sensor '
    "virtual la adelanta con lo que ya se sabe, y aquí se mide cuánto acierta de verdad.</p>"
)
st.warning(f"**{ui.DISCLAIMER}.** {ORIGIN}", icon=":material/info:")

valid = hours[hours["status"] == OK]
inside = valid["silica"].between(valid["p10"], valid["p90"]).mean()
mae = metric(metrics, delay, MAIN, "mae")
ui.figures(
    [
        (number(metric(metrics, delay, MAIN, "r2"), 2), "R²", "del modelo principal"),
        (
            number(mae, 2),
            "% SiO₂",
            f"de error medio; el concentrado tiene {number(valid['silica'].mean(), 1)} %",
        ),
        (number(100 * inside), "%", "de los ensayos dentro del rango P10–P90 (se espera 80)"),
        (number(len(valid)), "horas", "predichas sin haberlas visto"),
    ]
)

st.subheader("Replay de la planta")
_note(
    f"Cada hora, el modelo predice la sílice; su ensayo llega {delay} h después (supuesto: la "
    "fuente no lo dice). Son datos de 2017, no una planta en línea."
)
last_start = len(hours) - WINDOW_H
if "plant_position" not in st.session_state:
    st.session_state.plant_position = 0
playing = st.toggle("Reproducir", key="plant_playing")


@st.fragment(run_every=1.0 if playing else None)
def _replay() -> None:
    """Ventana de tres días que avanza sola mientras se reproduce."""
    if playing:
        ahead = st.session_state.plant_position + STEP_H
        st.session_state.plant_position = 0 if ahead > last_start else ahead
    if last_start > 0:
        st.slider(
            "Avance (horas)", 0, last_start, key="plant_position", label_visibility="collapsed"
        )
    start = st.session_state.plant_position
    window = hours.iloc[start : start + WINDOW_H]
    now = window["hour"].iloc[-1]
    figure = forecast_figure(window, now - pd.Timedelta(hours=delay))
    st.plotly_chart(figure, width="stretch", config=CHART, key="plant_replay")


_replay()
st.caption(
    "La API entrega las mismas horas una por una: `GET /plant/stream?hours=48&speed=2` "
    "(eventos SSE)."
)

st.subheader("Qué información sirve")
_note(lab_note(gain, delay))
_note(sensors_note(gain, delay))
st.plotly_chart(models_figure(metrics, delay), width="stretch", config=CHART, key="plant_models")
_note(leak_note(metrics, delay))
_note(f"{coverage_note(hours)} {stopped_lab_note(hours)}")

st.subheader("Cuánto importa la demora del laboratorio")
_note("Mientras más tarda el ensayo, menos dice el último sobre la hora que se predice.")
st.plotly_chart(delay_figure(metrics), width="stretch", config=CHART, key="plant_delay")

st.subheader("Cambio del proceso")
_note(drift_note(drift, config.drift.strong))
st.plotly_chart(drift_figure(drift), width="stretch", config=CHART, key="plant_drift")
st.dataframe(
    monthly.assign(coverage=100 * monthly["coverage"]),
    hide_index=True,
    placeholder="—",
    width="stretch",
    column_config={
        "month": st.column_config.DateColumn("Mes", format="MM-YYYY"),
        "n": NUM("Ensayos", format="%d"),
        "silica": NUM("Sílice media (%)", format="%.2f"),
        "rmse": NUM("RMSE del modelo (%)", format="%.2f"),
        "rmse_last": NUM("RMSE del último ensayo (%)", format="%.2f"),
        "coverage": NUM("En P10–P90 (%)", format="%.0f"),
    },
)
st.html(
    f'<p class="mt-note mt-footer">Fuente: {config.source.citation}. El PSI compara cada mes con '
    f"el período de entrenamiento inicial: 0 es igual y desde {config.drift.strong:g} el cambio es "
    "fuerte. Los meses de control son del entrenamiento y se comparan con el resto de él.</p>"
)
