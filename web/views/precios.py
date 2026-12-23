"""Página "Precio del oro": serie, precio base y contraste entre fuentes (tarea 6.4)."""

from datetime import date
from typing import Final

import pandas as pd
import streamlit as st
import ui

from minetwin.economics.prices import crosscheck_summary
from minetwin.economics.prices_io import (
    METAL_NAMES,
    gold_statistic,
    market_position,
    price_status,
    statistic_label,
)
from minetwin.viz.prices import averages_figure, crosscheck_figure, price_figure

CHART: Final = {"displaylogo": False, "displayModeBar": False}
RANGES: Final = {"10 años": 10, "20 años": 20, "Desde 1960": None}


def _number(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", "\u00a0")


ui.apply_style()
root = str(ui.project_root())
try:
    tables = ui.price_tables(root, ui.prices_version(root))
except FileNotFoundError as exc:
    st.error(f"Faltan las tablas de precios. {exc}")
    st.stop()
config, economics = ui.prices_config(root), ui.economics_config(root)
base = economics.revenue.price_usd_oz
years = config.base_price.reference_years
status = price_status(tables, config, base, date.today())
last = gold_statistic(tables.summary, "last")
mean = gold_statistic(tables.summary, f"mean_{years}y")
main_source = tables.sources.iloc[0]
is_last = (tables.summary["metal"] == "gold") & (tables.summary["statistic"] == "last")
last_month = tables.summary[is_last]["end"].iloc[0]

st.title("Precio del oro")
st.html(
    '<p class="mt-lede">El supuesto que más mueve el valor del proyecto: cuánto vale hoy el oro, '
    "cuánto ha valido y con qué precio se evaluó el rajo.</p>"
)
st.warning(
    f"**{ui.DISCLAIMER}.** Precios históricos nominales: no son un pronóstico.",
    icon=":material/info:",
)
if not status.up_to_date:
    st.info(
        f"El último precio es de hace {status.months_behind} meses. Se actualiza con `make prices`."
    )
if not status.crosscheck_ok:
    st.info(
        "Las dos fuentes no coinciden en los últimos años comunes: revisa `reports/precios.md` "
        "antes de usar estos precios."
    )
if not status.base_ok:
    st.info(
        f"El precio base está a {100 * status.base_gap:+.0f} % del promedio de {years} años, más "
        f"de lo tolerado (±{100 * config.base_price.tolerance:g} %): conviene revisarlo."
    )

ui.figures(
    [
        (_number(last), "USD/oz", f"en {last_month:%m-%Y}, promedio del mes"),
        (_number(mean), "USD/oz", f"de promedio en los últimos {years} años"),
        (
            _number(base),
            "USD/oz",
            f"usa el proyecto como precio base ({100 * status.base_gap:+.1f} % respecto de ese "
            "promedio)",
        ),
        (
            f"{100 * (last / base - 1):+.0f}",
            "%",
            "de diferencia entre el último precio y el precio base",
        ),
    ]
)

st.subheader("Cómo se ha movido")
label = st.segmented_control("Período", list(RANGES), default="20 años", key="range")
st.plotly_chart(
    price_figure(tables.prices, base, years, RANGES[label or "20 años"]),
    width="stretch",
    config=CHART,
    key="price",
)

st.subheader("Qué precios evalúa el proyecto")
cases = (*economics.sensitivity.price_usd_oz, base)
st.html(
    f'<p class="mt-hole">La banda va del precio más bajo al más alto de la sensibilidad. El último '
    f"precio está {market_position(last, economics)}. El precio base no cambia solo: se fija en "
    "<code>configs/economics.yaml</code>.</p>"
)
st.plotly_chart(
    averages_figure(tables.summary, base, (min(cases), max(cases))),
    width="stretch",
    config=CHART,
    key="averages",
)

st.subheader("¿Se puede confiar en la serie?")
gaps = crosscheck_summary(tables.crosscheck, config.crosscheck_window_years)
gold_gap = gaps[gaps["metal"] == "gold"].to_dict("records")
if gold_gap:
    st.html(
        '<p class="mt-hole">Diferencia mes a mes entre el Banco Mundial y Cochilco, que llega '
        f"hasta {gold_gap[0]['end']:%m-%Y}; sobre cero, el Banco Mundial es más alto. La "
        f"mayor es de {100 * float(gold_gap[0]['max_difference']):.1f} % y la banda es la "
        "tolerancia. "
        + ("Esto descarta errores de lectura, no de origen. " if status.crosscheck_ok else "")
        + "Los meses posteriores no tienen contraste, y desde junio de 2025 el Banco Mundial "
        "publica el precio spot en vez de la fijación de Londres.</p>"
    )
    st.plotly_chart(
        crosscheck_figure(
            tables.crosscheck, config.crosscheck_window_years, config.crosscheck_tolerance
        ),
        width="stretch",
        config=CHART,
        key="crosscheck",
    )

st.subheader("Los precios en números")
NUM: Final = st.column_config.NumberColumn
summary = tables.summary
st.dataframe(
    pd.DataFrame(
        {
            "period": [statistic_label(s) for s in summary["statistic"]],
            "metal": summary["metal"].map(METAL_NAMES),
            "value": summary["value_usd_oz"],
            "start": summary["start"].dt.strftime("%m-%Y"),
            "end": summary["end"].dt.strftime("%m-%Y"),
        }
    ),
    hide_index=True,
    width="stretch",
    column_config={
        "period": "Período",
        "metal": "Metal",
        "value": NUM("USD/oz troy", format="%.1f"),
        "start": "Desde",
        "end": "Hasta",
    },
)
st.html(
    f'<p class="mt-hole">Fuente: {main_source["citation"]}. Revisada el '
    f"{date.fromisoformat(main_source['checked']):%d-%m-%Y}. Detalle en "
    "<code>reports/precios.md</code>.</p>"
)
ui.page_footer()
