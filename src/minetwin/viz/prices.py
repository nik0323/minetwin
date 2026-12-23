"""Figuras de precios del oro (tarea 6.4): serie, promedios y contraste entre fuentes.

El oro lleva siempre el mismo tono; el precio base del proyecto es una línea segmentada clara con su
rótulo, y los rangos de referencia son bandas grises.
"""

from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from minetwin.economics.prices_io import (
    CROSSCHECK_TABLE,
    PRICES_TABLE,
    SOURCES_TABLE,
    SUMMARY_TABLE,
    PriceResult,
    statistic_label,
)
from minetwin.viz.theme import BASALT, DOMAIN_PALETTE, LOGSHEET, PENCIL, plotly_template

GOLD_COLOR: Final = DOMAIN_PALETTE[3]
DIFFERENCE_COLOR: Final = DOMAIN_PALETTE[0]
BAND_COLOR: Final = "rgba(163, 171, 173, 0.14)"


def prices_stamp(gold_dir: Path) -> float:
    """Marca de versión: fecha de `price_sources`, la última en escribirse (0 si no existe)."""
    path = gold_dir / f"{SOURCES_TABLE}.parquet"
    return path.stat().st_mtime if path.is_file() else 0.0


def load_prices(gold_dir: Path) -> PriceResult:
    """Lee las tablas gold de precios.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        Tablas de precios.

    Raises:
        FileNotFoundError: si falta alguna tabla.
    """
    names = (PRICES_TABLE, SUMMARY_TABLE, CROSSCHECK_TABLE, SOURCES_TABLE)
    paths = [gold_dir / f"{name}.parquet" for name in names]
    missing = [p.name for p in paths if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing} en {gold_dir}: corre `make prices`")
    return PriceResult(*(pd.read_parquet(path) for path in paths))


def _money(value: float) -> str:
    return f"{value:,.0f}".replace(",", " ")


def _since(months: pd.Series, years: int | None) -> pd.Series:
    """Meses de los últimos `years` años (todos si es `None`)."""
    if years is None:
        return pd.Series(True, index=months.index)
    recent: pd.Series = months > months.max() - pd.DateOffset(years=years)
    return recent


def price_figure(
    prices: pd.DataFrame,
    base_price_usd_oz: float,
    average_years: int,
    last_years: int | None = None,
    height: int = 440,
) -> go.Figure:
    """Precio mensual del oro, su promedio móvil y el precio base del proyecto.

    Args:
        prices: tabla `gold_price_monthly`.
        base_price_usd_oz: precio base (USD/oz troy).
        average_years: ventana del promedio móvil (años).
        last_years: años que se muestran; `None` = toda la serie.
        height: alto (px).

    Returns:
        Dos líneas y una referencia horizontal.
    """
    data = prices[["month", "gold_usd_oz"]].set_index("month").asfreq("MS").reset_index()
    data["average"] = data["gold_usd_oz"].rolling(12 * average_years).mean()
    data = data[data["month"] <= data.dropna(subset="gold_usd_oz")["month"].max()]
    data = data[_since(data["month"], last_years)]
    fig = go.Figure()
    for column, name, color, dash in (
        ("gold_usd_oz", "Precio mensual", GOLD_COLOR, "solid"),
        ("average", f"Promedio de los {average_years} años previos", PENCIL, "dot"),
    ):
        fig.add_trace(
            go.Scatter(
                x=data["month"],
                y=data[column],
                mode="lines",
                name=name,
                line={"color": color, "width": 2, "dash": dash},
                hovertemplate=f"{name}: %{{y:,.0f}} USD/oz<extra></extra>",
            )
        )
    fig.add_hline(y=base_price_usd_oz, line={"color": LOGSHEET, "width": 1.5, "dash": "dash"})
    fig.add_annotation(
        x=0,
        xref="paper",
        y=base_price_usd_oz,
        text=f"Precio base del proyecto: {_money(base_price_usd_oz)}",
        showarrow=False,
        xanchor="left",
        yanchor="bottom",
        xshift=4,
        font={"color": LOGSHEET, "size": 12},
    )
    fig.update_layout(
        template=plotly_template(),
        height=height,
        separators=". ",
        hovermode="x unified",
        margin={"l": 8, "r": 16, "t": 36, "b": 32},
        legend={"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom"},
    )
    fig.update_xaxes(showgrid=False, hoverformat="%m-%Y")
    fig.update_yaxes(
        title_text="USD/oz troy, nominal", rangemode="tozero", tickformat=",.0f", automargin=True
    )
    return fig


def averages_figure(
    summary: pd.DataFrame,
    base_price_usd_oz: float,
    sensitivity_usd_oz: tuple[float, float],
    height: int = 300,
) -> go.Figure:
    """Último precio y promedios del oro frente a los precios que evalúa el proyecto.

    Args:
        summary: tabla `price_summary`.
        base_price_usd_oz: precio base (USD/oz troy).
        sensitivity_usd_oz: menor y mayor precio evaluado (USD/oz troy).
        height: alto (px).

    Returns:
        Un punto por período, con su valor; la banda es el rango evaluado.
    """
    gold = summary[summary["metal"] == "gold"]
    low, high = sensitivity_usd_oz
    fig = go.Figure(
        go.Scatter(
            x=gold["value_usd_oz"],
            y=[statistic_label(s) for s in gold["statistic"]],
            mode="markers+text",
            marker={"color": GOLD_COLOR, "size": 12, "line": {"color": BASALT, "width": 2}},
            text=[_money(v) for v in gold["value_usd_oz"]],
            textposition="middle right",
            textfont={"color": LOGSHEET, "size": 13},
            cliponaxis=False,
            customdata=np.column_stack(
                [gold["start"].dt.strftime("%m-%Y"), gold["end"].dt.strftime("%m-%Y")]
            ),
            hovertemplate="%{y}: %{x:,.0f} USD/oz<br>%{customdata[0]} a %{customdata[1]}"
            "<extra></extra>",
            showlegend=False,
        )
    )
    fig.add_vrect(x0=low, x1=high, fillcolor=BAND_COLOR, line_width=0, layer="below")
    fig.add_vline(
        x=base_price_usd_oz,
        line={"color": LOGSHEET, "width": 1.5, "dash": "dash"},
        layer="below",
    )
    fig.add_annotation(
        x=base_price_usd_oz,
        y=1,
        yref="paper",
        text=f"Base {_money(base_price_usd_oz)}",
        showarrow=False,
        yanchor="bottom",
        font={"color": LOGSHEET, "size": 12},
    )
    fig.update_layout(
        template=plotly_template(),
        height=height,
        separators=". ",
        margin={"l": 8, "r": 56, "t": 28, "b": 48},
    )
    fig.update_xaxes(title_text="USD/oz troy, nominal", tickformat=",.0f", nticks=5)
    fig.update_yaxes(autorange="reversed", showgrid=False, automargin=True)
    return fig


def crosscheck_figure(
    crosscheck: pd.DataFrame, window_years: int, tolerance: float, height: int = 260
) -> go.Figure:
    """Diferencia mensual del oro entre el Banco Mundial y Cochilco (positiva: el primero es mayor).

    Args:
        crosscheck: tabla `price_crosscheck`.
        window_years: años que se muestran, hasta el último mes común.
        tolerance: diferencia relativa máxima (fracción).
        height: alto (px).

    Returns:
        Una línea en torno a cero (%); la banda es la tolerancia.
    """
    gold = crosscheck[crosscheck["metal"] == "gold"]
    gold = gold[_since(gold["month"], window_years)]
    reach = 125 * max(tolerance, float(gold["relative_difference"].abs().max()))
    fig = go.Figure(
        go.Scatter(
            x=gold["month"],
            y=100 * gold["relative_difference"],
            mode="lines",
            line={"color": DIFFERENCE_COLOR, "width": 2},
            customdata=np.column_stack([gold["price_usd_oz"], gold["reference_usd_oz"]]),
            hovertemplate="%{x|%m-%Y}: %{y:+.2f} %<br>Banco Mundial %{customdata[0]:,.0f}, "
            "Cochilco %{customdata[1]:,.0f} USD/oz<extra></extra>",
            showlegend=False,
        )
    )
    fig.add_hrect(
        y0=-100 * tolerance,
        y1=100 * tolerance,
        fillcolor=BAND_COLOR,
        line_width=0,
        layer="below",
    )
    fig.update_layout(
        template=plotly_template(),
        height=height,
        separators=". ",
        margin={"l": 8, "r": 16, "t": 12, "b": 32},
    )
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(
        title_text="Diferencia (%)",
        range=[-reach, reach],
        zeroline=True,
        zerolinewidth=2,
        nticks=6,
        automargin=True,
    )
    return fig
