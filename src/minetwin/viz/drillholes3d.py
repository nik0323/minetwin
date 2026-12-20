"""Visor 3D de sondajes y registro gráfico por sondaje (tarea 2.6).

Funciones puras sobre tablas gold: `build_segments` arma un tramo por fila con sus dos extremos en
3D (curvatura mínima, `minetwin.drillholes.desurvey.locate`); `filter_segments` y
`selection_summary` aplican los filtros del visor; `drillhole_figure` y `core_log_figure` arman
las figuras Plotly con el sistema visual de `minetwin.viz.theme`.

Unidades: profundidades y coordenadas X/Y en m; Z en msnm; Au en g/t (`au_gpt = au_ppb / 1000`).
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from numpy.typing import NDArray
from plotly.subplots import make_subplots

from minetwin.drillholes.desurvey import locate
from minetwin.viz.theme import (
    AU_RANGE_GPT,
    BASALT,
    BELOW_DL_COLOR,
    BENCH,
    LOGSHEET,
    PENCIL,
    grade_colorscale,
    grade_to_color_value,
    plotly_template,
)

SEGMENT_COLUMNS: Final = (
    "hole_id",
    "campaign",
    "depth_from",
    "depth_to",
    "x0",
    "y0",
    "z0",
    "x1",
    "y1",
    "z1",
    "au_gpt",
    "au_below_dl",
    "domain",
)
ColorBy = Literal["au", "domain"]
_GRADE_WIDTH: Final = 8
_CONTEXT_WIDTH: Final = 2
_TICKS_GPT: Final = (0.01, 0.1, 1.0, 10.0)
_MIN_PAD_M: Final = 1.0
"""Margen mínimo del encuadre (m): evita ejes de rango cero (p. ej. collares en una línea)."""


def build_segments(
    merged: pd.DataFrame, traces: pd.DataFrame, summary: pd.DataFrame
) -> pd.DataFrame:
    """Tramos de `intervals_merged` con sus extremos en 3D y la campaña del sondaje.

    Args:
        merged: gold `intervals_merged` (profundidades en m, Au en ppb).
        traces: gold `drillhole_traces` (estaciones desurveyadas).
        summary: `drillhole_summary` (dbt) con `hole_id` y `campaign` (año).

    Returns:
        `SEGMENT_COLUMNS`, ordenado por sondaje y profundidad; `au_gpt` NaN = tramo sin ensayo.
    """
    stations = {str(h): g.sort_values("depth") for h, g in traces.groupby("hole_id", sort=False)}
    frame = merged.sort_values(["hole_id", "depth_from"]).reset_index(drop=True)
    ends = np.full((len(frame), 6), np.nan)
    for hole, rows in frame.groupby("hole_id", sort=False).indices.items():
        hole_stations = stations[str(hole)]
        top = locate(hole_stations, frame["depth_from"].to_numpy(dtype=float)[rows])
        bottom = locate(hole_stations, frame["depth_to"].to_numpy(dtype=float)[rows])
        ends[rows, :3] = top[["x", "y", "z"]].to_numpy(dtype=float)
        ends[rows, 3:] = bottom[["x", "y", "z"]].to_numpy(dtype=float)
    campaign = frame["hole_id"].map(dict(zip(summary["hole_id"], summary["campaign"], strict=True)))
    out = pd.DataFrame(
        {
            "hole_id": frame["hole_id"].astype(str),
            "campaign": campaign.astype("Int64"),
            "depth_from": frame["depth_from"].astype(float),
            "depth_to": frame["depth_to"].astype(float),
            **{name: ends[:, i] for i, name in enumerate(("x0", "y0", "z0", "x1", "y1", "z1"))},
            "au_gpt": frame["au_ppb"].astype(float) / 1000.0,
            "au_below_dl": frame["au_below_dl"].astype("boolean"),
            "domain": frame["domain"],
        }
    )
    return out.loc[:, list(SEGMENT_COLUMNS)]


@dataclass(frozen=True)
class ViewerFilter:
    """Filtros del visor.

    Attributes:
        campaigns: campañas (años) a mostrar; `None` = todas.
        domains: dominios a mostrar; `None` = todos.
        min_au_gpt: ley mínima de Au de los tramos coloreados (g/t); 0 = todos.
    """

    campaigns: frozenset[int] | None = None
    domains: frozenset[str] | None = None
    min_au_gpt: float = 0.0


def filter_segments(segments: pd.DataFrame, viewer_filter: ViewerFilter) -> pd.DataFrame:
    """Tramos que cumplen los filtros.

    Args:
        segments: salida de `build_segments`.
        viewer_filter: filtros del visor.

    Returns:
        Subconjunto de `segments` (con ley mínima > 0 quedan solo tramos ensayados sobre ella).
    """
    keep = pd.Series(True, index=segments.index)
    if viewer_filter.campaigns is not None:
        keep &= segments["campaign"].isin(viewer_filter.campaigns)
    if viewer_filter.domains is not None:
        keep &= segments["domain"].isin(viewer_filter.domains)
    if viewer_filter.min_au_gpt > 0:
        keep &= segments["au_gpt"].fillna(-1.0) >= viewer_filter.min_au_gpt
    return segments.loc[keep]


@dataclass(frozen=True)
class SelectionSummary:
    """Cifras de la selección del visor.

    Attributes:
        holes: sondajes con algún tramo en la selección.
        assayed_m: metros ensayados (m).
        metres_above_cutoff: metros ensayados con Au ≥ corte (m).
        au_wavg_gpt: ley media de Au ponderada por largo (g/t; NaN si no hay ensayos).
    """

    holes: int
    assayed_m: float
    metres_above_cutoff: float
    au_wavg_gpt: float


def selection_summary(segments: pd.DataFrame, cutoff_gpt: float) -> SelectionSummary:
    """Resume la selección del visor.

    Args:
        segments: tramos filtrados.
        cutoff_gpt: ley de corte para los metros sobre corte (g/t Au).

    Returns:
        Cifras de la selección.
    """
    assayed = segments[segments["au_gpt"].notna()]
    length = (assayed["depth_to"] - assayed["depth_from"]).to_numpy(dtype=float)
    au = assayed["au_gpt"].to_numpy(dtype=float)
    total = float(length.sum())
    return SelectionSummary(
        holes=int(segments["hole_id"].nunique()),
        assayed_m=total,
        metres_above_cutoff=float(length[au >= cutoff_gpt].sum()),
        au_wavg_gpt=float(np.sum(length * au) / total) if total > 0 else float("nan"),
    )


def richest_hole(segments: pd.DataFrame, cutoff_gpt: float) -> str | None:
    """Sondaje con más metros ensayados sobre la ley de corte.

    Args:
        segments: tramos (filtrados o no).
        cutoff_gpt: ley de corte (g/t Au).

    Returns:
        `hole_id`; en empate, el primero en orden alfabético; `None` si ningún tramo la supera.
    """
    above = segments[segments["au_gpt"].fillna(-1.0) >= cutoff_gpt]
    if above.empty:
        return None
    metres = (above["depth_to"] - above["depth_from"]).groupby(above["hole_id"]).sum()
    best = metres[metres == metres.max()].index
    return str(sorted(best)[0])


def _broken_lines(frame: pd.DataFrame) -> tuple[NDArray[np.float64], ...]:
    """Coordenadas de tramos sueltos: (inicio, fin, NaN) por tramo.

    Arreglos NumPy (no listas): Plotly los envía en binario y corta la línea en cada NaN.
    """
    out = []
    for axis in ("x", "y", "z"):
        block = np.full((len(frame), 3), np.nan)
        block[:, 0] = frame[f"{axis}0"].to_numpy(dtype=float)
        block[:, 1] = frame[f"{axis}1"].to_numpy(dtype=float)
        out.append(block.ravel())
    return tuple(out)


def _hover(frame: pd.DataFrame) -> NDArray[np.object_]:
    """Texto del tooltip de cada vértice (el mismo para inicio y fin; vacío en el corte)."""
    below = frame["au_below_dl"].fillna(False).astype(bool).to_numpy()
    au = frame["au_gpt"].to_numpy(dtype=float)
    grade = np.where(
        np.isnan(au),
        "sin ensayo",
        np.where(below, "Au bajo el límite de detección", [f"Au {v:.2f} g/t" for v in au]),
    )
    rock = frame["domain"].where(frame["domain"].notna(), "sin litología").astype(str).to_numpy()
    text = (
        "<b>"
        + frame["hole_id"].astype(str).to_numpy()
        + "</b><br>"
        + np.char.mod("%.1f", frame["depth_from"].to_numpy(dtype=float))
        + " a "
        + np.char.mod("%.1f", frame["depth_to"].to_numpy(dtype=float))
        + " m<br>"
        + grade
        + "<br>"
        + rock
    )
    out = np.empty((len(frame), 3), dtype=object)
    out[:, 0] = text
    out[:, 1] = text
    out[:, 2] = None
    return out.ravel()


def _context_trace(traces: pd.DataFrame) -> go.Scatter3d:
    ordered = traces.sort_values(["hole_id", "depth"])
    last = ordered["hole_id"].ne(ordered["hole_id"].shift(-1)).to_numpy()
    coords = []
    for axis in ("x", "y", "z"):
        values = ordered[axis].to_numpy(dtype=float)
        # Un NaN después de la última estación de cada sondaje separa las trazas.
        coords.append(np.insert(values, np.flatnonzero(last) + 1, np.nan))
    return go.Scatter3d(
        x=coords[0],
        y=coords[1],
        z=coords[2],
        mode="lines",
        name="Sin ensayo",
        line={"color": BENCH, "width": _CONTEXT_WIDTH},
        hoverinfo="skip",
        showlegend=True,
    )


def _grade_traces(segments: pd.DataFrame) -> list[go.Scatter3d]:
    below = segments["au_below_dl"].fillna(False).astype(bool)
    assayed = segments[segments["au_gpt"].notna() & ~below]
    censored = segments[segments["au_gpt"].notna() & below]
    out = []
    if len(assayed):
        xs, ys, zs = _broken_lines(assayed)
        values = np.array([grade_to_color_value(float(v)) for v in assayed["au_gpt"]])
        color = np.repeat(values, 3)
        out.append(
            go.Scatter3d(
                x=xs,
                y=ys,
                z=zs,
                mode="lines",
                name="Au (g/t)",
                line={
                    "color": color,
                    "colorscale": grade_colorscale(),
                    "cmin": math.log10(AU_RANGE_GPT[0]),
                    "cmax": math.log10(AU_RANGE_GPT[1]),
                    "width": _GRADE_WIDTH,
                    "colorbar": {
                        "title": {
                            "text": "Au (g/t)",
                            "side": "top",
                            "font": {"color": PENCIL, "size": 13},
                        },
                        "tickvals": [math.log10(t) for t in _TICKS_GPT],
                        "ticktext": [f"{t:g}" for t in _TICKS_GPT],
                        "tickfont": {"color": PENCIL, "size": 12},
                        "outlinewidth": 0,
                        "thickness": 12,
                        "len": 0.55,
                        "y": 0.5,
                        "ypad": 0,
                        "x": 0.97,
                    },
                },
                hovertext=_hover(assayed),
                hoverinfo="text",
                showlegend=False,
            )
        )
    if len(censored):
        xs, ys, zs = _broken_lines(censored)
        out.append(
            go.Scatter3d(
                x=xs,
                y=ys,
                z=zs,
                mode="lines",
                name="Bajo el límite de detección",
                line={"color": BELOW_DL_COLOR, "width": _GRADE_WIDTH - 3},
                hovertext=_hover(censored),
                hoverinfo="text",
                showlegend=True,
            )
        )
    return out


def _domain_traces(segments: pd.DataFrame, colors: Mapping[str, str]) -> list[go.Scatter3d]:
    out = []
    for domain, color in colors.items():
        part = segments[segments["domain"] == domain]
        if part.empty:
            continue
        xs, ys, zs = _broken_lines(part)
        out.append(
            go.Scatter3d(
                x=xs,
                y=ys,
                z=zs,
                mode="lines",
                name=domain,
                line={"color": color, "width": _GRADE_WIDTH},
                hovertext=_hover(part),
                hoverinfo="text",
            )
        )
    return out


def _collar_trace(summary: pd.DataFrame) -> go.Scatter3d:
    return go.Scatter3d(
        x=summary["x_m"].astype(float),
        y=summary["y_m"].astype(float),
        z=summary["z_msnm"].astype(float),
        mode="markers",
        name="Collares",
        marker={"size": 2, "color": PENCIL, "opacity": 0.7},
        hovertext=[f"<b>{h}</b><br>collar" for h in summary["hole_id"]],
        hoverinfo="text",
        showlegend=False,
    )


Bounds = Mapping[str, tuple[float, float]]


def focus_bounds(
    collars: pd.DataFrame, traces: pd.DataFrame, fence: float = 3.0, margin: float = 0.1
) -> Bounds:
    """Encuadre del núcleo del proyecto: sondajes completos cuyos collares no son atípicos.

    Un collar es atípico si su distancia en planta a la mediana de los collares supera
    `Q3 + fence · IQR` de esas distancias (valla de Tukey). Con `fence = 3` quedan fuera solo los
    collares muy alejados, como la serie artificial de la regla Q12. Los demás sondajes entran
    **enteros** (todas sus estaciones): ningún tramo del núcleo se recorta.

    Args:
        collars: `hole_id`, `x_m`, `y_m` (m).
        traces: estaciones desurveyadas (`hole_id`, `x`, `y`, `z`; m y msnm).
        fence: multiplicador del rango intercuartil (adimensional).
        margin: margen agregado a cada lado, como fracción del rango (adimensional).

    Returns:
        `{"x": (min, max), "y": ..., "z": ...}` en m y msnm.
    """
    x = collars["x_m"].astype(float)
    y = collars["y_m"].astype(float)
    distance = pd.Series(np.hypot(x - x.median(), y - y.median()), index=collars.index)
    q1, q3 = distance.quantile([0.25, 0.75])
    keep = distance <= q3 + fence * (q3 - q1)
    core = traces[traces["hole_id"].isin(collars.loc[keep, "hole_id"])]
    if core.empty:  # muy pocos collares para hablar de atípicos: se encuadra todo
        core = traces
    out: dict[str, tuple[float, float]] = {}
    for axis in ("x", "y", "z"):
        low_v, high_v = float(core[axis].min()), float(core[axis].max())
        pad = max((high_v - low_v) * margin, _MIN_PAD_M)
        out[axis] = (low_v - pad, high_v + pad)
    return out


def drillhole_figure(
    segments: pd.DataFrame,
    traces: pd.DataFrame,
    summary: pd.DataFrame,
    color_by: ColorBy,
    colors: Mapping[str, str],
    bounds: Bounds | None = None,
    layers: Sequence[go.Mesh3d] = (),
) -> go.Figure:
    """Escena 3D: trazas de contexto, tramos coloreados, capas (sólidos) y collares.

    Args:
        segments: tramos filtrados (`build_segments` + `filter_segments`).
        traces: gold `drillhole_traces` (todas las trazas, en gris como contexto).
        summary: `drillhole_summary` (collares: `x_m`, `y_m`, `z_msnm`).
        color_by: `au` (escala de ley) o `domain` (un color por dominio).
        colors: dominio → color (`minetwin.viz.theme.domain_colors`).
        bounds: encuadre (`focus_bounds`); `None` = extensión completa. En ambos casos la escena
            conserva las proporciones reales.
        layers: mallas adicionales (p. ej. `minetwin.viz.solids.solid_traces`), dibujadas
            después de los tramos.

    Returns:
        Figura Plotly.
    """
    data: list[go.Scatter3d] = [_context_trace(traces)]
    if color_by == "au":
        data += _grade_traces(segments)
    else:
        data += _domain_traces(segments, colors)
    data += list(layers)
    data.append(_collar_trace(summary))
    axis = {
        "backgroundcolor": BASALT,
        "gridcolor": BENCH,
        "zerolinecolor": BENCH,
        "showbackground": True,
        "tickfont": {"color": PENCIL, "size": 11},
        "tickformat": "d",
        "title": {"font": {"color": PENCIL, "size": 12}},
    }
    titles = {"x": "Este (m)", "y": "Norte (m)", "z": "Cota (msnm)"}
    scene: dict[str, object] = {
        "aspectmode": "data",
        "bgcolor": BASALT,
        "camera": {"eye": {"x": 0.95, "y": -0.95, "z": 0.6}},
    }
    for name, title in titles.items():
        scene[f"{name}axis"] = {**axis, "title": {**axis["title"], "text": title}}  # type: ignore[dict-item]
    if bounds is not None:
        spans = {name: bounds[name][1] - bounds[name][0] for name in titles}
        largest = max(spans.values())
        scene["aspectmode"] = "manual"
        scene["aspectratio"] = {name: span / largest for name, span in spans.items()}
        for name in titles:
            scene[f"{name}axis"]["range"] = list(bounds[name])  # type: ignore[index]
    fig = go.Figure(data=data)
    fig.update_layout(
        template=plotly_template(),
        height=660,
        uirevision="visor",
        legend={
            "x": 0.01,
            "y": 0.98,
            "itemsizing": "constant",
            "title": {"text": "Dominio" if color_by == "domain" else ""},
        },
        scene=scene,
    )
    return fig


def _rock_blocks(hole: pd.DataFrame) -> list[tuple[float, float, str]]:
    """Tramos contiguos del mismo dominio unidos en bloques `(desde, hasta, dominio)`."""
    blocks: list[tuple[float, float, str]] = []
    rock = hole[hole["domain"].notna()]
    for top, bottom, domain in rock[["depth_from", "depth_to", "domain"]].itertuples(index=False):
        if blocks and blocks[-1][2] == domain and abs(blocks[-1][1] - top) < 1e-6:
            blocks[-1] = (blocks[-1][0], float(bottom), str(domain))
        else:
            blocks.append((float(top), float(bottom), str(domain)))
    return blocks


def _core_log_customdata(assayed: pd.DataFrame, labels: NDArray[np.str_]) -> NDArray[np.object_]:
    """`[ley g/t, desde m, hasta m, rótulo]` por tramo, con los números como números."""
    data = np.empty((len(assayed), 4), dtype=object)
    data[:, 0] = assayed["au_gpt"].to_numpy(dtype=float)
    data[:, 1] = assayed["depth_from"].to_numpy(dtype=float)
    data[:, 2] = assayed["depth_to"].to_numpy(dtype=float)
    data[:, 3] = labels
    return data


def core_log_figure(
    segments: pd.DataFrame, hole_id: str, colors: Mapping[str, str], cutoff_gpt: float
) -> go.Figure:
    """Registro gráfico de un sondaje: columna de dominios y ley de Au contra profundidad.

    Args:
        segments: tramos de `build_segments` (sin filtrar).
        hole_id: sondaje a mostrar.
        colors: dominio → color.
        cutoff_gpt: ley de corte que se marca en el panel de Au (g/t).

    Returns:
        Figura con dos paneles que comparten la profundidad (m, hacia abajo): bloques de dominio
        y barras de ley de Au (eje log, color de la escala de ley).

    Raises:
        ValueError: si el sondaje no está en `segments`.
    """
    hole = segments[segments["hole_id"] == hole_id].sort_values("depth_from")
    if hole.empty:
        raise ValueError(f"sondaje desconocido: {hole_id}")
    fig = make_subplots(
        rows=1, cols=2, shared_yaxes=True, column_widths=[0.14, 0.86], horizontal_spacing=0.025
    )
    seen: set[str] = set()
    for top, bottom, domain in _rock_blocks(hole):
        fig.add_trace(
            go.Bar(
                x=["Dominio"],
                y=[bottom - top],
                base=[top],
                marker={"color": colors.get(domain, BENCH), "line": {"width": 0}},
                hovertext=f"{domain}<br>{top:.1f} a {bottom:.1f} m",
                hoverinfo="text",
                name=domain,
                legendgroup=domain,
                showlegend=domain not in seen,
                width=1.0,
            ),
            row=1,
            col=1,
        )
        seen.add(domain)
    assayed = hole[hole["au_gpt"].notna()]
    low = AU_RANGE_GPT[0] / 2
    grade = assayed["au_gpt"].to_numpy(dtype=float)
    censored = assayed["au_below_dl"].fillna(False).astype(bool).to_numpy()
    labels = np.where(censored, "bajo el límite de detección", [f"{v:.3f} g/t" for v in grade])
    shown = np.maximum(grade, low)
    length = (assayed["depth_to"] - assayed["depth_from"]).to_numpy(dtype=float)
    fig.add_trace(
        go.Bar(
            orientation="h",
            x=shown - low,
            base=[low] * len(shown),
            y=((assayed["depth_from"] + assayed["depth_to"]) / 2).to_numpy(dtype=float),
            width=length,
            marker={
                "color": [grade_to_color_value(float(v)) for v in grade],
                "colorscale": grade_colorscale(),
                "cmin": math.log10(AU_RANGE_GPT[0]),
                "cmax": math.log10(AU_RANGE_GPT[1]),
                "line": {"width": 0},
            },
            customdata=_core_log_customdata(assayed, labels),
            hovertemplate=(
                "Au %{customdata[3]}<br>%{customdata[1]:.1f} a %{customdata[2]:.1f} m"
                "<extra></extra>"
            ),
            name="Au",
            showlegend=False,
        ),
        row=1,
        col=2,
    )
    fig.add_vline(x=cutoff_gpt, line={"color": LOGSHEET, "dash": "dot", "width": 1}, row=1, col=2)
    depth = float(hole["depth_to"].max())
    fig.update_layout(
        template=plotly_template(),
        height=max(380, min(920, int(depth * 2.2))),
        barmode="overlay",
        bargap=0,
        margin={"l": 64, "r": 12, "t": 40, "b": 48},
        legend={"orientation": "h", "x": 0, "y": 1.0, "yanchor": "bottom", "title": {"text": ""}},
    )
    fig.update_yaxes(autorange="reversed", title={"text": "Profundidad (m)"}, row=1, col=1)
    fig.update_yaxes(autorange="reversed", row=1, col=2)
    fig.update_xaxes(showgrid=False, row=1, col=1)
    top_value = max(AU_RANGE_GPT[1], float(np.nanmax(grade)) if len(grade) else 1.0)
    fig.update_xaxes(
        type="log",
        range=[math.log10(low), math.log10(top_value * 1.2)],
        tickvals=list(_TICKS_GPT),
        ticktext=[f"{t:g}" for t in _TICKS_GPT],
        title={"text": "Au (g/t, escala log)"},
        row=1,
        col=2,
    )
    return fig
