"""Figuras de la planta de flotación (tarea 10.1): predicción, modelos, atraso y cambio del proceso.

El modelo principal va en azul, el ensayo en claro y lo de contexto en gris. El naranja marca las
formas de validar que hacen trampa.
"""

from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from minetwin.plant.plant_io import (
    FROZEN,
    INTERPOLATED,
    OK,
    SENSOR_LABELS,
    STATUS_LABELS,
    TABLES,
    number,
)
from minetwin.plant.soft_sensor import LEAKS, MAIN, MODELS
from minetwin.viz.geomet import LOST_COLOR
from minetwin.viz.resources import OK_COLOR, SGS_BAND, SGS_COLOR
from minetwin.viz.theme import (
    BASALT,
    BENCH,
    CORE_TRAY,
    LOGSHEET,
    PENCIL,
    plotly_template,
)

MODEL_COLOR: Final = SGS_COLOR
LEAK_COLOR: Final = OK_COLOR
PSI_COLORSCALE: Final = ((0.0, BENCH), (1.0, "#2A6DB5"))
"""Termina en un azul en que el número claro de la celda se sigue leyendo."""
MAX_PSI: Final = 3.0
"""Tope de la escala de color del PSI; el número de la celda es el real."""


def load_plant(gold_dir: Path) -> dict[str, pd.DataFrame]:
    """Lee las tablas gold de la planta.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        Tabla por nombre (`minetwin.plant.plant_io.TABLES`).

    Raises:
        FileNotFoundError: si falta alguna tabla.
    """
    paths = {name: gold_dir / f"{name}.parquet" for name in TABLES}
    missing = [p.name for p in paths.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing} en {gold_dir}: corre `make plant`")
    return {name: pd.read_parquet(path) for name, path in paths.items()}


def _layout(fig: go.Figure, height: int) -> None:
    fig.update_layout(
        template=plotly_template(),
        height=height,
        margin={"l": 10, "r": 10, "t": 34, "b": 10},
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0},
    )


def forecast_figure(
    hours: pd.DataFrame, known_until: pd.Timestamp | None = None, height: int = 380
) -> go.Figure:
    """Sílice predicha, su rango y el ensayo que llegó después.

    Args:
        hours: filas consecutivas de `plant_hours`.
        known_until: última hora cuyo ensayo ya llegó; `None` muestra todos.
        height: alto (px).

    Returns:
        Banda P10–P90, predicción, ensayos válidos y, aparte, los que no se pueden usar.
    """
    known = (
        hours["silica"]
        if known_until is None
        else hours["silica"].where(hours["hour"] <= known_until)
    )
    bad = hours["status"].isin([FROZEN, INTERPOLATED])
    fig = go.Figure()
    for column, fill in (("p90", None), ("p10", "tonexty")):
        fig.add_trace(
            go.Scatter(
                x=hours["hour"],
                y=hours[column],
                mode="lines",
                line={"width": 0},
                fill=fill,
                fillcolor=SGS_BAND,
                name="Rango P10–P90",
                showlegend=fill is not None,
                hoverinfo="skip",
            )
        )
    fig.add_trace(
        go.Scatter(
            x=hours["hour"],
            y=hours[MAIN],
            customdata=hours[["p10", "p90"]],
            mode="lines",
            line={"color": MODEL_COLOR, "width": 2},
            name="Predicción",
            hovertemplate="Predicción: %{y:.2f} % (%{customdata[0]:.2f} a %{customdata[1]:.2f})"
            "<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=hours["hour"],
            y=known.where(hours["status"] == OK),
            mode="lines+markers",
            line={"color": LOGSHEET, "width": 1.5},
            marker={"size": 4},
            name="Ensayo",
            hovertemplate="Ensayo: %{y:.2f} %<extra></extra>",
        )
    )
    if bad.any():
        fig.add_trace(
            go.Scatter(
                x=hours["hour"],
                y=known.where(bad),
                customdata=hours["status"].map(STATUS_LABELS),
                mode="lines",
                line={"color": PENCIL, "width": 1.5, "dash": "dot"},
                name="Ensayo no utilizable",
                hovertemplate="%{customdata}: %{y:.2f} %<extra></extra>",
            )
        )
    _layout(fig, height)
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(showgrid=False, hoverformat="%d-%m %H:%M", tickformat="%d-%m\n%H:%M")
    fig.update_yaxes(title_text="Sílice en el concentrado (%)", rangemode="tozero")
    return fig


def models_figure(metrics: pd.DataFrame, delay_h: int, height: int = 400) -> go.Figure:
    """R² de cada modelo, con las dos formas de validar que hacen trampa.

    Args:
        metrics: tabla `plant_metrics`.
        delay_h: atraso del laboratorio (h).
        height: alto (px).

    Returns:
        Barras horizontales con su valor, en el orden de `MODELS` y `LEAKS`.
    """
    r2 = metrics[metrics["delay_h"] == delay_h].set_index("model")["r2"]
    groups = (
        ("Modelo principal", {MAIN: MODELS[MAIN]}, MODEL_COLOR),
        ("Otros modelos", {k: v for k, v in MODELS.items() if k != MAIN}, LOST_COLOR),
        ("Con trampa", LEAKS, LEAK_COLOR),
    )
    fig = go.Figure()
    for name, labels, color in groups:
        values = [float(r2[key]) for key in labels]
        fig.add_trace(
            go.Bar(
                x=values,
                y=list(labels.values()),
                orientation="h",
                name=name,
                marker={"color": color, "cornerradius": 4},
                hovertemplate="%{y}: R² %{x:.2f}<extra></extra>",
            )
        )
        # A la derecha del cero también si es negativo: a la izquierda taparía el nombre.
        for label, value in zip(labels.values(), values, strict=True):
            fig.add_annotation(
                x=max(value, 0.0),
                y=label,
                text=number(value, 2),
                showarrow=False,
                xanchor="left",
                xshift=4,
                font={"color": LOGSHEET, "size": 12},
            )
    _layout(fig, height)
    fig.update_layout(barmode="overlay", bargap=0.35)
    order = [*MODELS.values(), *LEAKS.values()]
    fig.update_yaxes(categoryorder="array", categoryarray=order[::-1], automargin=True)
    low, high = min(0.0, float(r2.min())), float(r2.max())
    span = high - low
    fig.update_xaxes(title_text="R²", zeroline=True, zerolinecolor=PENCIL)
    fig.update_xaxes(range=[low - 0.03 * span, high + 0.25 * span])
    return fig


def delay_figure(metrics: pd.DataFrame, height: int = 320) -> go.Figure:
    """R² según las horas que tarda el ensayo.

    Args:
        metrics: tabla `plant_metrics`.
        height: alto (px).

    Returns:
        Una línea para el modelo principal y otra para repetir el último ensayo.
    """
    fig = go.Figure()
    for model, color, dash in ((MAIN, MODEL_COLOR, "solid"), ("last", PENCIL, "dot")):
        part = metrics[metrics["model"] == model].sort_values("delay_h")
        fig.add_trace(
            go.Scatter(
                x=part["delay_h"],
                y=part["r2"],
                mode="lines+markers",
                line={"color": color, "width": 2, "dash": dash},
                marker={"size": 8, "color": color, "line": {"color": BASALT, "width": 2}},
                name=MODELS[model],
                hovertemplate=f"{MODELS[model]}: %{{y:.2f}}<extra></extra>",
            )
        )
    _layout(fig, height)
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(title_text="Atraso del laboratorio (h)", dtick=1, showgrid=False)
    fig.update_yaxes(title_text="R²", zeroline=True, zerolinecolor=BENCH)
    return fig


def drift_figure(drift: pd.DataFrame, height: int = 560) -> go.Figure:
    """Cambio de cada sensor por mes (PSI), del que más cambió al que menos.

    Args:
        drift: tabla `plant_drift`.
        height: alto (px).

    Returns:
        Mapa de calor con el PSI escrito en cada celda.
    """
    table = drift.pivot(index="sensor", columns="month", values="psi")
    table = table.loc[table.max(axis=1).sort_values().index]
    values = table.to_numpy(dtype=np.float64)
    fig = go.Figure(
        go.Heatmap(
            z=values,
            x=[f"{m:%m-%Y}" for m in table.columns],
            y=[SENSOR_LABELS[str(s)] for s in table.index],
            zmin=0,
            zmax=MAX_PSI,
            colorscale=PSI_COLORSCALE,
            showscale=False,
            xgap=2,
            ygap=2,
            text=[[number(v, 2) for v in row] for row in values],
            texttemplate="%{text}",
            hovertemplate="%{y}, %{x}: PSI %{text}<extra></extra>",
            textfont={"color": LOGSHEET},
        )
    )
    _layout(fig, height)
    fig.update_layout(plot_bgcolor=CORE_TRAY)
    fig.update_xaxes(showgrid=False, type="category", side="top")
    fig.update_yaxes(showgrid=False, automargin=True)
    return fig
