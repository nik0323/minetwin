"""Página "Plan y VAN": rajos anidados, programa anual, riesgo y casos (6.3, 6.5 y 8.2)."""

import math
from collections.abc import Mapping
from typing import Any, Final

import pandas as pd
import streamlit as st
import ui

from minetwin.economics.pit_io import SCENARIO_LABELS
from minetwin.economics.plan_io import SENSITIVITY_SCENARIO
from minetwin.io.api_client import ApiError
from minetwin.viz.plan import (
    case_figure,
    money_figure,
    near_ties,
    nested_figure,
    npv_figure,
    phase_scene_figure,
    plan_sensitivity_figure,
    years_figure,
)

CHART: Final = {"displaylogo": False, "displayModeBar": False}
GRADES: Final = {"Simulación": "sgs", "Kriging": "ok"}


def _number(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", "\u00a0") if math.isfinite(value) else "—"


ui.apply_style()
root = str(ui.project_root())
tables = ui.require("plan")
economics, config = ui.economics_config(root), ui.mine_plan_config(root)
schedule, risk = config.schedule, config.price_risk
summary = tables["summary"]

st.title("Plan y VAN")
st.html(
    '<p class="mt-lede">Cuánto valdría explotar el rajo: en qué orden, a qué ritmo y con cuánta '
    "incertidumbre por la ley y por el precio del oro.</p>"
)
st.warning(
    f"**{ui.DISCLAIMER}.** VAN después de impuestos. Ritmo, inversión, costos, precio, talud y "
    "terreno son supuestos, y todo el recurso es Inferido: no sustenta una decisión de inversión.",
    icon=":material/info:",
)
if summary.empty:
    st.info("Ningún rajo paga su desmonte con estos supuestos.")
    ui.page_footer()
    st.stop()

c1, c2 = st.columns([2, 3], vertical_alignment="bottom")
with c1:
    grade_label = st.segmented_control(
        "Leyes de diseño", list(GRADES), default="Simulación", key="grade"
    )
with c2:
    unsaleable = st.toggle(
        "Sin vender el As alto",
        help="El material cuyo concentrado tendría demasiado As va a botadero. Sin marcar, paga "
        "una penalidad.",
        key="unsaleable",
    )
source = GRADES[grade_label or "Simulación"]
scenario = f"{source}_as" if unsaleable else source
if scenario not in set(summary["scenario"]):
    st.info("Con estas leyes y sin vender el As alto, ningún rajo paga su desmonte.")
    ui.page_footer()
    st.stop()
row = summary[summary["scenario"] == scenario].to_dict("records")[0]


def _millions(column: str) -> str:
    return _number(float(row[column]) / 1e6)


ui.figures(
    [
        (
            _millions("npv_total_p50_usd"),
            "MUSD",
            f"de VAN, P50 (P10–P90: {_millions('npv_total_p10_usd')} a "
            f"{_millions('npv_total_p90_usd')})",
        ),
        (
            _number(100 * float(row["negative_share"])),
            "%",
            "de los casos tiene VAN negativo: rinde menos que el "
            f"{100 * config.finance.discount_rate:g} % exigido",
        ),
        (
            _number(100 * float(row["irr"]), 1),
            "%",
            f"de TIR después de impuestos en el caso base, con {_millions('capex_usd')} MUSD de "
            "inversión inicial",
        ),
        (
            _number(float(row["operating_years"])),
            "años",
            f"de operación, {_number(float(row['ore_t']) / 1e6)} Mt de mineral y "
            f"{_number(float(row['strip_ratio']), 1)} t de estéril por cada una",
        ),
    ]
)

if float(row["npv_usd"]) < 0:
    st.info(
        "En el caso base el plan rinde menos que el "
        f"{100 * config.finance.discount_rate:g} % exigido: con estos supuestos no se haría."
    )

st.subheader("Cuánto podría valer")
st.html(
    f'<p class="mt-hole">El mismo plan con cada realización de la simulación y '
    f"{_number(risk.paths)} trayectorias de precio. El precio explica el "
    f"{_number(100 * float(row['price_share']))} % de la varianza. Parte en "
    f"{_number(economics.revenue.price_usd_oz)} USD/oz y puede subir o bajar, con ese promedio en "
    f"todos los años (el último dato de la serie es {_number(float(row['last_price_usd_oz']))}). "
    "Como pocas trayectorias suben mucho, la mediana queda bajo el caso base."
    + (
        " Además, el caso base usa las leyes del kriging, que dan más oro que la simulación."
        if source == "ok"
        else ""
    )
    + "</p>"
)
st.plotly_chart(
    npv_figure(tables["distribution"], summary, scenario), width="stretch", config=CHART, key="npv"
)
st.html(
    '<p class="mt-hole">El plan no se adapta al precio. Una mina real recortaría o cerraría con '
    "precios bajos y crecería con altos, así que las pérdidas están exageradas y las ganancias se "
    "quedan cortas. Las barras de los extremos juntan todo lo que cae más afuera.</p>"
)

st.subheader("Adónde va el dinero")
taxes = float(row["mining_royalty_usd"]) + float(row["income_tax_usd"])
profit = float(row["npv_pretax_usd"])
st.html(
    '<p class="mt-hole">Suma de toda la vida de la mina en el caso base, sin descontar. El Estado '
    f"recibe {_number(taxes / 1e6)} MUSD: el royalty minero, que depende de las ventas y el "
    f"margen, y el impuesto a la renta de {100 * config.tax.income_rate:g} %, con las reglas de "
    "Chile. La regalía privada es de quien vendió la propiedad. Traídos a valor presente, los "
    f"impuestos bajan el VAN de {_number(profit / 1e6)} a {_millions('npv_usd')} MUSD.</p>"
)
st.html(
    '<p class="mt-hole">Si falta mineral, los costos no bajan del todo: se paga igual el '
    f"{100 * config.fixed_costs.ga_share:g} % de los gastos generales y el "
    f"{100 * config.fixed_costs.processing_share:g} % del costo de planta.</p>"
)
st.plotly_chart(money_figure(row), width="stretch", config=CHART, key="money")

st.subheader("Año a año")
st.html(
    f'<p class="mt-hole">Planta de {schedule.plant_mt_y:g} Mt/año y mina de '
    f"{schedule.mining_mt_y:g} Mt/año. La mina parte antes para destapar el mineral y la "
    f"planta, el año {int(row['plant_start_year'])}. Desde entonces trabaja "
    f"al {_number(100 * float(row['plant_use']))} % de su capacidad"
    + (
        ": hay años en que falta mineral porque primero hay que sacar el estéril de la fase "
        "siguiente."
        if int(row["phases"]) > 1 and float(row["plant_use"]) < 0.95
        else "."
    )
    + " El VAN acumulado sigue los rombos.</p>"
)
st.plotly_chart(years_figure(tables["years"], scenario), width="stretch", config=CHART, key="years")

st.subheader("El rajo por fases")
st.html(
    f'<p class="mt-hole">{int(row["phases"])} fases, de la más clara a la más oscura. El color '
    "muestra qué fase empieza a cavar en cada lugar; las siguientes profundizan.</p>"
    if int(row["phases"]) > 1
    else '<p class="mt-hole">Este plan saca todo el rajo en una sola fase.</p>'
)
st.plotly_chart(
    phase_scene_figure(tables["surface"], scenario),
    width="stretch",
    config={"displaylogo": False},
    key="phases",
)

st.subheader("Hasta dónde conviene cavar")
st.html(
    '<p class="mt-hole">Cada punto es un rajo óptimo dibujado con un precio más bajo o más alto; '
    "el VAN usa siempre el precio base. El plan llega hasta el factor "
    f"{float(row['revenue_factor']):.2f}: lo que queda afuera vale algo sin descontar, pero su "
    "estéril se paga años antes que su oro.</p>"
    if float(row["revenue_factor"]) < 1
    else '<p class="mt-hole">Cada punto es un rajo óptimo dibujado con un precio más bajo o más '
    "alto; el VAN usa siempre el precio base.</p>"
)
st.html(
    f'<p class="mt-hole">El plan tiene a lo más {schedule.max_phases} fases. Con una fase por rajo '
    "saldrían muchas más, a veces con mayor VAN, pero quizá muy angostas para operar.</p>"
)
ties = near_ties(tables["nested"], scenario, 0.1)
if len(ties) > 2:
    low, high = ties["revenue_factor"].min(), ties["revenue_factor"].max()
    worst, best = ties["npv_plan_usd"].min() / 1e6, ties["npv_plan_usd"].max() / 1e6
    st.html(
        f'<p class="mt-hole">El mejor rajo gana por poco: los de factor {low:.2f} a {high:.2f} '
        f"valen entre {_number(worst)} y {_number(best)} MUSD. Un cambio chico en los supuestos "
        "puede elegir otro, con más o menos años de operación.</p>"
    )
st.plotly_chart(
    nested_figure(tables["nested"], scenario), width="stretch", config=CHART, key="nested"
)

if not tables["sensitivity"].empty:
    st.subheader("Si los supuestos fueran otros")
    base = summary[summary["scenario"] == SENSITIVITY_SCENARIO].to_dict("records")[0]
    st.html(
        '<p class="mt-hole">Cada barra cambia un solo supuesto y vuelve a elegir el plan. Parte de '
        f"{_number(float(base['npv_usd']) / 1e6)} MUSD, con las leyes de la simulación y el As "
        "penalizado.</p>"
    )
    st.plotly_chart(
        plan_sensitivity_figure(tables["sensitivity"]),
        width="stretch",
        config=CHART,
        key="sensitivity",
    )


def _show_case(result: dict[str, Any], current: Mapping[Any, Any]) -> None:
    """Resultado de un caso junto al plan vigente."""
    if not result["feasible"]:
        st.info("Con estos supuestos, ningún mineral paga la planta.")
        return
    npv = float(result["npv_usd"])
    change = _number(round((npv - float(current["npv_usd"])) / 1e6))  # entero: sin "-0"
    change = change if change.startswith("-") else f"+{change}"
    irr = "—" if result["irr"] is None else _number(100 * float(result["irr"]), 1)
    ui.figures(
        [
            (
                _number(npv / 1e6),
                "MUSD",
                f"de VAN después de impuestos ({change} respecto del plan vigente)",
            ),
            (
                irr,
                "%" if result["irr"] is not None else "",
                f"de TIR; paga {_number(float(result['taxes_usd']) / 1e6)} MUSD de "
                "impuestos en total, sin descontar",
            ),
            (_number(float(result["operating_years"])), "años", "de operación"),
            (_number(float(result["ore_t"]) / 1e6), "Mt", "de mineral a planta"),
        ]
    )
    if result["largest_pit"]:
        st.html(
            '<p class="mt-hole">El plan ocupa el rajo más grande que se calculó. Con este precio '
            "podría convenir uno mayor, así que el VAN puede quedar corto.</p>"
        )
    years = tables["years"]
    st.plotly_chart(
        case_figure(
            pd.DataFrame(result["years"]), years[years["scenario"] == SENSITIVITY_SCENARIO]
        ),
        width="stretch",
        config=CHART,
        key="case",
    )


@st.fragment
def try_case(current: Mapping[Any, Any], drawn: str) -> None:
    """Formulario de supuestos: solo se vuelve a dibujar esta sección, no la página.

    Args:
        current: plan vigente, con el que se compara.
        drawn: versión de los datos con que se dibujó la página.
    """
    limits = ui.case_limits(root)
    # Nombre en la API → rótulo, valor vigente, escala a la unidad mostrada, paso y formato.
    fields: dict[str, tuple[str, float, float, float, str]] = {
        "price_usd_oz": ("Oro (USD/oz)", economics.revenue.price_usd_oz, 1, 50, "%.0f"),
        "cost_factor": ("Costos de operación (% del vigente)", 1, 100, 5, "%.0f %%"),
        "capex_factor": ("Inversión inicial (% de la vigente)", 1, 100, 5, "%.0f %%"),
        "discount_rate": ("Descuento anual (%)", config.finance.discount_rate, 100, 0.5, "%.1f %%"),
        "plant_mt_y": ("Planta (Mt/año)", schedule.plant_mt_y, 1, 0.5, "%.1f"),
        "mining_mt_y": ("Mina (Mt/año)", schedule.mining_mt_y, 1, 5, "%.0f"),
    }
    with st.form("case_form"):
        chosen = {}
        cells: list[Any] = []
        for k, (name, (label, value, scale, step, form)) in enumerate(fields.items()):
            cells += st.columns(3, gap="medium") if k % 3 == 0 else []
            low, high = limits[name]
            chosen[name] = cells[k].slider(
                label,
                min_value=float(low * scale),
                max_value=float(high * scale),
                value=float(value * scale),
                step=float(step),
                format=form,
                key=f"case_{name}",
            )
        asked = st.form_submit_button("Calcular el VAN", type="primary")
    if asked:
        changes = {
            name: chosen[name] / scale
            for name, (_, value, scale, _, _) in fields.items()
            if not math.isclose(chosen[name], value * scale)
        }
        st.session_state.pop("case", None)
        try:
            with st.spinner("Rehaciendo el plan…"):
                result = ui.solve_case(changes)
            # El caso usa los datos de ahora: si hubo una carga, el plan de la página ya es otro.
            if ui.version("plan", fresh=True) == drawn:
                st.session_state["case"] = (drawn, result)
            else:
                st.info(ui.RELOAD)
        except ApiError as exc:
            st.error(f"No se pudo calcular: {exc}.")
    solved_with, solved = st.session_state.get("case", ("", None))
    if solved is not None and solved_with == drawn:
        _show_case(solved, current)


current_plan = summary[summary["scenario"] == SENSITIVITY_SCENARIO].to_dict("records")
if current_plan:
    st.subheader("Prueba otros supuestos")
    st.html(
        '<p class="mt-hole">Cambia lo que quieras y el plan se rehace: otras fases, otro ritmo y '
        "otro VAN, con las leyes de la simulación y el As penalizado. Elige entre los mismos rajos "
        "ya calculados y da un solo valor, sin el riesgo por ley ni por precio.</p>"
    )
    try_case(current_plan[0], ui.version("plan"))

st.subheader("Los planes en números")
NUM: Final = st.column_config.NumberColumn
st.dataframe(
    pd.DataFrame(
        {
            "name": summary["scenario"].map(SCENARIO_LABELS),
            "ore": summary["ore_t"] / 1e6,
            "cutoff": summary["cutoff_gpt"],
            "ounces": summary["recovered_ounces"] / 1e3,
            "years": summary["operating_years"],
            "pretax": summary["npv_pretax_usd"] / 1e6,
            "npv": summary["npv_usd"] / 1e6,
            "p50": summary["npv_total_p50_usd"] / 1e6,
            "irr": 100 * summary["irr"],
        }
    ),
    hide_index=True,
    placeholder="—",
    width="stretch",
    column_config={
        "name": "Plan",
        "ore": NUM("Mineral (Mt)", format="%.0f"),
        "cutoff": NUM("Corte sin As (g/t)", format="%.2f"),
        "ounces": NUM("koz recuperables", format="%.0f"),
        "years": NUM("Años", format="%.0f"),
        "pretax": NUM("VAN sin impuestos (MUSD)", format="%.0f"),
        "npv": NUM("VAN base (MUSD)", format="%.0f"),
        "p50": NUM("VAN P50 (MUSD)", format="%.0f"),
        "irr": NUM("TIR (%)", format="%.1f"),
    },
)
st.html(
    '<p class="mt-hole">Fuentes y supuestos en <code>configs/mine_plan.yaml</code>; método y '
    "tablas completas en <code>reports/plan_minero.md</code>.</p>"
)
ui.page_footer()
