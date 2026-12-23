"""Panel ejecutivo (cierre de la Fase 6): onzas por categoría, oro por año y alertas.

No calcula nada nuevo: resume las tablas gold de recursos, plan y precios. El oro lleva el mismo
tono que en el resto de la web y las categorías, su rampa azul de confianza.
"""

from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from minetwin.block_model.resources_io import TOTAL
from minetwin.config import EconomicsConfig
from minetwin.economics.prices_io import PriceStatus, market_position
from minetwin.viz.theme import (
    BASALT,
    CATEGORY_COLORS,
    DOMAIN_PALETTE,
    LOGSHEET,
    plotly_template,
)

GOLD_COLOR: Final = DOMAIN_PALETTE[3]
GOLD_BAND: Final = "rgba(201, 133, 0, 0.28)"


@dataclass(frozen=True)
class Alert:
    """Aviso del panel.

    Attributes:
        title: qué pasa, en pocas palabras.
        detail: por qué importa o qué hacer.
    """

    title: str
    detail: str


def ounces_by_category(summary: pd.DataFrame, cutoff_gpt: float) -> pd.DataFrame:
    """Recursos de todo el depósito a la ley de corte más cercana a la pedida.

    Args:
        summary: tabla `grade_tonnage_summary`, con al menos una fila.
        cutoff_gpt: ley de corte del proyecto (g/t Au).

    Returns:
        Una fila por categoría o agrupación, con la categoría como índice.
    """
    cutoffs = summary["cutoff_gpt"].unique()
    nearest = min(cutoffs, key=lambda c: abs(float(c) - cutoff_gpt))
    here: pd.DataFrame = summary[(summary["domain"] == TOTAL) & (summary["cutoff_gpt"] == nearest)]
    table: pd.DataFrame = here.set_index("category")
    return table


def ounces_figure(ounces: pd.DataFrame, height: int = 280) -> go.Figure:
    """Onzas contenidas por categoría, con su P10–P90.

    Args:
        ounces: salida de `ounces_by_category`.
        height: alto (px).

    Returns:
        Barras horizontales en millones de onzas, de mayor a menor confianza. Una categoría vacía
        se muestra en cero: que falte también informa.
    """
    data = ounces.loc[list(CATEGORY_COLORS)]
    p10, p50, p90 = (data[f"ounces_p{p}"].to_numpy(dtype=np.float64) / 1e6 for p in (10, 50, 90))
    fig = go.Figure(
        go.Bar(
            x=p50,
            y=list(data.index),
            orientation="h",
            marker={"color": list(CATEGORY_COLORS.values()), "line": {"width": 0}},
            error_x={
                "type": "data",
                "array": p90 - p50,
                "arrayminus": p50 - p10,
                "color": LOGSHEET,
                "thickness": 1.2,
                "width": 4,
            },
            customdata=np.column_stack([p10, p90]),
            hovertemplate="%{y}: %{x:.2f} Moz (%{customdata[0]:.2f} a %{customdata[1]:.2f})"
            "<extra></extra>",
            showlegend=False,
        )
    )
    for name, value, end in zip(data.index, p50, p90, strict=True):
        fig.add_annotation(
            x=end,
            y=name,
            text=f"{value:.1f}" if value > 0 else "0",
            showarrow=False,
            xanchor="left",
            xshift=8,
            font={"color": LOGSHEET, "size": 13},
        )
    fig.update_layout(
        template=plotly_template(),
        height=height,
        separators=". ",
        bargap=0.4,
        margin={"l": 8, "r": 40, "t": 12, "b": 48},
    )
    fig.update_xaxes(title_text="Oro contenido (millones de oz)", rangemode="tozero", nticks=6)
    fig.update_yaxes(autorange="reversed", showgrid=False, automargin=True)
    return fig


def production_figure(years: pd.DataFrame, scenario: str, height: int = 320) -> go.Figure:
    """Oro recuperado cada año, con la incertidumbre de la ley.

    Args:
        years: tabla `mine_plan`.
        scenario: escenario.
        height: alto (px).

    Returns:
        Mediana y banda P10–P90 de la simulación, del primer al último año con oro (koz).
    """
    data = years[years["scenario"] == scenario].sort_values("year")
    active = data.loc[data["recovered_ounces_p50"] > 0, "year"]
    data = data[data["year"].between(active.min(), active.max())]
    x = data["year"].to_numpy()
    p10, p50, p90 = (
        data[f"recovered_ounces_p{p}"].to_numpy(dtype=np.float64) / 1e3 for p in (10, 50, 90)
    )
    fig = go.Figure(
        [
            go.Scatter(
                x=np.r_[x, x[::-1]],
                y=np.r_[p90, p10[::-1]],
                fill="toself",
                fillcolor=GOLD_BAND,
                mode="lines",
                line={"width": 0},
                hoverinfo="skip",
                name="P10 a P90",
            ),
            go.Scatter(
                x=x,
                y=p50,
                mode="lines+markers",
                line={"color": GOLD_COLOR, "width": 2},
                marker={"size": 8, "line": {"color": BASALT, "width": 2}},
                name="P50",
                customdata=np.column_stack([p10, p90]),
                hovertemplate="Año %{x}: %{y:.0f} koz (%{customdata[0]:.0f} a "
                "%{customdata[1]:.0f})<extra></extra>",
            ),
        ]
    )
    fig.update_layout(
        template=plotly_template(),
        height=height,
        separators=". ",
        margin={"l": 8, "r": 16, "t": 36, "b": 48},
        legend={"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom"},
    )
    fig.update_xaxes(title_text="Año desde el primer gasto", showgrid=False, dtick=2)
    fig.update_yaxes(title_text="koz recuperadas", rangemode="tozero", automargin=True, nticks=6)
    return fig


def project_alerts(ounces: pd.DataFrame | None, npv_usd: float | None) -> list[Alert]:
    """Avisos sobre el recurso y el valor del proyecto.

    Args:
        ounces: salida de `ounces_by_category` (`None` si no hay tabla de recursos).
        npv_usd: VAN del caso base (USD; `None` si no hay plan).

    Returns:
        Avisos, del recurso al valor; vacío si no hay nada que advertir.
    """
    alerts: list[Alert] = []
    if ounces is not None:
        p50 = ounces["ounces_p50"].astype(float)
        classified = float(p50["Clasificado"])
        share = float(p50["Inferido"]) / classified if classified else 0.0
        if not classified:
            alerts.append(
                Alert("No hay recurso clasificado", "Los sondajes quedan muy lejos entre sí.")
            )
        elif share > 0.5:
            who = "Todo el recurso" if share == 1 else f"El {100 * share:.0f} % del recurso"
            alerts.append(
                Alert(
                    f"{who} es Inferido",
                    "Es la categoría de menor confianza: no sustenta reservas ni una decisión de "
                    "inversión.",
                )
            )
    if npv_usd is not None and npv_usd < 0:
        alerts.append(
            Alert(
                "El caso base pierde valor",
                "Con estos supuestos el proyecto rinde menos que lo exigido.",
            )
        )
    return alerts


def price_alerts(
    status: PriceStatus,
    economics: EconomicsConfig,
    last_usd_oz: float,
    plan_last_usd_oz: float | None,
) -> list[Alert]:
    """Avisos sobre el precio del oro.

    Args:
        status: salida de `price_status`.
        economics: `configs/economics.yaml` (precio base y sensibilidad).
        last_usd_oz: último precio del oro (USD/oz troy).
        plan_last_usd_oz: último precio de la serie con que se calculó el plan (USD/oz troy), o
            `None` si no hay plan.

    Returns:
        Avisos, del dato a su uso; vacío si no hay nada que advertir.
    """
    alerts: list[Alert] = []
    if not status.up_to_date:
        alerts.append(
            Alert(
                "Los precios están atrasados",
                f"La serie termina hace {status.months_behind} meses: corre `make prices`.",
            )
        )
    if not status.crosscheck_ok:
        alerts.append(
            Alert("Las fuentes de precio no coinciden", "El detalle está en `reports/precios.md`.")
        )
    if not status.base_ok:
        side = "sobre" if status.base_gap > 0 else "bajo"
        alerts.append(
            Alert(
                "Conviene revisar el precio base",
                f"Está {100 * abs(status.base_gap):.0f} % {side} el promedio de referencia.",
            )
        )
    cases = (*economics.sensitivity.price_usd_oz, economics.revenue.price_usd_oz)
    if not min(cases) <= last_usd_oz <= max(cases):
        alerts.append(
            Alert(
                "El oro salió del rango evaluado",
                f"El último precio está {market_position(last_usd_oz, economics)}.",
            )
        )
    if plan_last_usd_oz is not None and not np.isclose(plan_last_usd_oz, last_usd_oz):
        alerts.append(
            Alert(
                "El plan usa precios anteriores",
                "Se calculó antes de la última actualización de la serie: corre `make plan`.",
            )
        )
    return alerts
