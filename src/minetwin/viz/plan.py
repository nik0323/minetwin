"""Figuras del plan minero (6.3 y 6.5): distribución del VAN, años, dinero, fases y rajos anidados.

El signo del VAN es una polaridad: azul sobre cero y rojo bajo cero, siempre con su rótulo. Las
fases son un orden: una rampa azul, más clara = más temprano. Nunca hay dos escalas en un panel.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from minetwin.economics.plan_io import (
    DISTRIBUTION_TABLE,
    NESTED_TABLE,
    PARAMETERS,
    PLAN_TABLE,
    SENSITIVITY_TABLE,
    SUMMARY_TABLE,
    SURFACE_TABLE,
    plan_label,
)
from minetwin.viz.pit import TERRAIN_COLOR, framed, scene_figure, tornado_figure
from minetwin.viz.theme import BASALT, DOMAIN_PALETTE, LOGSHEET, PENCIL, plotly_template

GAIN_COLOR: Final = DOMAIN_PALETTE[0]
LOSS_COLOR: Final = DOMAIN_PALETTE[7]
ORE_COLOR: Final = DOMAIN_PALETTE[3]
WASTE_COLOR: Final = "#6B777B"
PHASE_RAMP: Final = ("#D6E8FD", "#8FBFF5", "#338CED", "#23609F")
"""De la primera fase a la última; con menos fases se toman pasos repartidos."""
RISK_LABELS: Final = {"total": "Ley y precio", "price": "Solo precio", "grade": "Solo ley"}
SEQUENCES: Final = {
    "npv_plan_usd": ("Mejor plan con pocas fases", GAIN_COLOR, "solid"),
    "npv_phased_usd": ("Una fase por rajo", LOGSHEET, "dot"),
    "npv_level_usd": ("Banco a banco", PENCIL, "dash"),
}


def load_plan(gold_dir: Path) -> dict[str, pd.DataFrame]:
    """Lee las tablas gold del plan.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        `nested`, `years`, `summary`, `distribution`, `sensitivity` y `surface`.

    Raises:
        FileNotFoundError: si falta alguna tabla.
    """
    names = {
        "nested": NESTED_TABLE,
        "years": PLAN_TABLE,
        "summary": SUMMARY_TABLE,
        "distribution": DISTRIBUTION_TABLE,
        "sensitivity": SENSITIVITY_TABLE,
        "surface": SURFACE_TABLE,
    }
    paths = {key: gold_dir / f"{name}.parquet" for key, name in names.items()}
    missing = [p.name for p in paths.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing} en {gold_dir}: corre `make plan`")
    return {key: pd.read_parquet(path) for key, path in paths.items()}


def _money(value: float) -> str:
    return f"{value:,.0f}".replace(",", " ")


def npv_figure(
    distribution: pd.DataFrame, summary: pd.DataFrame, scenario: str, height: int = 470
) -> go.Figure:
    """Distribución del VAN y cuánto aporta cada fuente de riesgo.

    Args:
        distribution: tabla `npv_distribution`.
        summary: tabla `plan_summary`.
        scenario: escenario.
        height: alto (px).

    Returns:
        Arriba, histograma del VAN; abajo, en el mismo eje, P10, P50 y P90 por fuente.
    """
    bars = distribution[(distribution["scenario"] == scenario) & (distribution["risk"] == "total")]
    row = summary[summary["scenario"] == scenario].iloc[0]
    low, high = bars["low_usd"] / 1e6, bars["high_usd"] / 1e6
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, row_heights=[0.7, 0.3], vertical_spacing=0.05
    )
    loses = (low + high) / 2 < 0
    share = float(row["negative_share"])
    for mask, name, color in (
        (loses, f"VAN negativo: {100 * share:.0f} %", LOSS_COLOR),
        (~loses, f"VAN positivo: {100 * (1 - share):.0f} %", GAIN_COLOR),
    ):
        fig.add_trace(
            go.Bar(
                x=((low + high) / 2)[mask],
                y=100 * bars["share"][mask],
                width=(high - low)[mask],
                marker={"color": color, "line": {"color": BASALT, "width": 1}},
                name=name,
                customdata=np.column_stack([low[mask], high[mask]]),
                hovertemplate="%{customdata[0]:,.0f} a %{customdata[1]:,.0f} MUSD: %{y:.1f} %"
                "<extra></extra>",
            ),
            row=1,
            col=1,
        )
    for kind, label in reversed(RISK_LABELS.items()):
        p10, p50, p90 = (float(row[f"npv_{kind}_p{p}_usd"]) / 1e6 for p in (10, 50, 90))
        fig.add_trace(
            go.Scatter(
                x=[p10, p50, p90],
                y=[label] * 3,
                mode="lines+markers",
                line={"color": LOGSHEET, "width": 2},
                marker={
                    "color": LOGSHEET,
                    "opacity": 1,
                    "size": [9, 11, 9],
                    "symbol": ["line-ns", "circle", "line-ns"],
                    "line": {"color": LOGSHEET, "width": 2},
                },
                customdata=["P10", "P50", "P90"],
                hovertemplate="%{y}, %{customdata}: %{x:,.0f} MUSD<extra></extra>",
                showlegend=False,
            ),
            row=2,
            col=1,
        )
    base = float(row["npv_usd"]) / 1e6
    fig.add_vline(x=base, line={"color": LOGSHEET, "width": 1.5, "dash": "dot"}, row=1, col=1)
    fig.add_annotation(
        x=base,
        y=1.0,
        yref="y domain",
        text=f"Caso base {_money(base)}",
        showarrow=False,
        xanchor="left",
        xshift=6,
        yanchor="top",
        font={"color": LOGSHEET, "size": 12},
    )
    fig.update_layout(
        template=plotly_template(),
        height=height,
        separators=". ",
        bargap=0,
        barmode="overlay",
        margin={"l": 8, "r": 16, "t": 36, "b": 48},
        legend={"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom"},
    )
    fig.update_yaxes(ticksuffix=" %", rangemode="tozero", automargin=True, row=1, col=1)
    fig.update_yaxes(showgrid=False, automargin=True, row=2, col=1)
    fig.update_xaxes(zeroline=True, zerolinewidth=2, tickformat=",.0f")
    fig.update_xaxes(title_text="VAN después de impuestos (MUSD)", row=2, col=1)
    return fig


def years_figure(years: pd.DataFrame, scenario: str, height: int = 620) -> go.Figure:
    """Roca, oro y VAN acumulado por año.

    Args:
        years: tabla `mine_plan`.
        scenario: escenario.
        height: alto (px).

    Returns:
        Tres paneles con el mismo eje de años.
    """
    data = years[years["scenario"] == scenario]
    fig = make_subplots(
        rows=3,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.09,
        subplot_titles=[
            "Roca movida (Mt)",
            "Oro recuperado (koz), P50 y P10 a P90 de la simulación",
            "VAN acumulado con las leyes de diseño (MUSD)",
        ],
    )
    waste = (data["rock_t"] - data["ore_t"]) / 1e6
    for values, name, color in (
        (data["ore_t"] / 1e6, "Mineral", ORE_COLOR),
        (waste, "Estéril", WASTE_COLOR),
    ):
        fig.add_trace(
            go.Bar(
                x=data["year"],
                y=values,
                name=name,
                marker={"color": color, "line": {"color": BASALT, "width": 1}},
                hovertemplate=f"Año %{{x}}: %{{y:.1f}} Mt de {name.lower()}<extra></extra>",
            ),
            row=1,
            col=1,
        )
    p10, p50, p90 = (data[f"recovered_ounces_p{p}"].to_numpy() / 1e3 for p in (10, 50, 90))
    fig.add_trace(
        go.Bar(
            x=data["year"],
            y=p50,
            marker={"color": ORE_COLOR, "line": {"width": 0}},
            error_y={
                "type": "data",
                "array": p90 - p50,
                "arrayminus": p50 - p10,
                "color": LOGSHEET,
                "thickness": 1.2,
                "width": 3,
            },
            customdata=np.column_stack([p10, p90, data["au_gpt"]]),
            hovertemplate="Año %{x}: %{y:.0f} koz (%{customdata[0]:.0f} a %{customdata[1]:.0f}), "
            "ley de diseño %{customdata[2]:.2f} g/t<extra></extra>",
            showlegend=False,
        ),
        row=2,
        col=1,
    )
    produces = data[data["recovered_ounces"] > 0]
    fig.add_trace(
        go.Scatter(
            x=produces["year"],
            y=produces["recovered_ounces"] / 1e3,
            mode="markers",
            name="Oro con las leyes de diseño",
            marker={
                "color": LOGSHEET,
                "symbol": "diamond",
                "size": 8,
                "line": {"color": BASALT, "width": 1.5},
            },
            hovertemplate="Año %{x}: %{y:.0f} koz con las leyes de diseño<extra></extra>",
        ),
        row=2,
        col=1,
    )
    total = data["cumulative_npv_usd"] / 1e6
    fig.add_trace(
        go.Bar(
            x=data["year"],
            y=total,
            marker={"color": np.where(total < 0, LOSS_COLOR, GAIN_COLOR), "line": {"width": 0}},
            customdata=data["cash_usd"] / 1e6,
            hovertemplate="Año %{x}: %{y:,.0f} MUSD acumulados<br>"
            "Flujo del año %{customdata:,.0f} MUSD<extra></extra>",
            showlegend=False,
        ),
        row=3,
        col=1,
    )
    fig.update_layout(
        template=plotly_template(),
        height=height,
        separators=". ",
        barmode="stack",
        bargap=0.25,
        margin={"l": 8, "r": 8, "t": 48, "b": 48},
        legend={"orientation": "h", "x": 1, "xanchor": "right", "y": 1.02, "yanchor": "bottom"},
    )
    fig.update_annotations(x=0, xanchor="left", font={"color": PENCIL, "size": 13})
    fig.update_xaxes(showgrid=False, dtick=2, tick0=1)
    fig.update_xaxes(title_text="Año desde el primer gasto", row=3, col=1)
    fig.update_yaxes(automargin=True, nticks=5)
    return fig


MONEY: Final = {
    "sales_usd": "Ventas netas",
    "costs_usd": "Operación y cierre",
    "capex_usd": "Inversión inicial",
    "private_royalty_usd": "Regalía privada",
    "mining_royalty_usd": "Royalty minero",
    "income_tax_usd": "Impuesto a la renta",
}


def money_figure(row: Mapping[Any, Any], height: int = 340) -> go.Figure:
    """De las ventas a lo que queda, en toda la vida de la mina y sin descontar.

    Args:
        row: fila de `plan_summary`.
        height: alto (px).

    Returns:
        Cascada horizontal (MUSD).
    """
    parts = [float(row[column]) / 1e6 for column in MONEY]
    sales, *spent = parts
    left = sales - sum(spent)
    labels = [*MONEY.values(), "Queda"]
    ends = sales - np.concatenate([[0.0], np.cumsum(spent)])
    # Cada descuento va desde donde terminó el anterior hacia la izquierda.
    bases = [0.0, *ends[1:], 0.0]
    widths = [sales, *spent, left]
    colors = [
        ORE_COLOR,
        *[WASTE_COLOR] * len(spent),
        LOSS_COLOR if left < 0 else GAIN_COLOR,
    ]
    texts = [_money(sales), *(f"−{_money(v)}" for v in spent), _money(left)]
    fig = go.Figure(
        go.Bar(
            x=widths,
            base=bases,
            y=labels,
            orientation="h",
            marker={"color": colors, "line": {"width": 0}},
            text=texts,
            textposition="outside",
            textfont={"color": LOGSHEET},
            cliponaxis=False,
            hovertemplate="%{y}: %{text} MUSD<extra></extra>",
        )
    )
    low = min(0.0, left, float(ends.min()))
    fig.update_layout(
        template=plotly_template(),
        height=height,
        separators=". ",
        bargap=0.3,
        margin={"l": 8, "r": 24, "t": 8, "b": 48},
        showlegend=False,
    )
    fig.update_xaxes(
        title_text="MUSD, sin descontar",
        range=[low * 1.25, sales * 1.18],
        tickformat=",.0f",
        zeroline=True,
        zerolinewidth=2,
    )
    fig.update_yaxes(autorange="reversed", showgrid=False, automargin=True)
    return fig


def case_figure(case: pd.DataFrame, plan: pd.DataFrame, height: int = 360) -> go.Figure:
    """VAN acumulado de un caso con otros supuestos, contra el del plan vigente.

    Args:
        case: años del caso (`year`, `cumulative_npv_usd`).
        plan: ídem del plan vigente.
        height: alto (px).

    Returns:
        Dos líneas: el caso en azul y el plan vigente en gris punteado.
    """
    fig = go.Figure()
    for years, name, color, dash in (
        (plan, "Plan vigente", PENCIL, "dash"),
        (case, "Con tus supuestos", GAIN_COLOR, "solid"),
    ):
        fig.add_trace(
            go.Scatter(
                x=years["year"],
                y=years["cumulative_npv_usd"] / 1e6,
                name=name,
                mode="lines",
                line={"color": color, "width": 2, "dash": dash},
                hovertemplate="%{y:,.0f} MUSD",
            )
        )
    fig.add_hline(y=0, line={"color": PENCIL, "width": 1})
    fig.update_layout(
        template=plotly_template(),
        height=height,
        separators=". ",
        hovermode="x unified",
        margin={"l": 8, "r": 8, "t": 32, "b": 48},
        legend={"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom"},
    )
    fig.update_xaxes(showgrid=False, title_text="Año desde el primer gasto")
    fig.update_yaxes(automargin=True, nticks=6, title_text="VAN acumulado (MUSD)")
    return fig


def phase_colors(phases: int) -> list[str]:
    """Color de cada fase, de la primera a la última.

    Args:
        phases: número de fases (1 o más).

    Returns:
        Colores de `PHASE_RAMP`; si hay más fases que pasos, las últimas comparten el más oscuro.
    """
    at = np.linspace(0, len(PHASE_RAMP) - 1, phases) if phases > 1 else np.array([2.0])
    if phases > len(PHASE_RAMP):
        at = np.minimum(np.arange(phases), len(PHASE_RAMP) - 1)
    return [PHASE_RAMP[round(float(k))] for k in at]


def _phase_scale(phases: int) -> list[tuple[float, str]]:
    """Escala por tramos: un color por fase y al final el terreno intacto.

    El terreno va junto a la última fase, que es la que lo toca: así el 3D no inventa colores de
    otras fases en el borde.
    """
    colors = [*phase_colors(phases), TERRAIN_COLOR]
    n = len(colors)
    return [(at, c) for k, c in enumerate(colors) for at in (k / n, (k + 1) / n)]


def phase_scene_figure(surface: pd.DataFrame, scenario: str, height: int = 620) -> go.Figure:
    """Rajo final en 3D, coloreado por la fase que empieza a cavar en cada lugar.

    Args:
        surface: tabla `plan_surface`.
        scenario: escenario (columnas `<scenario>_m` y `<scenario>_phase`).
        height: alto (px).

    Returns:
        Superficie 3D a escala real.
    """
    shown = framed(surface, scenario)
    phases = max(int(surface[f"{scenario}_phase"].max()), 1)
    phase = shown[f"{scenario}_phase"].replace(0, phases + 1).to_numpy(dtype=np.float64)
    return scene_figure(
        shown,
        f"{scenario}_m",
        phase,
        {"colorscale": _phase_scale(phases), "cmin": 0.5, "cmax": phases + 1.5},
        {
            "tickvals": list(range(1, phases + 2)),
            "ticktext": [*(f"Fase {k + 1}" for k in range(phases)), "Intacto"],
        },
        f"Fase %{{customdata:.0f}} ({phases + 1} = intacto)",
        height,
    )


def pit_layer(surface: pd.DataFrame, scenario: str) -> go.Surface:
    """Fondo del rajo por fases para sumarlo a la escena de sondajes.

    Args:
        surface: tabla `plan_surface`.
        scenario: escenario.

    Returns:
        Superficie semitransparente, solo donde hay excavación.
    """
    grid = surface.assign(z=surface[f"{scenario}_m"].where(surface[f"{scenario}_phase"] > 0)).pivot(
        index="iy", columns="ix", values="z"
    )
    phase = surface.pivot(index="iy", columns="ix", values=f"{scenario}_phase").to_numpy()
    phases = max(int(phase.max()), 1)
    return go.Surface(
        x=surface.groupby("ix")["x"].first(),
        y=surface.groupby("iy")["y"].first(),
        z=grid.to_numpy(),
        surfacecolor=phase,
        colorscale=_phase_scale(phases),
        cmin=0.5,
        cmax=phases + 1.5,
        showscale=False,
        opacity=0.55,
        name="Rajo por fases (claro = primera)",
        showlegend=True,
        customdata=phase,
        lighting={"ambient": 0.6, "diffuse": 0.6, "specular": 0.05, "roughness": 0.9},
        hovertemplate="Rajo, fase %{customdata}<br>Cota %{z:.0f} msnm<extra></extra>",
    )


def near_ties(nested: pd.DataFrame, scenario: str, tolerance: float) -> pd.DataFrame:
    """Rajos finales vecinos del mejor que valen casi lo mismo.

    Args:
        nested: tabla `nested_pits`.
        scenario: escenario.
        tolerance: diferencia máxima con el mejor VAN (fracción).

    Returns:
        Filas seguidas alrededor del mejor, incluido; vacío si ningún rajo tiene VAN positivo.
    """
    data = nested[nested["scenario"] == scenario].sort_values("revenue_factor")
    npv = data["npv_plan_usd"].to_numpy()
    if not len(npv) or npv.max() <= 0:
        return data.iloc[:0]
    close = npv >= (1 - tolerance) * npv.max()
    best = int(npv.argmax())
    first = best - int(np.argmin(np.append(close[: best + 1][::-1], False))) + 1
    last = best + int(np.argmin(np.append(close[best:], False)))
    return data.iloc[first:last]


def nested_figure(nested: pd.DataFrame, scenario: str, height: int = 400) -> go.Figure:
    """VAN de cada rajo anidado según cómo se explote.

    Args:
        nested: tabla `nested_pits`.
        scenario: escenario.
        height: alto (px).

    Returns:
        Una línea por secuencia y un punto por fase del plan elegido.
    """
    data = nested[nested["scenario"] == scenario]
    fig = go.Figure()
    for column, (name, color, dash) in SEQUENCES.items():
        fig.add_trace(
            go.Scatter(
                x=data["revenue_factor"],
                y=data[column] / 1e6,
                mode="lines",
                line={"color": color, "width": 2, "dash": dash},
                name=name,
                hovertemplate=f"{name}: %{{y:,.0f}} MUSD<extra></extra>",
            )
        )
    chosen = data[data["phase"] > 0]
    fig.add_trace(
        go.Scatter(
            x=chosen["revenue_factor"],
            y=chosen["npv_plan_usd"] / 1e6,
            mode="markers+text",
            marker={"color": GAIN_COLOR, "size": 10, "line": {"color": BASALT, "width": 2}},
            text=[f"Fase {p}" for p in chosen["phase"]],
            textposition="top left",
            textfont={"color": LOGSHEET, "size": 12},
            cliponaxis=False,
            hoverinfo="skip",
            showlegend=False,
        )
    )
    fig.update_layout(
        template=plotly_template(),
        height=height,
        separators=". ",
        hovermode="x unified",
        margin={"l": 8, "r": 16, "t": 40, "b": 48},
        legend={"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom"},
    )
    fig.update_xaxes(title_text="Factor sobre el precio del oro")
    fig.update_yaxes(title_text="VAN (MUSD)", zeroline=True, zerolinewidth=2, automargin=True)
    return fig


def plan_sensitivity_figure(sensitivity: pd.DataFrame, height: int = 440) -> go.Figure:
    """Cambio del VAN con cada supuesto.

    Args:
        sensitivity: tabla `plan_sensitivity`.
        height: alto (px).

    Returns:
        Barras horizontales desde el valor vigente (MUSD).
    """
    data = sensitivity.assign(
        label=[
            plan_label(p, v)
            for p, v in zip(sensitivity["parameter"], sensitivity["value"], strict=True)
        ],
        detail=[
            f"TIR {100 * r:.1f} %" if np.isfinite(r) else "sin TIR" for r in sensitivity["irr"]
        ],
    )
    return tornado_figure(data, "npv_usd", PARAMETERS, GAIN_COLOR, "Cambio del VAN (MUSD)", height)
