"""Figuras de la validación de la SGS (tarea 5.2): reproducción de variograma e histograma.

Tres series fijas toman los tres primeros tonos de la paleta categórica, en orden: realizaciones
(azul), modelo (naranjo) y datos (verde).
"""

from pathlib import Path
from typing import Final, Literal

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from minetwin.geostats.sgs_validation_io import (
    HISTOGRAM_TABLE,
    REFERENCE,
    SUMMARY_TABLE,
    VARIOGRAM_TABLE,
)
from minetwin.viz.theme import BENCH, DOMAIN_PALETTE, plotly_template

Space = Literal["ns", "grade"]
SERIES: Final = {
    "sim": ("Realizaciones", DOMAIN_PALETTE[0]),
    "model": ("Modelo", DOMAIN_PALETTE[1]),
    "data": ("Datos", DOMAIN_PALETTE[2]),
}
DIRECTIONS: Final = {"mayor": "Mayor", "menor": "Menor", "vertical": "Vertical"}
STATISTICS: Final = {"p10": "P10", "p50": "P50", "mean": "Media", "p90": "P90"}
NAMES: Final = {
    "histogram": HISTOGRAM_TABLE,
    "variogram": VARIOGRAM_TABLE,
    "summary": SUMMARY_TABLE,
}


def simulation_stamp(gold_dir: Path) -> float:
    """Marca de versión de la validación de la SGS (fecha de `sgs_validation_summary`; 0 si no)."""
    path = gold_dir / f"{SUMMARY_TABLE}.parquet"
    return path.stat().st_mtime if path.is_file() else 0.0


def load_simulation(gold_dir: Path) -> dict[str, pd.DataFrame]:
    """Lee las tablas gold de la validación de la SGS.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        `histogram`, `variogram` y `summary`.

    Raises:
        FileNotFoundError: si falta alguna tabla.
    """
    paths = {key: gold_dir / f"{name}.parquet" for key, name in NAMES.items()}
    missing = [p.name for p in paths.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing} en {gold_dir}: corre `make sgs-validation`")
    return {key: pd.read_parquet(path) for key, path in paths.items()}


def variogram_figure(variogram: pd.DataFrame, domain: str, height: int = 380) -> go.Figure:
    """Reproducción del variograma: una columna por dirección con una sola escala γ.

    Args:
        variogram: tabla `sgs_validation_variogram`.
        domain: código del dominio.
        height: alto (px).

    Returns:
        Por dirección: banda P10–P90 y media de las realizaciones, modelo y experimental de
        los datos (normal scores).
    """
    data = variogram[variogram["domain"] == domain]
    fig = make_subplots(
        rows=1,
        cols=3,
        shared_yaxes=True,
        subplot_titles=list(DIRECTIONS.values()),
        horizontal_spacing=0.04,
    )
    sim_label, sim_color = SERIES["sim"]
    model_label, model_color = SERIES["model"]
    data_label, data_color = SERIES["data"]
    for col, direction in enumerate(DIRECTIONS, start=1):
        d = data[(data["direction"] == direction) & data["gamma_mean"].notna()].sort_values("lag")
        x = d["mean_distance_m"]
        first = col == 1
        fig.add_trace(
            go.Scatter(
                x=np.r_[x, x[::-1]],
                y=np.r_[d["gamma_p90"], d["gamma_p10"][::-1]],
                fill="toself",
                fillcolor="rgba(51, 140, 237, 0.22)",
                line={"width": 0},
                hoverinfo="skip",
                name="P10–P90 realizaciones",
                showlegend=first,
                legendgroup="band",
            ),
            row=1,
            col=col,
        )
        fig.add_trace(
            go.Scatter(
                x=x,
                y=d["gamma_mean"],
                mode="lines",
                line={"color": sim_color, "width": 2},
                name=sim_label,
                showlegend=first,
                legendgroup="sim",
                hovertemplate="%{x:.0f} m: γ %{y:.2f}<extra>realizaciones</extra>",
            ),
            row=1,
            col=col,
        )
        fig.add_trace(
            go.Scatter(
                x=x,
                y=d["gamma_model"],
                mode="lines",
                line={"color": model_color, "width": 2, "dash": "dash"},
                name=model_label,
                showlegend=first,
                legendgroup="model",
                hovertemplate="%{x:.0f} m: γ %{y:.2f}<extra>modelo</extra>",
            ),
            row=1,
            col=col,
        )
        points = d[d["gamma_data"].notna()]
        fig.add_trace(
            go.Scatter(
                x=points["mean_distance_m"],
                y=points["gamma_data"],
                mode="markers",
                marker={"size": 8, "color": data_color, "line": {"color": BENCH, "width": 2}},
                name=data_label,
                showlegend=first,
                legendgroup="data",
                hovertemplate="%{x:.0f} m: γ %{y:.2f}<extra>datos</extra>",
            ),
            row=1,
            col=col,
        )
        fig.update_xaxes(title_text="Distancia (m)", rangemode="tozero", row=1, col=col)
    fig.update_yaxes(title_text="γ (normal scores)", rangemode="tozero", row=1, col=1)
    fig.update_layout(
        template=plotly_template(),
        height=height,
        margin={"l": 64, "r": 16, "t": 56, "b": 56},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.12, "x": 0},
        hovermode="closest",
    )
    return fig


def histogram_figure(
    histogram: pd.DataFrame, domain: str, space: Space, height: int = 320
) -> go.Figure:
    """Cuantiles y media de cada realización frente a la referencia.

    Args:
        histogram: tabla `sgs_validation_histogram`.
        domain: código del dominio.
        space: `ns` (frente a N(0, 1)) o `grade` (frente a los datos desagrupados, en g/t).
        height: alto (px).

    Returns:
        Un punto por realización y estadístico, y la referencia como rombo.
    """
    data = histogram[(histogram["domain"] == domain) & (histogram["space"] == space)]
    scale = 1.0 if space == "ns" else 1 / 1000
    sims = data[data["realization"] != REFERENCE]
    reference = data[data["realization"] == REFERENCE]
    labels = list(STATISTICS.values())
    sim_label, sim_color = SERIES["sim"]
    data_label, data_color = SERIES["data"]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=np.repeat(labels, len(sims)),
            y=np.concatenate([sims[k].to_numpy() * scale for k in STATISTICS]),
            mode="markers",
            marker={"size": 8, "color": sim_color, "opacity": 0.6},
            name=sim_label,
            hovertemplate="%{x}: %{y:.3f}<extra>realización</extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=labels,
            y=[float(reference[k].iloc[0]) * scale for k in STATISTICS] if len(reference) else [],
            mode="markers",
            marker={
                "size": 13,
                "symbol": "diamond",
                "color": data_color,
                "line": {"color": BENCH, "width": 2},
            },
            name="N(0, 1)" if space == "ns" else f"{data_label} (desagrupados)",
            hovertemplate="%{x}: %{y:.3f}<extra>referencia</extra>",
        )
    )
    fig.update_layout(
        template=plotly_template(),
        height=height,
        margin={"l": 64, "r": 16, "t": 16, "b": 40},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
        hovermode="closest",
    )
    fig.update_yaxes(title_text="Normal score" if space == "ns" else "Au (g/t)")
    return fig
