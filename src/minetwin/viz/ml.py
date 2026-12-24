"""Figuras de machine learning (tarea 7.1): validación, ley predicha, dominio y anomalías.

El kriging conserva su color de Recursos (naranja) y el ML usa el azul; lo de contexto va en gris.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from minetwin.ml.anomalies import ERROR_KINDS, METHODS
from minetwin.ml.grade import ALL_DOMAINS, EVERYWHERE, MODELS
from minetwin.ml.grade_checks import THINNED
from minetwin.ml.ml_io import (
    FEATURE_LABELS,
    TABLES,
    shap_importance,
    total_metric,
)
from minetwin.ml.spatial_cv import SCHEME_LABELS
from minetwin.viz.geomet import LOST_COLOR
from minetwin.viz.resources import OK_COLOR, SGS_BAND, SGS_COLOR
from minetwin.viz.theme import (
    BASALT,
    BENCH,
    DOMAIN_PALETTE,
    LOGSHEET,
    PENCIL,
    SEQUENTIAL_COLORSCALE,
    plotly_template,
)

ML_COLOR: Final = SGS_COLOR
MODEL_COLORS: Final = {
    "geochem": ML_COLOR,
    "geochem_position": DOMAIN_PALETTE[2],
    "domain_mean": LOST_COLOR,
    "kriging": OK_COLOR,
}
CONTROL_COLOR: Final = "#9CC4F2"
BUFFER_LINES: Final = {
    "geochem": ("Sin los datos cercanos", ML_COLOR, None),
    THINNED: ("Sin la misma cantidad, al azar", CONTROL_COLOR, "dash"),
    "domain_mean": (MODELS["domain_mean"], LOST_COLOR, "dot"),
}
"""Nombre, color y trazo de cada línea de `buffer_figure`."""
GRADE_TICKS: Final = (0.01, 0.1, 1.0, 10.0)
SCATTER_BINS: Final = 60
GAP_M: Final = 0.01
"""Separación entre compósitos desde la que el perfil se corta (m)."""


def load_ml(gold_dir: Path) -> dict[str, pd.DataFrame]:
    """Lee las tablas gold de ML.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        Tabla por nombre (`TABLES`).

    Raises:
        FileNotFoundError: si falta alguna tabla.
    """
    paths = {name: gold_dir / f"{name}.parquet" for name in TABLES}
    missing = [p.name for p in paths.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing} en {gold_dir}: corre `make ml`")
    return {name: pd.read_parquet(path) for name, path in paths.items()}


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


def buffer_figure(buffer: pd.DataFrame, height: int = 380) -> go.Figure:
    """R² del modelo de ley al dejar una franja sin datos alrededor de la prueba.

    Args:
        buffer: tabla `ml_grade_buffer`.
        height: alto (px).

    Returns:
        Una línea por serie de `BUFFER_LINES`; las barras van del peor al mejor reparto. El control
        parte del mismo punto que el modelo, porque sin franja no se quita nada.
    """
    whole = buffer[buffer["domain"] == EVERYWHERE]
    start = whole[(whole["model"] == "geochem") & (whole["buffer_m"] == 0)]
    whole = pd.concat([whole, start.assign(model=THINNED)])
    fig = go.Figure()
    for model, (name, color, dash) in BUFFER_LINES.items():
        r2 = whole[whole["model"] == model].groupby("buffer_m")["r2"].agg(["mean", "min", "max"])
        mean, low, high = (r2[c].to_numpy(dtype=np.float64) for c in ("mean", "min", "max"))
        fig.add_trace(
            go.Scatter(
                x=r2.index.to_numpy(dtype=np.float64),
                y=mean,
                name=name,
                mode="lines+markers",
                line={"color": color, "width": 2, "dash": dash},
                marker={"size": 9, "color": color, "line": {"color": BASALT, "width": 2}},
                error_y={
                    "type": "data",
                    "symmetric": False,
                    "array": high - mean,
                    "arrayminus": mean - low,
                    "color": color,
                    "thickness": 1.5,
                    "width": 4,
                },
                customdata=np.column_stack([low, high]),
                hovertemplate=f"{name}<br>Franja de %{{x:g}} m: R² %{{y:.2f}} "
                "(%{customdata[0]:.2f} a %{customdata[1]:.2f})<extra></extra>",
            )
        )
    _layout(fig, height)
    fig.update_xaxes(
        title_text="Franja sin datos alrededor de la prueba (m)",
        tickvals=sorted(whole["buffer_m"].unique()),
    )
    fig.update_yaxes(title_text="Varianza explicada (R²)", tickformat=".1f", rangemode="tozero")
    return fig


def bias_figure(bias: pd.DataFrame, height: int = 380) -> go.Figure:
    """Sesgo de cada dominio con su intervalo y el que quedaría al corregirlo.

    Args:
        bias: tabla `ml_grade_bias`.
        height: alto (px).

    Returns:
        Un punto con su intervalo P5–P95 por dominio y otro, hueco, con el sesgo corregido (%). Los
        dominios sin intervalo no se dibujan: tienen muy pocos bloques.
    """
    data = bias[bias["bias_low"].notna()].iloc[::-1]
    names = ["Total" if d == ALL_DOMAINS else str(d) for d in data["domain"]]
    now, low, high, corrected = (
        100 * data[c].to_numpy(dtype=np.float64)
        for c in ("bias", "bias_low", "bias_high", "corrected_bias")
    )
    fig = go.Figure(
        go.Scatter(
            x=now,
            y=names,
            name="Sesgo e intervalo",
            mode="markers",
            marker={"size": 11, "color": ML_COLOR, "line": {"color": BASALT, "width": 2}},
            error_x={
                "type": "data",
                "symmetric": False,
                "array": high - now,
                "arrayminus": now - low,
                "color": ML_COLOR,
                "thickness": 2,
                "width": 5,
            },
            customdata=np.column_stack([low, high]),
            hovertemplate="%{y}: sesgo %{x:+.0f} % (%{customdata[0]:+.0f} a "
            "%{customdata[1]:+.0f} %)<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=corrected,
            y=names,
            name="Si se corrigiera",
            mode="markers",
            marker={
                "size": 9,
                "symbol": "diamond-open",
                "color": LOGSHEET,
                "line": {"color": LOGSHEET, "width": 1.5},
            },
            hovertemplate="%{y}: corregido, %{x:+.0f} %<extra></extra>",
        )
    )
    fig.add_vline(x=0, line={"color": PENCIL, "width": 1})
    _layout(fig, height)
    fig.update_xaxes(title_text="Sesgo de la ley media", ticksuffix=" %", tickformat="+d")
    fig.update_yaxes(showgrid=False)
    return fig


def _grade_axis(title: str) -> dict[str, object]:
    return {
        "title": {"text": title},
        "tickvals": [float(np.log10(t)) for t in GRADE_TICKS],
        "ticktext": [f"{t:g}" for t in GRADE_TICKS],
    }


def scatter_figure(predictions: pd.DataFrame, domain: str | None, height: int = 420) -> go.Figure:
    """Ley real contra ley predicha, como densidad de compósitos.

    Args:
        predictions: tabla `ml_grade_predictions` (ppb).
        domain: dominio; `None` = todos.
        height: alto (px).

    Returns:
        Conteo por celda (más claro = más compósitos) en escala logarítmica de ambas leyes, con la
        diagonal de acierto.
    """
    data = predictions if domain is None else predictions[predictions["domain"] == domain]
    x, y = (np.log10(data[c].to_numpy(dtype=np.float64) / 1000) for c in ("estimate", "true"))
    low = float(min(x.min(), y.min())) - 0.05
    high = float(max(x.max(), y.max())) + 0.05
    counts, edges, _ = np.histogram2d(y, x, bins=SCATTER_BINS, range=[[low, high], [low, high]])
    centers = (edges[:-1] + edges[1:]) / 2
    # El color va en escala log: miles de compósitos comparten el valor bajo el límite de detección.
    shown = np.log10(np.where(counts > 0, counts, np.nan))
    grades = np.broadcast_to(10**centers, counts.shape)
    fig = go.Figure(
        go.Heatmap(
            x=centers,
            y=centers,
            z=shown,
            colorscale=[[0.0, "#2A5B8C"], [0.5, "#338CED"], [1.0, "#DCEBFD"]],
            showscale=False,
            customdata=np.dstack([grades, grades.T, counts]),
            hovertemplate="Predicha %{customdata[0]:.2f} g/t<br>Real %{customdata[1]:.2f} g/t<br>"
            "%{customdata[2]:,.0f} compósitos<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[low, high],
            y=[low, high],
            mode="lines",
            line={"color": LOGSHEET, "width": 1, "dash": "dash"},
            hoverinfo="skip",
            showlegend=False,
        )
    )
    _layout(fig, height)
    fig.update_layout(
        xaxis=_grade_axis("Au predicho (g/t, escala log)"),
        yaxis=_grade_axis("Au ensayado (g/t, escala log)"),
    )
    fig.update_xaxes(range=[low, high], constrain="domain")
    fig.update_yaxes(range=[low, high], scaleanchor="x")
    return fig


def richest_holes(predictions: pd.DataFrame) -> list[str]:
    """Sondajes de mayor a menor acumulación de Au."""
    total = predictions.groupby("hole_id")["true"].sum().sort_values(ascending=False)
    return [str(hole) for hole in total.index]


def profile_figure(predictions: pd.DataFrame, hole: str, height: int = 340) -> go.Figure:
    """Ley ensayada y rango predicho a lo largo de un sondaje.

    Args:
        predictions: tabla `ml_grade_predictions` (ppb).
        hole: sondaje.
        height: alto (px).

    Returns:
        Banda P10–P90, mediana predicha y ensayo, en g/t; se cortan donde faltan compósitos.
    """
    data = predictions[predictions["hole_id"] == hole].sort_values("depth_from")
    start, end = (data[c].to_numpy(dtype=np.float64) for c in ("depth_from", "depth_to"))
    breaks = np.flatnonzero(start[1:] - end[:-1] > GAP_M) + 1
    depth = np.insert((start + end) / 2, breaks, np.nan)
    p10, p50, p90, true = (
        np.insert(data[c].to_numpy(dtype=np.float64) / 1000, breaks, np.nan)
        for c in ("p10", "p50", "p90", "true")
    )
    fig = go.Figure()
    pieces = np.split(np.arange(len(depth)), np.flatnonzero(np.isnan(depth)))
    for k, piece in enumerate(pieces):
        rows = piece[np.isfinite(depth[piece])]
        fig.add_trace(
            go.Scatter(
                x=np.r_[depth[rows], depth[rows][::-1]],
                y=np.r_[p90[rows], p10[rows][::-1]],
                fill="toself",
                fillcolor=SGS_BAND,
                line={"width": 0},
                mode="lines",
                hoverinfo="skip",
                name="Rango P10–P90",
                legendgroup="range",
                showlegend=k == 0,
            )
        )
    for name, values, color in (
        ("Mediana predicha", p50, ML_COLOR),
        ("Au ensayado", true, LOGSHEET),
    ):
        fig.add_trace(
            go.Scatter(
                x=depth,
                y=values,
                name=name,
                mode="lines",
                line={"color": color, "width": 2 if color == ML_COLOR else 1.5},
                hovertemplate=f"{name}: %{{y:.2f}} g/t<extra></extra>",
            )
        )
    _layout(fig, height)
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(title_text="Profundidad (m)", hoverformat=".0f")
    fig.update_yaxes(
        title_text="Au (g/t, escala log)",
        type="log",
        tickvals=list(GRADE_TICKS),
        ticktext=[f"{t:g}" for t in GRADE_TICKS],
    )
    return fig


def importance_figure(shap: pd.DataFrame, height: int = 320) -> go.Figure:
    """Cuánto mueve la ley cada variable, en promedio.

    Args:
        shap: tabla `ml_grade_shap`.
        height: alto (px).

    Returns:
        Barras en logaritmo natural, rotuladas con el factor que multiplica o divide la ley.
    """
    factor = shap_importance(shap).iloc[::-1]
    fig = go.Figure(
        go.Bar(
            x=np.log(factor.to_numpy(dtype=np.float64)),
            y=[FEATURE_LABELS.get(str(n), str(n)) for n in factor.index],
            orientation="h",
            marker={"color": ML_COLOR, "cornerradius": 4},
            text=[f"× {v:.2f}" for v in factor],
            textposition="outside",
            textfont={"color": LOGSHEET},
            cliponaxis=False,
            hovertemplate="%{y}: mueve la ley %{text}<extra></extra>",
        )
    )
    _layout(fig, height)
    fig.update_layout(bargap=0.45, margin={"l": 10, "r": 60, "t": 10, "b": 10})
    fig.update_xaxes(visible=False)
    fig.update_yaxes(showgrid=False)
    return fig


def dependence_figure(shap: pd.DataFrame, feature: str, height: int = 320) -> go.Figure:
    """Efecto de un elemento sobre la ley predicha según su contenido.

    Args:
        shap: tabla `ml_grade_shap`.
        feature: columna del elemento (ppm).
        height: alto (px).

    Returns:
        Un punto por compósito: factor por el que ese contenido multiplica la ley.
    """
    data = shap[(shap["feature"] == feature) & shap["value"].notna()]
    label = FEATURE_LABELS.get(feature, feature)
    fig = go.Figure(
        go.Scattergl(
            x=data["value"].to_numpy(dtype=np.float64),
            y=np.exp(data["contribution"].to_numpy(dtype=np.float64)),
            mode="markers",
            marker={"size": 5, "color": ML_COLOR, "opacity": 0.45},
            hovertemplate=f"{label} %{{x:.3g}} ppm: ley × %{{y:.2f}}<extra></extra>",
        )
    )
    fig.add_hline(y=1, line={"color": PENCIL, "width": 1})
    _layout(fig, height)
    fig.update_layout(margin={"l": 10, "r": 10, "t": 10, "b": 10})
    fig.update_xaxes(title_text=f"{label} (ppm, escala log)", type="log", dtick=1)
    fig.update_yaxes(
        title_text="Multiplica la ley por",
        type="log",
        tickvals=[0.1, 0.25, 0.5, 1, 2, 4, 10],
        ticktext=["0.1", "0.25", "0.5", "1", "2", "4", "10"],
    )
    return fig


def confusion_figure(confusion: pd.DataFrame, height: int = 380) -> go.Figure:
    """Qué dominio predice la geoquímica para cada dominio logueado.

    Args:
        confusion: tabla `ml_domain_confusion`.
        height: alto (px).

    Returns:
        Mapa de calor; cada fila suma 100 %.
    """
    share = confusion.pivot(index="logged", columns="predicted", values="share")
    counts = confusion.pivot(index="logged", columns="predicted", values="n")
    z = share.to_numpy(dtype=np.float64)
    names = [str(c) for c in share.columns]
    fig = go.Figure(
        go.Heatmap(
            x=names,
            y=[str(i) for i in share.index],
            z=z,
            zmin=0,
            zmax=1,
            colorscale=[list(stop) for stop in SEQUENTIAL_COLORSCALE],
            showscale=False,
            xgap=2,
            ygap=2,
            customdata=counts.to_numpy(),
            hovertemplate="Logueado %{y}, predicho %{x}<br>%{z:.0%} (%{customdata:,} compósitos)"
            "<extra></extra>",
        )
    )
    for i, row in enumerate(z):
        for j, value in enumerate(row):
            fig.add_annotation(
                x=names[j],
                y=str(share.index[i]),
                text=f"{value:.0%}",
                showarrow=False,
                font={"color": BASALT if value > 0.8 else LOGSHEET, "size": 13},
            )
    _layout(fig, height)
    fig.update_layout(margin={"l": 10, "r": 10, "t": 10, "b": 10})
    fig.update_xaxes(title_text="Dominio según la geoquímica", showgrid=False)
    fig.update_yaxes(title_text="Dominio logueado", autorange="reversed", showgrid=False)
    return fig


def detection_figure(detection: pd.DataFrame, review_share: float, height: int = 380) -> go.Figure:
    """Parte de los errores inyectados que encuentra cada método.

    Args:
        detection: tabla `ml_anomaly_detection`.
        review_share: parte de las muestras que se revisa (fracción): lo que daría el azar.
        height: alto (px).

    Returns:
        Barras por tipo de error y método, con la línea del azar.
    """
    recall = detection.pivot(index="error", columns="method", values="recall")
    kinds = [k for k in reversed(ERROR_KINDS) if k in recall.index]
    fig = go.Figure(
        [
            go.Bar(
                x=[float(recall[method][k]) for k in kinds],
                y=[ERROR_KINDS[k] for k in kinds],
                name=METHODS[method],
                orientation="h",
                marker={"color": color, "cornerradius": 4, "line": {"color": BASALT, "width": 2}},
                text=[f"{float(recall[method][k]):.0%}" for k in kinds],
                textposition="outside",
                textfont={"color": LOGSHEET},
                cliponaxis=False,
                hovertemplate=f"{METHODS[method]}<br>%{{y}}: %{{x:.0%}}<extra></extra>",
            )
            for method, color in (
                ("combined", LOGSHEET),
                ("largest_deviation", DOMAIN_PALETTE[2]),
                ("isolation_forest", ML_COLOR),
            )
        ]
    )
    fig.add_vline(
        x=review_share,
        line={"color": LOGSHEET, "width": 1, "dash": "dash"},
        layer="above",
    )
    _layout(fig, height)
    fig.update_layout(barmode="group", bargap=0.3, legend={"traceorder": "reversed"})
    fig.update_xaxes(tickformat=".0%", range=[0, 1.08], gridcolor=BENCH)
    fig.update_yaxes(showgrid=False, automargin=True)
    return fig


def estimate_figure(
    prediction: Mapping[str, float], cutoff_gpt: float, height: int = 190
) -> go.Figure:
    """Ley que predice el modelo para una muestra: rango, mediana y media.

    Args:
        prediction: `au_gpt`, `p10_gpt`, `p50_gpt` y `p90_gpt` (g/t).
        cutoff_gpt: ley de corte (g/t).
        height: alto (px).

    Returns:
        Rango P10–P90 en escala logarítmica, con la ley de corte como referencia.
    """
    low, middle, high = (prediction[k] for k in ("p10_gpt", "p50_gpt", "p90_gpt"))
    fig = go.Figure(
        [
            go.Scatter(
                x=[low, high],
                y=[0, 0],
                mode="lines",
                line={"color": SGS_BAND, "width": 22},
                name="P10 a P90",
                hovertemplate="%{x:.3g} g/t<extra>Límite del rango</extra>",
            ),
            go.Scatter(
                x=[middle],
                y=[0],
                mode="markers",
                marker={
                    "symbol": "line-ns",
                    "size": 22,
                    "line": {"color": LOGSHEET, "width": 2},
                },
                name="Mediana",
                hovertemplate="%{x:.3g} g/t<extra>Mediana</extra>",
            ),
            go.Scatter(
                x=[prediction["au_gpt"]],
                y=[0],
                mode="markers",
                marker={
                    "symbol": "diamond",
                    "size": 13,
                    "color": ML_COLOR,
                    "line": {"color": BASALT, "width": 2},
                },
                name="Media",
                hovertemplate="%{x:.3g} g/t<extra>Media</extra>",
            ),
        ]
    )
    fig.add_vline(x=cutoff_gpt, line={"color": PENCIL, "width": 1, "dash": "dot"})
    # En un eje logarítmico Plotly ubica las anotaciones por su log10.
    fig.add_annotation(
        x=float(np.log10(cutoff_gpt)),
        y=1,
        yref="paper",
        yanchor="bottom",
        text=f"corte {cutoff_gpt:g} g/t",
        font={"color": PENCIL},
        showarrow=False,
    )
    _layout(fig, height)
    fig.update_layout(
        margin={"l": 10, "r": 10, "t": 44, "b": 10},
        legend={"orientation": "h", "y": 1.22, "yanchor": "bottom", "x": 0},
    )
    ends = (min(low, cutoff_gpt) / 2, max(high, cutoff_gpt) * 2)
    fig.update_xaxes(
        type="log",
        range=[float(np.log10(v)) for v in ends],
        title_text="Au (g/t, escala log)",
        tickvals=[0.001, *GRADE_TICKS, 100.0],
        ticktext=[f"{t:g}" for t in (0.001, *GRADE_TICKS, 100.0)],
    )
    fig.update_yaxes(visible=False, range=[-1, 1])
    return fig
