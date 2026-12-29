"""Figura de la validación del modelo de ley, que se guarda en MLflow (tarea 7.2)."""

from typing import Final

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from minetwin.ml.grade import MODELS
from minetwin.ml.ml_io import total_metric
from minetwin.ml.spatial_cv import SCHEME_LABELS

BASALT: Final = "#1E2528"
"""Fondo."""
CORE_TRAY: Final = "#273034"
"""Fondo de las etiquetas."""
BENCH: Final = "#3A464B"
"""Grilla y bordes."""
LOGSHEET: Final = "#E8E3D6"
"""Texto principal."""
PENCIL: Final = "#A3ABAD"
"""Texto de los ejes."""
FONT_FAMILY: Final = "Barlow, 'Segoe UI', sans-serif"
MODEL_COLORS: Final = {
    "geochem": "#338CED",
    "geochem_position": "#00A888",
    "domain_mean": "#6B777C",
    "kriging": "#E76624",
}


def plotly_template() -> go.layout.Template:
    """Plantilla Plotly con los tokens del sistema visual.

    Returns:
        Plantilla para `layout.template`.
    """
    axis = {
        "gridcolor": BENCH,
        "linecolor": BENCH,
        "zerolinecolor": BENCH,
        "tickcolor": BENCH,
        "tickfont": {"color": PENCIL, "size": 12},
        "title": {"font": {"color": PENCIL, "size": 13}},
    }
    return go.layout.Template(
        layout={
            "paper_bgcolor": BASALT,
            "plot_bgcolor": BASALT,
            "font": {"family": FONT_FAMILY, "color": LOGSHEET, "size": 13},
            "separators": ". ",  # punto decimal y espacio de miles, como en los textos
            "xaxis": axis,
            "yaxis": axis,
            "hoverlabel": {
                "bgcolor": CORE_TRAY,
                "bordercolor": BENCH,
                "font": {"family": FONT_FAMILY, "color": LOGSHEET, "size": 13},
            },
            "legend": {"bgcolor": "rgba(0,0,0,0)", "font": {"color": LOGSHEET}},
            "margin": {"l": 0, "r": 0, "t": 0, "b": 0},
        }
    )


def _layout(fig: go.Figure, height: int) -> None:
    fig.update_layout(
        template=plotly_template(),
        height=height,
        margin={"l": 10, "r": 10, "t": 34, "b": 10},
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0},
    )


def scheme_figure(metrics: pd.DataFrame, height: int = 400) -> go.Figure:
    """R² de cada modelo según qué se deja fuera al validar.

    Args:
        metrics: tabla `ml_grade_metrics`.
        height: alto (px).

    Returns:
        Una línea por modelo; las barras van del peor al mejor reparto de los grupos.
    """
    mean, low, high = (total_metric(metrics, "r2", how) for how in ("mean", "min", "max"))
    labels = [SCHEME_LABELS[str(s)] for s in mean.columns]
    fig = go.Figure()
    for model, color in MODEL_COLORS.items():
        if model not in mean.index:
            continue
        y, least, most = (t.loc[model].to_numpy(dtype=np.float64) for t in (mean, low, high))
        fig.add_trace(
            go.Scatter(
                x=labels,
                y=y,
                name=MODELS[model],
                mode="lines+markers",
                line={
                    "color": color,
                    "width": 2,
                    "dash": "dot" if model == "domain_mean" else None,
                },
                marker={"size": 10, "color": color, "line": {"color": BASALT, "width": 2}},
                error_y={
                    "type": "data",
                    "symmetric": False,
                    "array": most - y,
                    "arrayminus": y - least,
                    "color": color,
                    "thickness": 1.5,
                    "width": 4,
                },
                customdata=np.column_stack([least, most]),
                hovertemplate=f"{MODELS[model]}<br>%{{x}}: R² %{{y:.2f}} "
                "(%{customdata[0]:.2f} a %{customdata[1]:.2f})<extra></extra>",
            )
        )
    fig.add_hline(y=0, line={"color": PENCIL, "width": 1})
    _layout(fig, height)
    fig.update_xaxes(title_text="Lo que se deja fuera, cada vez más lejos de los datos →")
    fig.update_yaxes(title_text="Varianza explicada (R²)", tickformat=".1f")
    return fig
