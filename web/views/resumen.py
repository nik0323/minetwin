"""Página "Resumen": panel ejecutivo con valor, recursos, producción, precio y alertas (Fase 6)."""

from collections.abc import Callable
from datetime import date
from typing import Final

import streamlit as st
import ui

from minetwin.economics.plan_io import SENSITIVITY_SCENARIO as SCENARIO
from minetwin.economics.prices_io import gold_statistic, price_status
from minetwin.viz.overview import (
    Alert,
    ounces_by_category,
    ounces_figure,
    price_alerts,
    production_figure,
    project_alerts,
)
from minetwin.viz.plan import npv_figure
from minetwin.viz.prices import price_figure

CHART: Final = {"displaylogo": False, "displayModeBar": False}
MISSING: Final = ("—", "")


def _number(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", "\u00a0")


def _tables[T](
    load: Callable[[str, float], T], version: Callable[[str], float]
) -> tuple[T | None, str]:
    """Tablas de un bloque, o `None` y qué falta: el resto del panel se muestra igual."""
    try:
        return load(root, version(root)), ""
    except FileNotFoundError as exc:
        return None, f"Falta esta parte. {exc}"


ui.apply_style()
root = str(ui.project_root())
economics, prices_config = ui.economics_config(root), ui.prices_config(root)
base = economics.revenue.price_usd_oz

resources, resources_note = _tables(ui.resources_tables, ui.resources_version)
plan, plan_note = _tables(ui.plan_tables, ui.plan_version)
prices, prices_note = _tables(ui.price_tables, ui.prices_version)

ounces = None
if resources is not None:
    if resources["summary"].empty:
        resources_note = "No hay bloques simulados."
    else:
        ounces = ounces_by_category(resources["summary"], ui.cutoff_gpt(root))
row = None
if plan is not None:
    rows = plan["summary"][plan["summary"]["scenario"] == SCENARIO].to_dict("records")
    row = rows[0] if rows else None
    if row is None:
        plan_note = (
            "Ningún rajo paga su desmonte con estos supuestos."
            if plan["summary"].empty
            else "Con las leyes de la simulación, ningún rajo paga su desmonte."
        )

st.title("Resumen del proyecto")
st.html(
    '<p class="mt-lede">Un depósito de oro visto de punta a punta: cuánto oro hay, cuánto podría '
    "valer sacarlo y qué tan seguro es eso.</p>"
)
st.warning(
    f"**{ui.DISCLAIMER}.** Precio base, costos, inversión, densidades y talud son supuestos.",
    icon=":material/info:",
)

figures = [
    (*MISSING, "de VAN"),
    (*MISSING, "de los casos tiene VAN negativo"),
    (*MISSING, "de oro en el recurso clasificado"),
    (*MISSING, "es el último precio del oro"),
]
alerts = project_alerts(ounces, None if row is None else float(row["npv_usd"]))
if plan is not None and row is None:
    alerts.append(Alert("No hay un plan que valorar", plan_note))
if row is not None:
    p10, p50, p90 = (_number(float(row[f"npv_total_p{p}_usd"]) / 1e6) for p in (10, 50, 90))
    figures[0] = (p50, "MUSD", f"de VAN, P50 (P10–P90: {p10} a {p90})")
    figures[1] = (
        _number(100 * float(row["negative_share"])),
        "%",
        "de los casos tiene VAN negativo, por la ley y el precio",
    )
if ounces is not None:
    p10, p50, p90 = (
        _number(float(ounces[f"ounces_p{p}"]["Clasificado"]) / 1e6, 1) for p in (10, 50, 90)
    )
    figures[2] = (p50, "Moz", f"de oro en el recurso clasificado, P50 (P10–P90: {p10} a {p90})")
if prices is not None:
    last = gold_statistic(prices.summary, "last")
    is_last = (prices.summary["metal"] == "gold") & (prices.summary["statistic"] == "last")
    month = prices.summary[is_last]["end"].iloc[0]
    figures[3] = (
        _number(last),
        "USD/oz",
        f"en {month:%m-%Y}; el proyecto usa {_number(base)}",
    )
    alerts += price_alerts(
        price_status(prices, prices_config, base, date.today()),
        economics,
        last,
        None if row is None else float(row["last_price_usd_oz"]),
    )
ui.figures(figures)

st.subheader("Qué tener en cuenta")
for alert in alerts:
    st.markdown(f":material/warning: **{alert.title}.** {alert.detail}")
unchecked = [
    name
    for name, table in (("el recurso", ounces), ("el valor", plan), ("el precio", prices))
    if table is None
]
if unchecked:
    st.markdown(f":material/help: **Sin revisar por falta de datos:** {', '.join(unchecked)}.")
elif not alerts:
    st.markdown(":material/check_circle: Sin alertas en el recurso, el valor ni el precio.")

left, right = st.columns([3, 2], gap="large")
with left:
    st.subheader("Cuánto podría valer")
    if plan is None or row is None:
        st.info(plan_note)
    else:
        st.html(
            '<p class="mt-hole">El mismo plan con muchas leyes y precios posibles. El precio '
            f"explica el {_number(100 * float(row['price_share']))} % de la variación.</p>"
        )
        st.plotly_chart(
            npv_figure(plan["distribution"], plan["summary"], SCENARIO, 400),
            width="stretch",
            config=CHART,
            key="npv",
        )
    st.page_link("views/plan.py", label="Ver el plan y el VAN", icon=":material/arrow_forward:")
with right:
    st.subheader("Cuánto oro hay")
    if ounces is None:
        st.info(resources_note)
    else:
        st.html(
            '<p class="mt-hole">Por confianza en el dato, sobre '
            f"{float(ounces['cutoff_gpt'].iloc[0]):g} g/t. La línea va del P10 al P90. No todo se "
            "puede extraer con ganancia.</p>"
        )
        st.plotly_chart(ounces_figure(ounces), width="stretch", config=CHART, key="ounces")
    st.page_link("views/recursos.py", label="Ver los recursos", icon=":material/arrow_forward:")

left, right = st.columns(2, gap="large")
with left:
    st.subheader("Cuánto oro saldría por año")
    if plan is None or row is None:
        st.info(plan_note)
    else:
        st.html(
            f'<p class="mt-hole">En total, {_number(float(row["recovered_ounces"]) / 1e6, 1)} Moz '
            f"recuperadas en {_number(float(row['operating_years']))} años de operación. La banda "
            "es la incertidumbre de la ley.</p>"
        )
        st.plotly_chart(
            production_figure(plan["years"], SCENARIO), width="stretch", config=CHART, key="years"
        )
    st.page_link("views/plan.py", label="Ver el plan año a año", icon=":material/arrow_forward:")
with right:
    st.subheader("A cuánto está el oro")
    if prices is None:
        st.info(prices_note)
    else:
        st.html('<p class="mt-hole">Promedio mensual de los últimos 10 años, nominal.</p>')
        st.plotly_chart(
            price_figure(
                prices.prices, base, prices_config.base_price.reference_years, 10, height=320
            ),
            width="stretch",
            config=CHART,
            key="prices",
        )
    st.page_link("views/precios.py", label="Ver los precios", icon=":material/arrow_forward:")

ui.page_footer()
