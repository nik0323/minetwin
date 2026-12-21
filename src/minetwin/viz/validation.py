"""Figuras de la validación del modelo de bloques (tarea 4.3).

Swath plots (OK, vecino más cercano y compósitos por franja), dispersión estimado vs real de la
validación cruzada y curvas del QKNA. Tres series fijas toman los tres primeros tonos de la paleta
categórica, en orden (OK, NN, compósitos); las leyes van en g/t.
"""

from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from minetwin.geostats.validation_io import (
    CROSSVAL_TABLE,
    GLOBAL_TABLE,
    QKNA_TABLE,
    SUMMARY_TABLE,
    SWATHS_TABLE,
)
from minetwin.viz.theme import BENCH, DOMAIN_PALETTE, PENCIL, plotly_template

SERIES: Final = {
    "ok": ("Kriging OK", DOMAIN_PALETTE[0]),
    "nn": ("Vecino más cercano", DOMAIN_PALETTE[1]),
    "composites": ("Compósitos", DOMAIN_PALETTE[2]),
}
"""Serie → (rótulo, color), en orden fijo."""
AXIS_TITLES: Final = {"x": "Este (m)", "y": "Norte (m)", "z": "Cota (msnm)"}
LOG_FLOOR_GPT: Final = 0.001
"""Piso de las leyes en la dispersión log-log (g/t): bajo el límite de detección."""
NAMES: Final = {
    "global": GLOBAL_TABLE,
    "swaths": SWATHS_TABLE,
    "crossval": CROSSVAL_TABLE,
    "summary": SUMMARY_TABLE,
    "qkna": QKNA_TABLE,
}


def validation_stamp(gold_dir: Path) -> float:
    """Marca de versión de la validación para la caché de la web.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        Fecha de modificación de `validation_global.parquet` (s desde la época); 0 si no existe.
    """
    path = gold_dir / f"{GLOBAL_TABLE}.parquet"
    return path.stat().st_mtime if path.is_file() else 0.0


def load_validation(gold_dir: Path) -> dict[str, pd.DataFrame]:
    """Lee las tablas gold de la validación.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        `global`, `swaths`, `crossval`, `summary` y `qkna`.

    Raises:
        FileNotFoundError: si falta alguna tabla.
    """
    paths = {key: gold_dir / f"{name}.parquet" for key, name in NAMES.items()}
    missing = [p.name for p in paths.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing} en {gold_dir}: corre `make validation`")
    return {key: pd.read_parquet(path) for key, path in paths.items()}


def _layout(fig: go.Figure, height: int) -> None:
    fig.update_layout(
        template=plotly_template(),
        height=height,
        margin={"l": 64, "r": 16, "t": 16, "b": 56},
        hovermode="x unified",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
    )


def swath_figure(swaths: pd.DataFrame, domain: str, axis: str, height: int = 420) -> go.Figure:
    """Swath plot de un dominio a lo largo de un eje.

    Args:
        swaths: tabla `validation_swaths`.
        domain: código del dominio.
        axis: `x`, `y` o `z`.
        height: alto (px).

    Returns:
        Líneas OK y NN y puntos de la media de compósitos por franja (g/t) contra el centro de
        la franja.
    """
    data = swaths[(swaths["domain"] == domain) & (swaths["axis"] == axis)].sort_values(
        "band_center"
    )
    centre = data["band_center"]
    fig = go.Figure()
    for key, column in (("ok", "ok_mean"), ("nn", "nn_mean")):
        label, color = SERIES[key]
        fig.add_trace(
            go.Scatter(
                x=centre,
                y=data[column] / 1000,
                mode="lines+markers",
                name=label,
                line={"color": color, "width": 2},
                marker={"size": 8, "color": color, "line": {"color": BENCH, "width": 2}},
                hovertemplate="%{y:.3f} g/t",
            )
        )
    label, color = SERIES["composites"]
    fig.add_trace(
        go.Scatter(
            x=centre,
            y=data["composite_mean"] / 1000,
            mode="markers",
            name=label,
            marker={"size": 9, "color": color, "symbol": "diamond"},
            customdata=data["composites"],
            hovertemplate="%{y:.3f} g/t (%{customdata} compósitos)",
        )
    )
    _layout(fig, height)
    fig.update_xaxes(title_text=AXIS_TITLES[axis], tickformat=",d")
    fig.update_yaxes(title_text="Au medio (g/t)", rangemode="tozero")
    return fig


def crossval_figure(
    crossval: pd.DataFrame, domain: str, scheme: str, height: int = 460
) -> go.Figure:
    """Dispersión estimado vs real de la validación cruzada, en log-log.

    Args:
        crossval: tabla `validation_crossval`.
        domain: código del dominio.
        scheme: `hole` o `pad`.
        height: alto (px).

    Returns:
        Un punto por compósito estimado (g/t, con piso `LOG_FLOOR_GPT`) y la recta 1:1.
    """
    data = crossval[
        (crossval["domain"] == domain)
        & (crossval["scheme"] == scheme)
        & crossval["estimate"].notna()
    ]
    estimate = np.clip(data["estimate"].to_numpy(dtype=np.float64) / 1000, LOG_FLOOR_GPT, None)
    true = np.clip(data["true"].to_numpy(dtype=np.float64) / 1000, LOG_FLOOR_GPT, None)
    fig = go.Figure(
        go.Scattergl(
            x=estimate,
            y=true,
            mode="markers",
            name="Compósitos",
            marker={"size": 5, "color": SERIES["ok"][1], "opacity": 0.35},
            customdata=np.column_stack([data["hole_id"], data["depth_from"]])
            if len(data)
            else None,
            hovertemplate=(
                "Estimado %{x:.3f} g/t<br>Real %{y:.3f} g/t<br>"
                "%{customdata[0]} a %{customdata[1]:.0f} m<extra></extra>"
            ),
        )
    )
    top = float(max(estimate.max(initial=1.0), true.max(initial=1.0)))
    fig.add_trace(
        go.Scatter(
            x=[LOG_FLOOR_GPT, top],
            y=[LOG_FLOOR_GPT, top],
            mode="lines",
            name="1:1",
            line={"color": PENCIL, "width": 1, "dash": "dot"},
            hoverinfo="skip",
        )
    )
    _layout(fig, height)
    fig.update_layout(hovermode="closest", showlegend=False)
    # Solo décadas en los ejes: los rótulos intermedios de Plotly (2, 5) ensucian la lectura.
    fig.update_xaxes(title_text="Au estimado (g/t)", type="log", dtick=1)
    fig.update_yaxes(title_text="Au real (g/t)", type="log", dtick=1)
    return fig


def qkna_figure(qkna: pd.DataFrame, domain: str, used: int, height: int = 320) -> go.Figure:
    """Curvas del QKNA: eficiencia y pendiente medias según el máximo de muestras.

    Args:
        qkna: tabla `validation_qkna`.
        domain: código del dominio.
        used: máximo de muestras del modelo (se marca con una línea vertical).
        height: alto (px).

    Returns:
        Dos paneles lado a lado (una escala por panel, sin doble eje).
    """
    data = qkna[qkna["domain"] == domain].sort_values("max_samples")
    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Eficiencia de kriging", "Pendiente de regresión"),
        horizontal_spacing=0.12,
    )
    color = SERIES["ok"][1]
    # Escalas fijas: el autoajuste convierte una curva plana (0.05 de cambio) en una pendiente.
    ranges = {
        "mean_efficiency": [min(-0.5, float(data["mean_efficiency"].min()) - 0.05), 1.0],
        "mean_slope": [0.0, max(1.0, float(data["mean_slope"].max()) + 0.05)],
    }
    for col, column in ((1, "mean_efficiency"), (2, "mean_slope")):
        fig.add_trace(
            go.Scatter(
                x=data["max_samples"],
                y=data[column],
                mode="lines+markers",
                line={"color": color, "width": 2},
                marker={"size": 8, "color": color, "line": {"color": BENCH, "width": 2}},
                hovertemplate="%{x} muestras: %{y:.2f}<extra></extra>",
                showlegend=False,
            ),
            row=1,
            col=col,
        )
        fig.add_vline(x=used, line={"color": PENCIL, "width": 1, "dash": "dot"}, row=1, col=col)
        fig.update_xaxes(title_text="Máximo de muestras", row=1, col=col)
        fig.update_yaxes(range=ranges[column], row=1, col=col)
    _layout(fig, height)
    fig.update_layout(hovermode="closest", margin={"t": 40})
    fig.update_annotations(font={"color": PENCIL, "size": 13})
    return fig
