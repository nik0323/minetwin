"""Página "Variografía": variogramas por dominio con su modelo y mapa horizontal (tarea 4.1)."""

from typing import Final

import streamlit as st
import ui

from minetwin.geostats.variography import RANGE_LIMIT_FACTOR
from minetwin.viz.variography import (
    downhole_figure,
    model_of,
    variogram_figure,
    variogram_map_figure,
)


def _number(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", " ")


ui.apply_style()
root = str(ui.project_root())
tables = ui.require("variography")
config = ui.variography_config(root)
VARIABLES: Final = {
    "Ley con tope": config.variable,
    "Normal scores": config.normal_score_variable,
}
models = tables["models"]
domains = sorted(models["domain"].unique())
if not domains:
    st.info(
        f"Ningún dominio tiene {config.min_samples} compósitos estimables o más: no hay "
        "variogramas que mostrar."
    )
    ui.page_footer()
    st.stop()

st.title("Variografía")
st.html(
    '<p class="mt-lede">Cuánto se parecen dos leyes según la distancia y la dirección que las '
    "separa. Los puntos son el variograma experimental de los compósitos; las líneas, el modelo. "
    "Se ajusta en normal scores y de él se deduce el de la ley, que usa el kriging: el variograma "
    "de la ley depende de unas pocas leyes extremas y sus puntos pueden quedar lejos de la línea. "
    "Los puntos huecos tienen pocos pares y no entran al ajuste.</p>"
)
left, right = st.columns([3, 2])
with left:
    domain = st.pills("Dominio", domains, default=domains[0], key="domain") or domains[0]
with right:
    label = st.segmented_control(
        "Variable", list(VARIABLES), default="Normal scores", key="variable"
    )
variable = VARIABLES[label or "Normal scores"]
row = models[(models["domain"] == domain) & (models["variable"] == variable)].iloc[0]
min_pairs = int(row["min_pairs"])  # el de la corrida, no el del YAML actual
model = model_of(models, domain, variable)
digits = 3 if variable.endswith("_ns") else 0
at_limit = float(row["range_major_m"]) >= RANGE_LIMIT_FACTOR * config.max_lag_m * 0.999
nugget_pct = 100 * model.nugget / model.total_sill if model.total_sill > 0 else 0.0
ui.figures(
    [
        (_number(int(row["n"])), "", "compósitos"),
        (f"{nugget_pct:.0f}", "%", "pepita (de la meseta)"),
        (f"{model.azimuth_deg:g}", "°", "azimut de mayor continuidad"),
        (
            ("≥ " if at_limit else "") + _number(float(row["range_major_m"])),
            "m",
            "alcance mayor (tope del ajuste)" if at_limit else "alcance mayor",
        ),
    ]
)

st.subheader("Variogramas direccionales")
structures = " + ".join(
    f"{_number(s.sill, digits)} × esférico ({_number(s.range_major_m)} / "
    f"{_number(s.range_minor_m)} / {_number(s.range_vertical_m)} m)"
    for s in model.structures
)
st.html(
    f'<p class="mt-hole">Modelo: pepita {_number(model.nugget, digits)} + {structures}. Alcances '
    "mayor / menor / vertical. La línea punteada es la varianza de los datos.</p>"
)
st.plotly_chart(
    variogram_figure(
        tables["experimental"], model, float(row["variance"]), domain, variable, min_pairs
    ),
    width="stretch",
    config={"displaylogo": False},
    key="directional",
)

map_col, hole_col = st.columns(2)
with map_col:
    st.subheader("Mapa horizontal")
    st.html(
        '<p class="mt-hole">γ por vector de separación en planta (pares casi horizontales). '
        "Las celdas claras son de baja continuidad; la recta marca la dirección mayor. Las "
        f"celdas con menos de {min_pairs} pares quedan en blanco.</p>"
    )
    st.plotly_chart(
        variogram_map_figure(tables["maps"], model, domain, variable, min_pairs),
        width="stretch",
        config={"displaylogo": False},
        key="map",
    )
with hole_col:
    st.subheader("A lo largo del sondaje")
    st.html(
        f'<p class="mt-hole">Pares del mismo sondaje, cada {config.downhole_lag_m:g} m: la '
        "escala más corta. Donde la curva corta el eje vertical está la pepita.</p>"
    )
    st.plotly_chart(
        downhole_figure(tables["experimental"], model, domain, variable),
        width="stretch",
        config={"displaylogo": False},
        key="downhole",
    )
ui.page_footer()
