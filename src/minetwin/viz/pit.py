"""Figuras del rajo (tarea 6.2): rajo en 3D, sus líneas sobre una sección y sensibilidad.

La profundidad usa la rampa azul secuencial y el terreno intacto, el gris de la roca. Sobre las
secciones, el rajo del OK y el de la SGS llevan los mismos colores que en Recursos.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from minetwin.config import EconomicsConfig
from minetwin.economics.pit_io import (
    PARAMETERS,
    SCENARIO_TABLE,
    SENSITIVITY_TABLE,
    SURFACE_TABLE,
    parameter_label,
)
from minetwin.viz.estimation import VIEWS, View
from minetwin.viz.resources import OK_COLOR, SGS_COLOR
from minetwin.viz.theme import (
    BASALT,
    BENCH,
    LOGSHEET,
    PENCIL,
    RECOVERY_COLORSCALE,
    plotly_template,
)

TERRAIN_COLOR: Final = "#55625F"
"""Terreno intacto en la escena 3D: gris de roca, un paso más claro que la grilla."""
PIT_LINES: Final = {"ok": ("Rajo con kriging", OK_COLOR), "sgs": ("Rajo con simulación", SGS_COLOR)}
_FLAT: Final = 0.012
"""Fracción de la escala reservada al terreno intacto (más de un paso de los 256 de Plotly)."""
FRAMED_SHARE: Final = 0.99
"""Parte de lo excavado que encuadra la escena 3D: los rajos aislados a kilómetros la achicarían."""


def pit_stamp(gold_dir: Path) -> float:
    """Marca de versión del rajo (fecha de `pit_scenarios`; 0 si no existe)."""
    path = gold_dir / f"{SCENARIO_TABLE}.parquet"
    return path.stat().st_mtime if path.is_file() else 0.0


def load_pit(gold_dir: Path) -> dict[str, pd.DataFrame]:
    """Lee las tablas gold del rajo que usa la web.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        `scenarios`, `sensitivity` y `surface`.

    Raises:
        FileNotFoundError: si falta alguna tabla.
    """
    names = {
        "scenarios": SCENARIO_TABLE,
        "sensitivity": SENSITIVITY_TABLE,
        "surface": SURFACE_TABLE,
    }
    paths = {key: gold_dir / f"{name}.parquet" for key, name in names.items()}
    missing = [p.name for p in paths.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing} en {gold_dir}: corre `make pit`")
    return {key: pd.read_parquet(path) for key, path in paths.items()}


def framed(surface: pd.DataFrame, scenario: str, margin: int = 8) -> pd.DataFrame:
    """Columnas alrededor de `FRAMED_SHARE` de lo excavado, con `margin` columnas de borde."""
    depth = surface["terrain_m"] - surface[f"{scenario}_m"]
    if depth.sum() <= 0:
        return surface
    keep = np.ones(len(surface), dtype=np.bool_)
    tail = (1 - FRAMED_SHARE) / 2
    for axis in ("ix", "iy"):
        share = depth.groupby(surface[axis]).sum().cumsum() / depth.sum()
        columns, dug = share.index.to_numpy(dtype=np.int64), share.to_numpy(dtype=np.float64)
        low = int(columns[np.argmax(dug > tail)]) - margin
        high = int(columns[np.argmax(dug >= 1 - tail)]) + margin
        keep &= surface[axis].between(low, high).to_numpy()
    return surface[keep]


def pit_scene_figure(surface: pd.DataFrame, scenario: str, height: int = 620) -> go.Figure:
    """Terreno con el rajo excavado, coloreado por profundidad.

    Args:
        surface: tabla `pit_surface`.
        scenario: rajo a mostrar (columna `<scenario>_m`).
        height: alto (px).

    Returns:
        Superficie 3D a escala real, encuadrada en `FRAMED_SHARE` de lo excavado.
    """
    surface = framed(surface, scenario)
    depth = (surface["terrain_m"] - surface[f"{scenario}_m"]).to_numpy()
    deepest = max(float(depth.max()), 1.0)
    # El terreno intacto (profundidad 0) lleva su propio color; más claro = más profundo.
    ramp = [(_FLAT + (1 - _FLAT) * at, color) for at, color in RECOVERY_COLORSCALE]
    return scene_figure(
        surface,
        f"{scenario}_m",
        depth,
        {
            "colorscale": [(0.0, TERRAIN_COLOR), (_FLAT, TERRAIN_COLOR), *ramp],
            "cmin": 0.0,
            "cmax": deepest,
        },
        {"title": {"text": "Profundidad (m)", "font": {"color": PENCIL, "size": 12}}},
        "Profundidad %{customdata:.0f} m",
        height,
    )


def _camera(surface: pd.DataFrame, floor_column: str) -> dict[str, dict[str, float]]:
    """Cámara que mira al centro de lo excavado, para que no quede cortado en pantallas angostas."""
    dug = (surface["terrain_m"] - surface[floor_column]).to_numpy()
    axes = [surface["x"], surface["y"], pd.concat([surface["terrain_m"], surface[floor_column]])]
    spans = [max(float(a.max() - a.min()), 1.0) for a in axes]
    # Con escala real, Plotly mide la cámara en unidades de la media geométrica de los tres lados.
    unit = float(np.prod(spans)) ** (1 / 3)
    shift = [
        float(np.average(a, weights=dug) - (a.max() + a.min()) / 2) / unit if dug.any() else 0.0
        for a in axes[:2]
    ]
    return {
        "center": {"x": shift[0], "y": shift[1], "z": 0.0},
        "eye": {"x": 1.35 + shift[0], "y": -1.25 + shift[1], "z": 1.25},
    }


def scene_figure(
    surface: pd.DataFrame,
    floor_column: str,
    color: np.ndarray,
    scale: dict[str, object],
    colorbar: dict[str, object],
    hover: str,
    height: int,
) -> go.Figure:
    """Terreno excavado en 3D, a escala real.

    Args:
        surface: columnas de `pit_surface` o `plan_surface` en una caja completa.
        floor_column: columna con la cota del fondo (msnm).
        color: valor de color por fila de `surface`.
        scale: `colorscale`, `cmin` y `cmax`.
        colorbar: título y marcas de la barra de color.
        hover: texto al pasar el mouse; `%{customdata}` es el valor de color.
        height: alto (px).

    Returns:
        Superficie 3D con curvas de nivel cada 50 m.
    """
    floor = surface.pivot(index="iy", columns="ix", values=floor_column)
    colored = surface.assign(_c=color).pivot(index="iy", columns="ix", values="_c").to_numpy()
    fig = go.Figure(
        go.Surface(
            x=surface.groupby("ix")["x"].first(),
            y=surface.groupby("iy")["y"].first(),
            z=floor.to_numpy(),
            surfacecolor=colored,
            **scale,
            customdata=colored,
            colorbar={
                "tickfont": {"color": PENCIL, "size": 11},
                "orientation": "h",
                "thickness": 10,
                "len": 0.7,
                "x": 0.5,
                "y": 1.0,
                "yanchor": "top",
                "outlinewidth": 0,
                **colorbar,
            },
            contours={
                "z": {
                    "show": True,
                    "start": float(np.floor(floor.min().min() / 50) * 50),
                    "end": float(surface["terrain_m"].max()),
                    "size": 50,
                    "color": BASALT,
                    "width": 1,
                }
            },
            lighting={"ambient": 0.55, "diffuse": 0.7, "specular": 0.05, "roughness": 0.9},
            hovertemplate=f"Cota %{{z:.0f}} msnm<br>{hover}<extra></extra>",
        )
    )
    axis = {
        "backgroundcolor": BASALT,
        "gridcolor": BENCH,
        "showbackground": True,
        "tickfont": {"color": PENCIL, "size": 11},
        "tickformat": "d",
        "nticks": 6,
    }
    titles = {"xaxis": "Este (m)", "yaxis": "Norte (m)", "zaxis": "Cota (msnm)"}
    fig.update_layout(
        template=plotly_template(),
        height=height,
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        uirevision="pit",
        scene={
            "aspectmode": "data",
            "bgcolor": BASALT,
            "camera": _camera(surface, floor_column),
            **{
                name: {**axis, "title": {"text": text, "font": {"color": PENCIL, "size": 12}}}
                for name, text in titles.items()
            },
        },
    )
    return fig


def add_pit_lines(fig: go.Figure, surface: pd.DataFrame, view: View, coord: float) -> go.Figure:
    """Dibuja el terreno y los rajos sobre una sección del modelo de bloques.

    Args:
        fig: figura de `minetwin.viz.estimation.slice_figure`; se modifica.
        surface: tabla `pit_surface`.
        view: `ns` o `ew`.
        coord: coordenada del corte (m).

    Returns:
        La misma figura, con el encuadre ampliado al rajo. Sin cambios si el corte no lo toca.
    """
    spec = VIEWS[view]
    across, along = spec.fixed_coord, spec.horizontal
    values = np.sort(surface[across].unique())
    if not len(values):
        return fig
    nearest = values[np.abs(values - coord).argmin()]
    step = float(np.diff(values).min()) if len(values) > 1 else 0.0
    if abs(nearest - coord) > step:
        return fig
    blocks = fig.data[0]  # el mapa de calor: su extensión es el encuadre de partida
    line = surface[surface[across] == nearest].sort_values(along)
    x = line[along].to_numpy()
    fig.add_trace(
        go.Scatter(
            x=x,
            y=line["terrain_m"],
            mode="lines",
            line={"color": LOGSHEET, "width": 1.5, "dash": "dot"},
            name="Terreno interpolado",
            hovertemplate="Terreno %{y:.0f} msnm<extra></extra>",
        )
    )
    mined = np.zeros(len(line), dtype=np.bool_)
    shown_x, shown_y = (np.asarray(v, dtype=np.float64) for v in (blocks.x, blocks.y))
    lows = [float(shown_y.min()) - 10]
    for name, (label, color) in PIT_LINES.items():
        floor = line[f"{name}_m"].to_numpy()
        inside = floor < line["terrain_m"].to_numpy()
        if not inside.any():
            continue
        mined |= inside
        lows.append(float(floor[inside].min()) - 20)
        # Con una columna intacta a cada lado, la línea llega hasta el terreno.
        near = inside | np.roll(inside, 1) | np.roll(inside, -1)
        fig.add_trace(
            go.Scatter(
                x=x,
                y=np.where(near, floor, np.nan),
                mode="lines",
                line={"color": color, "width": 2.5, "shape": "hvh"},
                name=label,
                hovertemplate=f"{label}: %{{y:.0f}} msnm<extra></extra>",
            )
        )
    left, right = float(shown_x.min()) - 10, float(shown_x.max()) + 10
    if mined.any():
        left, right = min(left, x[mined].min() - 40), max(right, x[mined].max() + 40)
    shown = (x >= left) & (x <= right)
    top = max(float(shown_y.max()) + 10, float(line["terrain_m"][shown].max()) + 20)
    fig.update_xaxes(range=[left, right])
    # `domain`: en pantallas angostas se achica el panel en vez de estirar el rango de cotas.
    fig.update_yaxes(range=[min(lows), top], constrain="domain", constraintoward="top")
    fig.update_layout(
        showlegend=True,
        legend={"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom"},
        margin={"t": 40},
    )
    return fig


def sensitivity_figure(
    sensitivity: pd.DataFrame, source: str, economics: EconomicsConfig, height: int = 380
) -> go.Figure:
    """Cambio del valor del rajo con cada supuesto, ordenado por su efecto.

    Args:
        sensitivity: tabla `pit_sensitivity`.
        source: leyes (`ok` o `sgs`).
        economics: `configs/economics.yaml`, para los rótulos.
        height: alto (px).

    Returns:
        Barras horizontales desde el valor vigente (MUSD).
    """
    data = sensitivity[sensitivity["grade"] == source]
    return tornado_figure(
        data.assign(
            label=[
                parameter_label(p, v, economics)
                for p, v in zip(data["parameter"], data["value"], strict=True)
            ],
            detail=[f"{t / 1e6:.0f} Mt de mineral" for t in data["ore_t"]],
        ),
        "value_usd",
        PARAMETERS,
        PIT_LINES[source][1],
        "Cambio del valor (MUSD)",
        height,
    )


def tornado_figure(
    data: pd.DataFrame,
    column: str,
    parameters: Sequence[str],
    color: str,
    title: str,
    height: int,
) -> go.Figure:
    """Cambio de un resultado con cada supuesto, ordenado por su efecto.

    Args:
        data: `parameter`, `current`, `label`, `detail` (texto del cursor) y `column`.
        column: resultado (USD).
        parameters: parámetros a mostrar.
        color: color de las barras.
        title: título del eje.
        height: alto (px).

    Returns:
        Barras horizontales desde el valor vigente (MUSD).
    """
    base = float(data.loc[data["current"], column].iloc[0]) / 1e6
    changed = data[~data["current"]].assign(delta=lambda d: d[column] / 1e6 - base)
    spans = {p: changed.loc[changed["parameter"] == p, "delta"].abs().max() for p in parameters}
    order = sorted((p for p in parameters if np.isfinite(spans[p])), key=lambda p: spans[p])
    rows = pd.concat([changed[changed["parameter"] == p] for p in order])
    fig = go.Figure(
        go.Bar(
            x=rows["delta"],
            y=rows["label"],
            orientation="h",
            marker={"color": color, "line": {"width": 0}},
            text=[f"{d:+,.0f}".replace(",", " ") for d in rows["delta"]],
            textposition="outside",
            textfont={"color": LOGSHEET},
            cliponaxis=False,
            customdata=np.column_stack([rows[column] / 1e6, rows["detail"]]),
            hovertemplate="%{y}: %{customdata[0]:,.0f} MUSD, %{customdata[1]}<extra></extra>",
        )
    )
    reach = max(float(rows["delta"].abs().max()) * 1.4, 1.0)
    fig.update_layout(
        template=plotly_template(),
        height=height,
        separators=". ",
        bargap=0.3,
        margin={"l": 8, "r": 24, "t": 8, "b": 48},
        showlegend=False,
    )
    fig.update_xaxes(title_text=title, range=[-reach, reach], zeroline=True, zerolinewidth=2)
    fig.update_yaxes(automargin=True, showgrid=False)
    return fig
