"""Figuras de la validación de dominios: boxplots de ley y perfiles de contacto (tarea 3.1).

Usan las tablas gold de `minetwin.geology.domain_validation` y el sistema visual de
`minetwin.viz.theme`. Unidades: Au en g/t (eje log); distancia al contacto en m.
"""

import math
from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

from minetwin.config import DomainsConfig
from minetwin.geology.domain_validation import TABLES
from minetwin.viz.theme import BENCH, LIMONITE, PENCIL, plotly_template

_TICKS_GPT = (0.001, 0.01, 0.1, 1.0, 10.0)
_FINE_TICKS_GPT = tuple(m * 10.0**e for e in range(-3, 2) for m in (1.0, 2.0, 5.0))


def load_domain_tables(gold_dir: Path) -> dict[str, pd.DataFrame]:
    """Lee las tablas gold de la validación de dominios.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        Nombre de tabla → tabla (`minetwin.geology.domain_validation.TABLES`).

    Raises:
        FileNotFoundError: si falta alguna tabla.
    """
    paths = {name: gold_dir / f"{name}.parquet" for name in TABLES}
    missing = [p.name for p in paths.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing} en {gold_dir}: corre `make domains`")
    return {name: pd.read_parquet(path) for name, path in paths.items()}


def estimation_domain_colors(
    config: DomainsConfig, lithology_colors: Mapping[str, str]
) -> dict[str, str]:
    """Color de cada dominio de estimación: el de su primera litología (mismo color que el visor).

    Args:
        config: dominios de estimación.
        lithology_colors: dominio litológico → color.

    Returns:
        Código de dominio de estimación → color.
    """
    return {
        code: lithology_colors.get(members[0], BENCH)
        for code, members in config.estimation_domains.items()
    }


def _log_axis(title: str, ticks: tuple[float, ...] = _TICKS_GPT) -> dict[str, object]:
    return {
        "type": "log",
        "tickvals": list(ticks),
        "ticktext": [f"{t:g}" for t in ticks],
        "title": {"text": title},
    }


def domain_boxplot(stats: pd.DataFrame, level: str, colors: Mapping[str, str]) -> go.Figure:
    """Boxplots de Au por dominio con los cuantiles ponderados ya calculados.

    La caja va de P25 a P75 con la mediana; los bigotes, de P10 a P90; la línea discontinua es la
    media.

    Args:
        stats: tabla gold `domain_grade_stats` (leyes en g/t).
        level: `estimación` o `litológico`.
        colors: dominio → color.

    Returns:
        Figura Plotly (eje de ley en escala log).
    """
    part = stats[stats["level"] == level].sort_values("mean_gpt", ascending=False)
    fig = go.Figure()
    for row in part.to_dict("records"):
        domain = str(row["domain"])
        color = colors.get(domain, BENCH)
        fig.add_trace(
            go.Box(
                name=domain,
                x=[domain],
                q1=[row["p25_gpt"]],
                median=[row["p50_gpt"]],
                q3=[row["p75_gpt"]],
                lowerfence=[row["p10_gpt"]],
                upperfence=[row["p90_gpt"]],
                mean=[row["mean_gpt"]],
                boxmean=True,
                marker={"color": color},
                line={"color": color, "width": 2},
                fillcolor="rgba(0,0,0,0)",
                width=0.5,
                hovertemplate=(
                    f"<b>{domain}</b><br>{int(row['n'])} tramos ensayados, {row['metres']:,.0f} m"
                    "<extra></extra>"
                ),
                showlegend=False,
            )
        )
    fig.update_layout(
        template=plotly_template(),
        height=420,
        margin={"l": 64, "r": 16, "t": 16, "b": 40},
        yaxis=_log_axis("Au (g/t, escala log)"),
    )
    return fig


def contact_profile_figure(
    profiles: pd.DataFrame,
    level: str,
    pair: str,
    near_m: float,
    colors: Mapping[str, str],
) -> go.Figure:
    """Perfil de ley de Au contra la distancia al contacto de un par de dominios.

    Args:
        profiles: tabla gold `contact_profiles`.
        level: `estimación` o `litológico`.
        pair: par `A|B` (orden alfabético).
        near_m: franja "cerca del contacto" que se sombrea (m).
        colors: dominio → color.

    Returns:
        Figura con una curva por lado (A a la izquierda, B a la derecha) y el contacto en 0.

    Raises:
        ValueError: si el par no tiene perfil en ese nivel.
    """
    part = profiles[(profiles["level"] == level) & (profiles["pair"] == pair)]
    if part.empty:
        raise ValueError(f"sin perfil para {pair} ({level})")
    fig = go.Figure()
    for domain in pair.split("|"):
        side = part[part["domain"] == domain].sort_values("distance_m")
        fig.add_trace(
            go.Scatter(
                x=side["distance_m"],
                y=side["au_gpt"],
                mode="lines+markers",
                name=domain,
                line={"color": colors.get(domain, BENCH), "width": 2.5},
                marker={"size": 8, "line": {"color": "#1E2528", "width": 2}},
                customdata=side[["metres", "n_contacts"]].to_numpy(),
                hovertemplate=(
                    f"<b>{domain}</b><br>%{{x:+.0f}} m del contacto<br>Au %{{y:.3f}} g/t<br>"
                    "%{customdata[0]:,.0f} m en %{customdata[1]} contactos<extra></extra>"
                ),
            )
        )
    fig.add_vrect(
        x0=-near_m, x1=near_m, fillcolor=LIMONITE, opacity=0.08, line_width=0, layer="below"
    )
    fig.add_vline(x=0, line={"color": PENCIL, "width": 1, "dash": "dot"})
    low = max(float(part["au_gpt"].min()), _TICKS_GPT[0])
    high = float(part["au_gpt"].max())
    fig.update_layout(
        template=plotly_template(),
        height=420,
        margin={"l": 64, "r": 16, "t": 16, "b": 48},
        legend={"orientation": "h", "x": 0, "y": 1.06},
        xaxis={"title": {"text": "Distancia al contacto (m)"}, "zeroline": False},
        yaxis={
            **_log_axis("Au medio (g/t, escala log)", _FINE_TICKS_GPT),
            "range": [math.log10(low) - 0.2, math.log10(high) + 0.2],
        },
    )
    return fig
