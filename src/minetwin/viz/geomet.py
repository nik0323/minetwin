"""Figuras de geometalurgia (tarea 6.1): curva de recuperación, Au por clase de As y onzas.

El Au que se recupera usa el azul de la simulación (igual que en Recursos) y el que se pierde, el
gris de contexto: el As es la causa, no una serie.
"""

from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from minetwin.config import RecoveryConfig
from minetwin.geomet.geomet_io import BINS_TABLE, SENSITIVITY_TABLE, SUMMARY_TABLE
from minetwin.geomet.recovery import gold_recovery
from minetwin.viz.resources import SGS_BAND, SGS_COLOR
from minetwin.viz.theme import BASALT, DOMAIN_PALETTE, LOGSHEET, PENCIL, plotly_template

RECOVERED_COLOR: Final = SGS_COLOR
LOST_COLOR: Final = "#6B777C"
"""Gris neutro (no se usa como dominio ni como categoría) para el Au que no se recupera."""
ARSENIC_COLOR: Final = DOMAIN_PALETTE[4]


def geomet_stamp(gold_dir: Path) -> float:
    """Marca de versión de la geometalurgia (fecha de `geomet_summary`; 0 si no existe)."""
    path = gold_dir / f"{SUMMARY_TABLE}.parquet"
    return path.stat().st_mtime if path.is_file() else 0.0


def load_geomet(gold_dir: Path) -> dict[str, pd.DataFrame]:
    """Lee las tablas gold de geometalurgia que usa la web.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        `summary`, `bins` y `sensitivity`.

    Raises:
        FileNotFoundError: si falta alguna tabla.
    """
    names = {"summary": SUMMARY_TABLE, "bins": BINS_TABLE, "sensitivity": SENSITIVITY_TABLE}
    paths = {key: gold_dir / f"{name}.parquet" for key, name in names.items()}
    missing = [p.name for p in paths.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing} en {gold_dir}: corre `make geomet`")
    return {key: pd.read_parquet(path) for key, path in paths.items()}


def bin_labels(bins: pd.DataFrame) -> list[str]:
    """Rótulo de cada clase de As: `0–50`, ..., `≥ 2000` (ppm)."""
    return [
        f"{low:g}–{high:g}" if np.isfinite(high) else f"≥ {low:g}"
        for low, high in zip(bins["as_from_ppm"], bins["as_to_ppm"], strict=True)
    ]


def recovery_figure(config: RecoveryConfig, mean_as_ppm: float, height: int = 340) -> go.Figure:
    """Curva supuesta de recuperación según el As, con el As medio del material marcado.

    Args:
        config: parámetros de la curva.
        mean_as_ppm: As medio del material sobre el corte (ppm); NaN = sin marca.
        height: alto (px).

    Returns:
        Curva con el As en escala logarítmica (10 a 10 000 ppm).
    """
    x = np.logspace(1, 4, 181)
    fig = go.Figure(
        go.Scatter(
            x=x,
            y=gold_recovery(x, config),
            mode="lines",
            line={"color": RECOVERED_COLOR, "width": 2},
            hovertemplate="As %{x:.0f} ppm: %{y:.1%}<extra></extra>",
            showlegend=False,
        )
    )
    if np.isfinite(mean_as_ppm) and mean_as_ppm > 0:
        at = float(np.clip(mean_as_ppm, 10.0, 10_000.0))
        value = float(gold_recovery(np.array([mean_as_ppm]), config)[0])
        fig.add_trace(
            go.Scatter(
                x=[at],
                y=[value],
                mode="markers+text",
                marker={
                    "size": 11,
                    "color": ARSENIC_COLOR,
                    "line": {"color": BASALT, "width": 2},
                },
                text=[f"As medio: {mean_as_ppm:.0f} ppm"],
                textposition="bottom left" if at > 100 else "bottom right",
                textfont={"color": LOGSHEET, "size": 13},
                hovertemplate="As medio %{x:.0f} ppm: %{y:.1%}<extra></extra>",
                showlegend=False,
            )
        )
    _layout(fig, height)
    fig.update_xaxes(
        type="log",
        title_text="As del mineral (ppm, escala log)",
        tickvals=[10, 100, 1000, 10_000],
        ticktext=["10", "100", "1 000", "10 000"],
    )
    fig.update_yaxes(title_text="Recuperación de Au", tickformat=".0%", range=[0.5, 1.0])
    return fig


def arsenic_bins_figure(bins: pd.DataFrame, domain: str, height: int = 340) -> go.Figure:
    """Onzas recuperadas y perdidas por clase de As (OK, sobre la ley de corte).

    Args:
        bins: tabla `geomet_arsenic_bins`.
        domain: dominio (o `TOTAL`).
        height: alto (px).

    Returns:
        Barras apiladas: la altura total son las onzas contenidas.
    """
    data = bins[bins["domain"] == domain].sort_values("as_from_ppm")
    labels = bin_labels(data)
    lost = data["ounces"] - data["recovered_ounces"]
    fig = go.Figure(
        [
            go.Bar(
                x=labels,
                y=values / 1e3,
                name=name,
                marker={"color": color, "line": {"color": BASALT, "width": 2}},
                customdata=data["tonnes"] / 1e6,
                hovertemplate=f"{name}: %{{y:,.0f}} koz<br>%{{customdata:.1f}} Mt con "
                "As %{x} ppm<extra></extra>",
            )
            for name, values, color in (
                ("Recuperable", data["recovered_ounces"], RECOVERED_COLOR),
                ("Se pierde", lost, LOST_COLOR),
            )
        ]
    )
    _layout(fig, height)
    fig.update_layout(barmode="stack", bargap=0.35, legend=_legend())
    fig.update_xaxes(title_text="As del bloque (ppm)", type="category")
    fig.update_yaxes(title_text="koz Au", rangemode="tozero")
    return fig


def recoverable_figure(
    summary: pd.DataFrame, domain: str, cutoff_gpt: float, height: int = 340
) -> go.Figure:
    """Onzas contenidas y recuperables según la ley de corte.

    Args:
        summary: tabla `geomet_summary`.
        domain: dominio (o `TOTAL`).
        cutoff_gpt: ley de corte marcada (g/t).
        height: alto (px).

    Returns:
        P50 de ambas y la banda P10–P90 de las recuperables.
    """
    data = summary[summary["domain"] == domain].sort_values("cutoff_gpt")
    x = data["cutoff_gpt"].to_numpy(dtype=np.float64)
    low, mid, high, contained = (
        data[c].to_numpy(dtype=np.float64) / 1e3
        for c in (
            "recovered_ounces_p10",
            "recovered_ounces_p50",
            "recovered_ounces_p90",
            "ounces_p50",
        )
    )
    fig = go.Figure(
        [
            go.Scatter(
                x=np.r_[x, x[::-1]],
                y=np.r_[high, low[::-1]],
                fill="toself",
                fillcolor=SGS_BAND,
                line={"width": 0},
                hoverinfo="skip",
                name="Recuperables P10–P90",
            ),
            go.Scatter(
                x=x,
                y=contained,
                mode="lines",
                line={"color": PENCIL, "width": 2, "dash": "dash"},
                name="Contenidas P50",
                hovertemplate="Contenidas %{y:,.0f} koz<extra></extra>",
            ),
            go.Scatter(
                x=x,
                y=mid,
                mode="lines",
                line={"color": RECOVERED_COLOR, "width": 2},
                name="Recuperables P50",
                customdata=np.column_stack([low, high]),
                hovertemplate="Recuperables %{y:,.0f} koz (%{customdata[0]:,.0f}–"
                "%{customdata[1]:,.0f})<extra></extra>",
            ),
        ]
    )
    fig.add_vline(x=cutoff_gpt, line={"color": PENCIL, "width": 1, "dash": "dot"})
    _layout(fig, height)
    fig.update_layout(hovermode="x unified", legend=_legend())
    fig.update_xaxes(title_text="Ley de corte (g/t)", rangemode="tozero", hoverformat=".2f")
    fig.update_yaxes(title_text="koz Au", rangemode="tozero")
    return fig


def _legend() -> dict[str, object]:
    return {"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom", "traceorder": "normal"}


def _layout(fig: go.Figure, height: int) -> None:
    fig.update_layout(
        template=plotly_template(),
        height=height,
        separators=". ",
        margin={"l": 64, "r": 32, "t": 40, "b": 56},
    )
