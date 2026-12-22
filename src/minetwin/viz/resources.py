"""Figuras de recursos (tarea 5.3): curvas tonelaje-ley con bandas y tonelaje por certeza.

Dos series fijas toman los dos primeros tonos de la paleta categórica: la SGS (azul, con su banda
P10–P90) y el OK (naranjo). Toneladas, ley y onzas van en figuras separadas, sin doble eje: la
página las pone lado a lado y en el celular se apilan.
"""

from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from minetwin.block_model.resources_io import PROBABILITY_TABLE, SUMMARY_TABLE
from minetwin.viz.theme import BENCH, DOMAIN_PALETTE, PENCIL, plotly_template

PANELS: Final = {
    "tonnes": ("Toneladas (Mt, escala log)", 1e-6, ".1f"),
    "grade_gpt": ("Ley media (g/t Au)", 1.0, ".2f"),
    "ounces": ("Metal (koz Au)", 1e-3, ",.0f"),
}
"""Métrica → (título, escala, formato)."""
SGS_COLOR: Final = DOMAIN_PALETTE[0]
SGS_BAND: Final = "rgba(51, 140, 237, 0.28)"
OK_COLOR: Final = DOMAIN_PALETTE[1]


def resources_stamp(gold_dir: Path) -> float:
    """Marca de versión de los recursos (fecha de `grade_tonnage_summary`; 0 si no existe)."""
    path = gold_dir / f"{SUMMARY_TABLE}.parquet"
    return path.stat().st_mtime if path.is_file() else 0.0


def load_resources(gold_dir: Path) -> dict[str, pd.DataFrame]:
    """Lee las tablas gold de recursos que usa la web.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        `summary` (curvas con bandas) y `probability` (tonelaje por certeza).

    Raises:
        FileNotFoundError: si falta alguna tabla.
    """
    names = {"summary": SUMMARY_TABLE, "probability": PROBABILITY_TABLE}
    paths = {key: gold_dir / f"{name}.parquet" for key, name in names.items()}
    missing = [p.name for p in paths.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing} en {gold_dir}: corre `make resources`")
    return {key: pd.read_parquet(path) for key, path in paths.items()}


def grade_tonnage_figure(
    summary: pd.DataFrame,
    domain: str,
    category: str,
    metric: str,
    cutoff_gpt: float,
    height: int = 320,
) -> go.Figure:
    """Una métrica según la ley de corte, con la banda P10–P90 de la SGS y el OK.

    Args:
        summary: tabla `grade_tonnage_summary`.
        domain: dominio (o `TOTAL`).
        category: agrupación de categorías.
        metric: clave de `PANELS` (`tonnes`, `grade_gpt` u `ounces`).
        cutoff_gpt: ley de corte marcada (g/t).
        height: alto (px).

    Returns:
        Banda, P50 y OK. Las toneladas van en escala logarítmica: a corte 0 son varias veces las
        de los cortes de interés.
    """
    title, scale, fmt = PANELS[metric]
    data = summary[(summary["domain"] == domain) & (summary["category"] == category)].sort_values(
        "cutoff_gpt"
    )
    log = metric == "tonnes"
    some = data[data[f"{metric}_p50"].notna() & ((data[f"{metric}_p10"] > 0) | (not log))]
    x = some["cutoff_gpt"].to_numpy(dtype=np.float64)
    low, mid, high = (
        some[f"{metric}_{p}"].to_numpy(dtype=np.float64) * scale for p in ("p10", "p50", "p90")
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
                name="SGS P10–P90",
            ),
            go.Scatter(
                x=x,
                y=mid,
                mode="lines",
                line={"color": SGS_COLOR, "width": 2},
                name="SGS P50",
                customdata=np.column_stack([low, high]),
                hovertemplate=f"SGS %{{y:{fmt}}} (%{{customdata[0]:{fmt}}}–"
                f"%{{customdata[1]:{fmt}}})<extra></extra>",
            ),
            go.Scatter(
                x=data["cutoff_gpt"],
                y=data[f"{metric}_ok"] * scale,
                mode="lines",
                line={"color": OK_COLOR, "width": 2, "dash": "dash"},
                name="Kriging OK",
                hovertemplate=f"OK %{{y:{fmt}}}<extra></extra>",
            ),
        ]
    )
    fig.add_vline(x=cutoff_gpt, line={"color": PENCIL, "width": 1, "dash": "dot"})
    _layout(fig, height)
    fig.update_layout(
        title={"text": title, "font": {"color": PENCIL, "size": 14}, "x": 0},
        margin={"t": 40},
        showlegend=False,
        hovermode="x unified",
    )
    fig.update_xaxes(title_text="Ley de corte (g/t)", rangemode="tozero", hoverformat=".2f")
    if log:
        fig.update_yaxes(type="log", dtick=1)
    else:
        fig.update_yaxes(rangemode="tozero")
    return fig


def probability_figure(
    probability: pd.DataFrame, domain: str, category: str, height: int = 320
) -> go.Figure:
    """Toneladas de los bloques que superan el corte con al menos cada probabilidad.

    Args:
        probability: tabla `probability_tonnage`.
        domain: dominio (o `TOTAL`).
        category: agrupación de categorías.
        height: alto (px).

    Returns:
        Curva decreciente: a la derecha, solo el material casi seguro.
    """
    data = probability[
        (probability["domain"] == domain) & (probability["category"] == category)
    ].sort_values("probability")
    fig = go.Figure(
        go.Scatter(
            x=data["probability"],
            y=data["tonnes"] / 1e6,
            mode="lines+markers",
            line={"color": SGS_COLOR, "width": 2},
            marker={"size": 8, "color": SGS_COLOR, "line": {"color": BENCH, "width": 2}},
            hovertemplate="%{y:.1f} Mt con probabilidad ≥ %{x:.0%}<extra></extra>",
        )
    )
    _layout(fig, height)
    fig.update_layout(showlegend=False)
    fig.update_xaxes(
        title_text="Probabilidad de superar el corte", tickformat=".0%", range=[0, 1.02]
    )
    fig.update_yaxes(title_text="Mt", rangemode="tozero")
    return fig


def _layout(fig: go.Figure, height: int) -> None:
    fig.update_layout(
        template=plotly_template(),
        height=height,
        margin={"l": 56, "r": 16, "t": 16, "b": 56},
    )
