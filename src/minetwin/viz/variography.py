"""Figuras de la variografía (tarea 4.1): direccionales con modelo, sondaje y mapa horizontal.

Usan las tablas gold de `minetwin.geostats.variography_io` y el sistema visual de
`minetwin.viz.theme`. Las tres direcciones toman los tres primeros tonos de la paleta categórica
de referencia, en orden fijo (mayor, menor, vertical).
"""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from minetwin.geostats.variography import VariogramModel, unit_vector, variogram_value
from minetwin.geostats.variography_io import (
    AZIMUTHS_TABLE,
    EXPERIMENTAL_TABLE,
    MAPS_TABLE,
    MODELS_TABLE,
)
from minetwin.geostats.variography_views import FAN_TABLE, SECTIONS_TABLE
from minetwin.viz.theme import (
    BENCH,
    DOMAIN_PALETTE,
    LIMONITE,
    LOGSHEET,
    PENCIL,
    grade_colorscale,
    plotly_template,
)

DIRECTION_STYLE: Final = {
    "mayor": ("Mayor", DOMAIN_PALETTE[0]),
    "menor": ("Menor", DOMAIN_PALETTE[1]),
    "vertical": ("Vertical", DOMAIN_PALETTE[2]),
}
"""Dirección → (rótulo, color)."""
Y_CEILING_FACTOR: Final = 1.6
"""Tope del eje γ del variograma direccional, como múltiplo de la varianza."""
MAP_COLOR_QUANTILE: Final = 0.95
"""La escala de color del mapa va del cuantil 5 % al 95 % de γ: las celdas extremas no lavan el
resto y el contraste muestra la anisotropía."""


def load_variography(gold_dir: Path) -> dict[str, pd.DataFrame]:
    """Lee las tablas gold de la variografía.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        `experimental`, `maps` y `models`.

    Raises:
        FileNotFoundError: si falta alguna tabla.
    """
    names = {"experimental": EXPERIMENTAL_TABLE, "maps": MAPS_TABLE, "models": MODELS_TABLE}
    return _read(gold_dir, names, "make variography")


def load_variography_views(gold_dir: Path) -> dict[str, pd.DataFrame]:
    """Lee las tablas con que la web explora la variografía.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        `fan` (variograma por azimut), `sections` (mapas verticales) y `azimuths` (γ medio con que
        se eligió la dirección mayor).

    Raises:
        FileNotFoundError: si falta alguna tabla.
    """
    names = {"fan": FAN_TABLE, "sections": SECTIONS_TABLE, "azimuths": AZIMUTHS_TABLE}
    return _read(gold_dir, names, "make variography-views")


def _read(gold_dir: Path, names: Mapping[str, str], command: str) -> dict[str, pd.DataFrame]:
    paths = {key: gold_dir / f"{name}.parquet" for key, name in names.items()}
    missing = [p.name for p in paths.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing} en {gold_dir}: corre `{command}`")
    return {key: pd.read_parquet(path) for key, path in paths.items()}


def model_of(models: pd.DataFrame, domain: str, variable: str) -> VariogramModel:
    """Modelo ajustado de un dominio y una variable.

    Args:
        models: tabla `variogram_models`.
        domain: código del dominio.
        variable: variable.

    Returns:
        El modelo.

    Raises:
        KeyError: si no hay modelo.
    """
    row = models[(models["domain"] == domain) & (models["variable"] == variable)]
    if row.empty:
        raise KeyError(f"sin modelo para {domain} / {variable}")
    return VariogramModel.from_dict(json.loads(str(row["model_json"].iloc[0])))


def _gamma_title(variable: str) -> str:
    return "γ (normal scores)" if variable.endswith("_ns") else "γ (ppb²)"


def _layout(fig: go.Figure, x_title: str, y_title: str, height: int) -> None:
    fig.update_layout(
        template=plotly_template(),
        height=height,
        margin={"l": 10, "r": 10, "t": 40, "b": 10},
        legend={"orientation": "h", "x": 0, "y": 1.08, "xanchor": "left"},
        xaxis={"title": {"text": x_title}, "rangemode": "tozero"},
        yaxis={"title": {"text": y_title}, "rangemode": "tozero"},
        hovermode="closest",
    )


def variogram_figure(
    experimental: pd.DataFrame,
    model: VariogramModel,
    variance: float,
    domain: str,
    variable: str,
    min_pairs: int,
) -> go.Figure:
    """Variogramas experimentales en las tres direcciones principales con el modelo encima.

    Args:
        experimental: tabla `variogram_experimental`.
        model: modelo ajustado (`model_of`).
        variance: varianza de los datos (línea de referencia).
        domain: código del dominio.
        variable: variable.
        min_pairs: clases con menos pares se dibujan huecas (no entraron al ajuste).

    Returns:
        Figura Plotly: puntos = experimental (tamaño fijo), líneas = modelo.
    """
    exp = experimental[(experimental["domain"] == domain) & (experimental["variable"] == variable)]
    fig = go.Figure()
    top = float(exp["lag_center_m"].max() + exp["lag_center_m"].min()) if len(exp) else 1.0
    h = np.linspace(0.0, top, 120)
    vectors = {
        "mayor": unit_vector(model.azimuth_deg, 0.0),
        "menor": unit_vector(model.azimuth_deg + 90.0, 0.0),
        "vertical": unit_vector(0.0, -90.0),
    }
    for name, (label, color) in DIRECTION_STYLE.items():
        frame = exp[(exp["direction"] == name) & exp["gamma"].notna()]
        enough = frame["n_pairs"] >= min_pairs
        fig.add_trace(
            go.Scatter(
                x=frame["mean_distance_m"],
                y=frame["gamma"],
                mode="markers",
                name=label,
                legendgroup=name,
                marker={
                    "size": 8,
                    "color": np.where(enough, color, "rgba(0,0,0,0)").tolist(),
                    "line": {"color": color, "width": 2},
                },
                customdata=np.column_stack([frame["n_pairs"]]),
                hovertemplate=(
                    f"<b>{label}</b><br>%{{x:.0f}} m<br>γ = %{{y:.3~g}}<br>"
                    "%{customdata[0]:,} pares<extra></extra>"
                ),
            )
        )
        fig.add_trace(
            go.Scatter(
                x=h,
                y=variogram_value(model, h[:, None] * vectors[name][None, :]),
                mode="lines",
                name=f"Modelo {label.lower()}",
                legendgroup=name,
                showlegend=False,
                line={"color": color, "width": 2},
                hoverinfo="skip",
            )
        )
    fig.add_hline(
        y=variance,
        line={"color": PENCIL, "width": 1, "dash": "dot"},
        annotation={"text": "varianza", "font": {"color": PENCIL, "size": 12}},
        annotation_position="top left",
    )
    _layout(fig, "Distancia (m)", _gamma_title(variable), 420)
    # Unas pocas clases con γ extremo (leyes altas, pocos pares) aplastarían el resto: el eje
    # llega a 1.6 veces la varianza y se avisa cuántos puntos quedan arriba.
    principal = exp[exp["direction"].isin(list(DIRECTION_STYLE)) & exp["gamma"].notna()]
    ceiling = Y_CEILING_FACTOR * variance
    above = int((principal["gamma"] > ceiling).sum())
    if above and variance > 0:
        fig.update_yaxes(range=[0, ceiling])
        fig.add_annotation(
            text=f"{above} {'punto' if above == 1 else 'puntos'} sobre "
            f"{Y_CEILING_FACTOR:g}× la varianza",
            xref="paper",
            yref="paper",
            x=1,
            y=1.06,
            xanchor="right",
            showarrow=False,
            font={"color": PENCIL, "size": 12},
        )
    return fig


def downhole_figure(
    experimental: pd.DataFrame, model: VariogramModel, domain: str, variable: str
) -> go.Figure:
    """Variograma a lo largo del sondaje con la pepita del modelo.

    Args:
        experimental: tabla `variogram_experimental`.
        model: modelo ajustado.
        domain: código del dominio.
        variable: variable.

    Returns:
        Figura Plotly.
    """
    frame = experimental[
        (experimental["domain"] == domain)
        & (experimental["variable"] == variable)
        & (experimental["direction"] == "sondaje")
        & experimental["gamma"].notna()
    ]
    fig = go.Figure(
        go.Scatter(
            x=frame["mean_distance_m"],
            y=frame["gamma"],
            mode="markers+lines",
            name="A lo largo del sondaje",
            line={"color": LOGSHEET, "width": 2},
            marker={"size": 8, "color": LOGSHEET},
            customdata=np.column_stack([frame["n_pairs"]]),
            hovertemplate=(
                "%{x:.1f} m<br>γ = %{y:.3~g}<br>%{customdata[0]:,} pares<extra></extra>"
            ),
        )
    )
    fig.add_hline(
        y=model.nugget,
        line={"color": LIMONITE, "width": 2, "dash": "dash"},
        annotation={"text": "pepita", "font": {"color": LIMONITE, "size": 12}},
        annotation_position="bottom right",
    )
    _layout(fig, "Distancia a lo largo del sondaje (m)", _gamma_title(variable), 300)
    fig.update_layout(showlegend=False)
    return fig


def variogram_map_figure(
    maps: pd.DataFrame, model: VariogramModel, domain: str, variable: str, min_pairs: int = 1
) -> go.Figure:
    """Mapa de variograma horizontal con la dirección mayor del modelo.

    Args:
        maps: tabla `variogram_maps`.
        model: modelo ajustado (azimut mayor).
        domain: código del dominio.
        variable: variable.
        min_pairs: celdas con menos pares quedan en blanco (γ poco confiable).

    Returns:
        Figura Plotly: celdas coloreadas por γ (escala secuencial de gris roca a oro, la de la
        ley) y la recta de la dirección mayor.
    """
    frame = maps[
        (maps["domain"] == domain) & (maps["variable"] == variable) & (maps["n_pairs"] >= min_pairs)
    ]
    xs = np.sort(frame["hx_m"].unique())
    ys = np.sort(frame["hy_m"].unique())
    grid = (
        frame.pivot_table(index="hy_m", columns="hx_m", values="gamma")
        .reindex(index=ys, columns=xs)
        .to_numpy()
    )
    counts = (
        frame.pivot_table(index="hy_m", columns="hx_m", values="n_pairs")
        .reindex(index=ys, columns=xs)
        .fillna(0)
        .to_numpy()
    )
    reach = float(max(np.abs(xs).max(initial=1.0), np.abs(ys).max(initial=1.0)))
    finite = grid[np.isfinite(grid)] if grid.size else np.empty(0)
    low, high = (0.0, 1.0)
    if finite.size:
        low = float(np.quantile(finite, 1 - MAP_COLOR_QUANTILE))
        high = float(np.quantile(finite, MAP_COLOR_QUANTILE))
    u = unit_vector(model.azimuth_deg, 0.0)
    fig = go.Figure(
        go.Heatmap(
            x=xs,
            y=ys,
            z=grid,
            customdata=counts,
            colorscale=grade_colorscale(),
            zmin=low,
            zmax=high,
            colorbar={"title": {"text": "γ", "font": {"color": PENCIL}}, "thickness": 12},
            hovertemplate=(
                "Este %{x:.0f} m · Norte %{y:.0f} m<br>γ = %{z:.3~g}<br>"
                "%{customdata:,} pares<extra></extra>"
            ),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[-reach * u[0], reach * u[0]],
            y=[-reach * u[1], reach * u[1]],
            mode="lines",
            name=f"Dirección mayor ({model.azimuth_deg:g}°)",
            line={"color": LOGSHEET, "width": 2, "dash": "dash"},
            hoverinfo="skip",
        )
    )
    _layout(fig, "Separación este (m)", "Separación norte (m)", 420)
    fig.update_layout(
        xaxis={"rangemode": "normal", "range": [-reach, reach], "gridcolor": BENCH},
        yaxis={
            "rangemode": "normal",
            "range": [-reach, reach],
            "scaleanchor": "x",
            "scaleratio": 1,
        },
    )
    return fig
