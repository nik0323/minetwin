"""Figuras del modelo de bloques (tarea 4.2): plantas y secciones con los compósitos encima.

Usan las tablas gold de `minetwin.geostats.kriging_io` y el sistema visual de
`minetwin.viz.theme`: la ley con la escala de oro en log10 (g/t), la desviación estándar del OK
con una rampa secuencial de un solo tono (azul) y la eficiencia de kriging con una divergente
rojo ↔ azul con el gris neutro en 0.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from minetwin.block_model.resources_io import CLASS_TABLE
from minetwin.geomet.geomet_io import BLOCK_TABLE as GEOMET_TABLE
from minetwin.geostats.ik_io import BLOCK_TABLE as IK_TABLE
from minetwin.geostats.kriging_io import BLOCK_TABLE, SUMMARY_TABLE
from minetwin.geostats.sgs_io import BLOCK_TABLE as SGS_TABLE
from minetwin.viz.theme import (
    ARSENIC_COLORSCALE,
    AU_RANGE_GPT,
    BASALT,
    CATEGORY_COLORS,
    LOGSHEET,
    PENCIL,
    RECOVERY_COLORSCALE,
    SEQUENTIAL_COLORSCALE,
    grade_colorscale,
    plotly_template,
)

View = Literal["plan", "ns", "ew"]
Layer = Literal[
    "ok",
    "sk",
    "std",
    "efficiency",
    "etype",
    "prob",
    "sgs_p50",
    "sgs_range",
    "sgs_prob",
    "category",
    "arsenic",
    "recovery",
    "penalty",
]


@dataclass(frozen=True)
class ViewSpec:
    """Orientación de un corte.

    Attributes:
        label: rótulo en español.
        fixed: columna de índice constante en el corte (`i`, `j` o `k`).
        fixed_coord: coordenada constante (`x`, `y` o `z`).
        horizontal: coordenada del eje horizontal de la figura.
        vertical: coordenada del eje vertical de la figura.
    """

    label: str
    fixed: str
    fixed_coord: str
    horizontal: str
    vertical: str


VIEWS: Final[dict[View, ViewSpec]] = {
    "plan": ViewSpec("Planta", "k", "z", "x", "y"),
    "ns": ViewSpec("Sección N-S", "i", "x", "y", "z"),
    "ew": ViewSpec("Sección E-O", "j", "y", "x", "z"),
}
AXIS_TITLES: Final = {"x": "Este (m)", "y": "Norte (m)", "z": "Cota (msnm)"}
COMPOSITE_COORDS: Final = {"x": "x_mid", "y": "y_mid", "z": "z_mid"}
LAYERS: Final[dict[Layer, str]] = {
    "ok": "Ley OK",
    "sk": "Ley SK",
    "std": "σ OK",
    "efficiency": "Eficiencia",
    "etype": "E-type IK",
    "prob": "P(Au > corte)",
    "sgs_p50": "SGS P50",
    "sgs_range": "SGS P90 − P10",
    "sgs_prob": "SGS P(Au > corte)",
    "category": "Categoría",
    "arsenic": "As",
    "recovery": "Recuperación de Au",
    "penalty": "Penalidad por As",
}
IK_LAYERS: Final[tuple[Layer, ...]] = ("etype", "prob")
"""Capas del kriging de indicadores (4.4): solo si existe `block_model_ik`."""
SGS_LAYERS: Final[tuple[Layer, ...]] = ("sgs_p50", "sgs_range", "sgs_prob")
"""Capas de la simulación (5.1): solo si existe `block_model_sgs_summary`."""
CLASS_LAYERS: Final[tuple[Layer, ...]] = ("category",)
"""Capas de la clasificación (5.3): solo si existe `block_class`."""
GEOMET_LAYERS: Final[tuple[Layer, ...]] = ("arsenic", "recovery", "penalty")
"""Capas geometalúrgicas (6.1): solo si existe `block_geomet`."""
GRADE_LAYERS: Final[tuple[Layer, ...]] = ("ok", "sk", "etype", "sgs_p50")
PROBABILITY_LAYERS: Final[tuple[Layer, ...]] = ("prob", "sgs_prob")
EFFICIENCY_COLORSCALE: Final = ((0.0, "#EB6263"), (0.5, "#383838"), (1.0, "#338CED"))
"""Divergente rojo ↔ azul con gris neutro en 0: negativa (extrapolación) en rojo."""
EFFICIENCY_RANGE: Final = (-1.0, 1.0)
GRADE_TICKS_GPT: Final = (0.01, 0.1, 1.0, 10.0)
ARSENIC_RANGE_PPM: Final = (10.0, 10_000.0)
"""Rango de la escala de As (ppm); se representa en log10."""
ARSENIC_TICKS_PPM: Final = (10, 100, 1000, 10_000)
COMPOSITE_COLUMNS: Final = ("hole_id", "depth_from", "domain", "x_mid", "y_mid", "z_mid")


def estimation_stamp(gold_dir: Path) -> float:
    """Marca de versión del modelo de bloques y de sus capas opcionales, para la caché de la web.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        Fecha de modificación más reciente entre `block_model`, IK, SGS, clasificación y
        geometalurgia (s desde la época); 0 si no existe `block_model.parquet`.
    """
    tables = (BLOCK_TABLE, IK_TABLE, SGS_TABLE, CLASS_TABLE, GEOMET_TABLE)
    paths = [gold_dir / f"{t}.parquet" for t in tables]
    if not paths[0].is_file():
        return 0.0
    return max(path.stat().st_mtime for path in paths if path.is_file())


def load_estimation(
    gold_dir: Path, composites_table: str, variable: str
) -> dict[str, pd.DataFrame]:
    """Lee el modelo de bloques, su resumen y los compósitos estimables.

    Args:
        gold_dir: `data/03_gold/`.
        composites_table: tabla de compósitos del largo principal (p. ej. `composites_2m`).
        variable: columna de ley de los compósitos (p. ej. `au_ppb_cap`).

    Returns:
        `blocks` (con el E-type y la probabilidad sobre el corte del IK si existe
        `block_model_ik`, y P10 / P50 / P90 y probabilidad de la SGS con prefijo `sgs_` si existe
        `block_model_sgs_summary`, la categoría si existe `block_class` y As, recuperación
        y penalidad si existe `block_geomet`), `summary` y
        `composites` (estimables con ley; `grade`).

    Raises:
        FileNotFoundError: si falta alguna tabla.
    """
    names = {"blocks": BLOCK_TABLE, "summary": SUMMARY_TABLE, "composites": composites_table}
    paths = {key: gold_dir / f"{name}.parquet" for key, name in names.items()}
    missing = [p.name for p in paths.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing} en {gold_dir}: corre `make kriging`")
    composites = pd.read_parquet(paths["composites"])
    usable = composites[composites["estimable"] & composites[variable].notna()]
    blocks = pd.read_parquet(paths["blocks"])
    ik_path = gold_dir / f"{IK_TABLE}.parquet"
    if ik_path.is_file():  # capas del IK (4.4), opcionales
        ik = pd.read_parquet(ik_path)
        keep = ["i", "j", "k", *[c for c in ik.columns if c.endswith("_ik_etype")]]
        blocks = blocks.merge(ik[[*keep, "prob_above_cutoff"]], on=["i", "j", "k"], how="left")
    sgs_path = gold_dir / f"{SGS_TABLE}.parquet"
    if sgs_path.is_file():  # capas de la SGS (5.1), opcionales
        sgs = pd.read_parquet(sgs_path)[["i", "j", "k", "p10", "p50", "p90", "prob_above_cutoff"]]
        sgs = sgs.rename(
            columns={
                "p10": "sgs_p10",
                "p50": "sgs_p50",
                "p90": "sgs_p90",
                "prob_above_cutoff": "sgs_prob_above_cutoff",
            }
        )
        blocks = blocks.merge(sgs, on=["i", "j", "k"], how="left")
    class_path = gold_dir / f"{CLASS_TABLE}.parquet"
    if class_path.is_file():  # categoría de recursos (5.3), opcional
        category = pd.read_parquet(class_path, columns=["i", "j", "k", "category"])
        blocks = blocks.merge(category, on=["i", "j", "k"], how="left")
    geomet_path = gold_dir / f"{GEOMET_TABLE}.parquet"
    if geomet_path.is_file():  # As, recuperación y penalidad (6.1), opcionales
        columns = ["i", "j", "k", "as_ppm", "recovery", "penalty_usd_t"]
        geomet = pd.read_parquet(geomet_path, columns=columns)
        blocks = blocks.merge(geomet, on=["i", "j", "k"], how="left")
    return {
        "blocks": blocks,
        "summary": pd.read_parquet(paths["summary"]),
        "composites": usable[list(COMPOSITE_COLUMNS)].assign(grade=usable[variable]),
    }


def slice_levels(blocks: pd.DataFrame, view: View) -> pd.DataFrame:
    """Cortes disponibles de una vista: índice, coordenada y bloques estimados.

    Args:
        blocks: tabla `block_model`.
        view: orientación.

    Returns:
        `index`, `coord` (m o msnm) y `estimated`, ordenados por índice; solo cortes con
        bloques estimados.
    """
    spec = VIEWS[view]
    grade = _grade_column(blocks, "ok")
    estimated = blocks[blocks[grade].notna()]
    grouped = estimated.groupby(spec.fixed).agg(
        coord=(spec.fixed_coord, "first"), estimated=(grade, "size")
    )
    return grouped.reset_index().rename(columns={spec.fixed: "index"})


def _grade_column(blocks: pd.DataFrame, method: str) -> str:
    """Columna de ley de un método (`au_ppb_ok`, ...): la que termina en `_<método>`."""
    matches = [c for c in blocks.columns if c.endswith(f"_{method}") and not c.endswith("_var")]
    return matches[0]


def available_layers(blocks: pd.DataFrame) -> list[Layer]:
    """Capas que se pueden mostrar: las de IK, SGS, categoría y geometalurgia, solo si están."""
    hidden: set[Layer] = set()
    for column, layers in (
        ("prob_above_cutoff", IK_LAYERS),
        ("sgs_p50", SGS_LAYERS),
        ("category", CLASS_LAYERS),
        ("recovery", GEOMET_LAYERS),
    ):
        if column not in blocks.columns:
            hidden |= set(layers)
    return [layer for layer in LAYERS if layer not in hidden]


def layer_values(blocks: pd.DataFrame, layer: Layer) -> np.ndarray:
    """Valores a colorear de una capa.

    Args:
        blocks: bloques (`block_model`).
        layer: capa.

    Returns:
        Ley en log10 de g/t recortada a `AU_RANGE_GPT` (`ok`, `sk`, `etype`), desviación
        estándar del OK en g/t (`std`), eficiencia (`efficiency`) o probabilidad de superar la
        ley de corte (`prob`); P50 de la SGS como ley, su rango P90 − P10 en g/t y su
        probabilidad sobre la ley de corte (`sgs_*`); o el índice de la categoría en
        `CATEGORY_COLORS` (`category`). As en log10 de ppm recortado a `ARSENIC_RANGE_PPM`
        (`arsenic`), recuperación (`recovery`, fracción) y penalidad (`penalty`, USD/t).
    """
    if layer == "arsenic":
        low, high = ARSENIC_RANGE_PPM
        clipped = np.clip(blocks["as_ppm"].to_numpy(dtype=np.float64), low, high)
        return np.asarray(np.log10(clipped), dtype=np.float64)
    if layer in ("recovery", "penalty"):
        column = "recovery" if layer == "recovery" else "penalty_usd_t"
        return blocks[column].to_numpy(dtype=np.float64)
    if layer == "category":
        codes = {name: float(k) for k, name in enumerate(CATEGORY_COLORS)}
        return blocks["category"].map(codes).to_numpy(dtype=np.float64)
    if layer == "etype":
        column = next(c for c in blocks.columns if c.endswith("_ik_etype"))
        return grade_color(blocks[column].to_numpy(dtype=np.float64) / 1000.0)
    if layer == "prob":
        return blocks["prob_above_cutoff"].to_numpy(dtype=np.float64)
    if layer == "sgs_p50":
        return grade_color(blocks["sgs_p50"].to_numpy(dtype=np.float64) / 1000.0)
    if layer == "sgs_range":
        spread = blocks["sgs_p90"] - blocks["sgs_p10"]
        return np.asarray(spread.to_numpy(dtype=np.float64) / 1000.0, dtype=np.float64)
    if layer == "sgs_prob":
        return blocks["sgs_prob_above_cutoff"].to_numpy(dtype=np.float64)
    if layer in ("ok", "sk"):
        gpt = blocks[_grade_column(blocks, layer)].to_numpy(dtype=np.float64) / 1000.0
        return grade_color(gpt)
    if layer == "std":
        var = blocks[_grade_column(blocks, "ok") + "_var"].to_numpy(dtype=np.float64)
        return np.asarray(np.sqrt(np.clip(var, 0.0, None)) / 1000.0, dtype=np.float64)
    return blocks["efficiency"].to_numpy(dtype=np.float64)


def grade_color(gpt: np.ndarray) -> np.ndarray:
    """log10 de la ley (g/t) recortada a `AU_RANGE_GPT` (NaN se conserva)."""
    low, high = AU_RANGE_GPT
    return np.asarray(np.log10(np.clip(gpt, low, high)), dtype=np.float64)


def _colorbar(layer: Layer) -> dict[str, object]:
    base: dict[str, object] = {
        "thickness": 12,
        "outlinewidth": 0,
        "tickfont": {"color": PENCIL},
        "title": {"side": "right", "font": {"color": PENCIL}},
    }
    if layer == "category":
        base["tickvals"] = list(range(len(CATEGORY_COLORS)))
        base["ticktext"] = list(CATEGORY_COLORS)
        base["title"] = {"text": "", "side": "right"}
    elif layer == "arsenic":
        base["tickvals"] = [float(np.log10(t)) for t in ARSENIC_TICKS_PPM]
        base["ticktext"] = [f"{t:,}".replace(",", " ") for t in ARSENIC_TICKS_PPM]
        base["title"] = {"text": "As (ppm)", "side": "right", "font": {"color": PENCIL}}
    elif layer == "recovery":
        base["tickformat"] = ".0%"
        base["title"] = {"text": "Recuperación", "side": "right", "font": {"color": PENCIL}}
    elif layer == "penalty":
        base["title"] = {"text": "USD/t de mineral", "side": "right", "font": {"color": PENCIL}}
    elif layer in GRADE_LAYERS:
        base["tickvals"] = [float(np.log10(t)) for t in GRADE_TICKS_GPT]
        base["ticktext"] = [f"{t:g}" for t in GRADE_TICKS_GPT]
        base["title"] = {"text": "Au (g/t)", "side": "right", "font": {"color": PENCIL}}
    elif layer == "std":
        base["title"] = {"text": "σ OK (g/t)", "side": "right", "font": {"color": PENCIL}}
    elif layer in PROBABILITY_LAYERS:
        base["title"] = {"text": "P(Au > corte)", "side": "right", "font": {"color": PENCIL}}
    elif layer == "sgs_range":
        base["title"] = {"text": "P90 − P10 (g/t)", "side": "right", "font": {"color": PENCIL}}
    else:
        base["title"] = {"text": "Eficiencia", "side": "right", "font": {"color": PENCIL}}
    return base


def _scale(layer: Layer, values: np.ndarray) -> dict[str, object]:
    if layer == "category":  # un tramo plano por categoría
        n = len(CATEGORY_COLORS)
        steps = [
            [edge / n, color]
            for k, color in enumerate(CATEGORY_COLORS.values())
            for edge in (k, k + 1)
        ]
        return {"colorscale": steps, "zmin": -0.5, "zmax": n - 0.5}
    if layer == "arsenic":
        low, high = (float(np.log10(v)) for v in ARSENIC_RANGE_PPM)
        return {"colorscale": [list(p) for p in ARSENIC_COLORSCALE], "zmin": low, "zmax": high}
    if layer in ("recovery", "penalty"):
        finite = values[np.isfinite(values)]
        low, high = np.quantile(finite, [0.02, 0.98]) if finite.size else (0.0, 1.0)
        ramp = RECOVERY_COLORSCALE if layer == "recovery" else ARSENIC_COLORSCALE
        zmin = float(low) if layer == "recovery" else 0.0
        zmax = float(high) if high > zmin else zmin + 0.01  # capa constante
        return {"colorscale": [list(p) for p in ramp], "zmin": zmin, "zmax": zmax}
    if layer in PROBABILITY_LAYERS:
        return {"colorscale": [list(p) for p in SEQUENTIAL_COLORSCALE], "zmin": 0.0, "zmax": 1.0}
    if layer in GRADE_LAYERS:
        low, high = AU_RANGE_GPT
        return {
            "colorscale": grade_colorscale(),
            "zmin": float(np.log10(low)),
            "zmax": float(np.log10(high)),
        }
    if layer in ("std", "sgs_range"):
        finite = values[np.isfinite(values)]
        top = float(np.quantile(finite, 0.98)) if finite.size else 1.0
        return {"colorscale": [list(p) for p in SEQUENTIAL_COLORSCALE], "zmin": 0.0, "zmax": top}
    low, high = EFFICIENCY_RANGE
    return {"colorscale": [list(p) for p in EFFICIENCY_COLORSCALE], "zmin": low, "zmax": high}


def slice_figure(
    blocks: pd.DataFrame,
    composites: pd.DataFrame,
    view: View,
    index: int,
    layer: Layer,
    block_size_m: Sequence[float],
    domains: Sequence[str] | None = None,
    height: int = 620,
    show_composites: bool = True,
) -> go.Figure:
    """Planta o sección del modelo de bloques con los compósitos de la franja encima.

    Args:
        blocks: tabla `block_model`.
        composites: compósitos de `load_estimation` (columna `grade` en ppb).
        view: orientación del corte.
        index: índice del corte (`k` en planta, `i` en N-S, `j` en E-O).
        layer: capa a colorear.
        block_size_m: tamaño del bloque en x, y, z (m).
        domains: dominios a mostrar (`None` = todos).
        height: alto de la figura (px).
        show_composites: dibujar los compósitos (su color es siempre la ley de Au).

    Returns:
        Figura con un mapa de calor de los bloques (NaN = sin bloque o sin estimar), encuadrado
        en la extensión de los bloques estimados mostrados en el corte, y los compósitos de la
        franja (a menos de medio bloque del plano) dentro del encuadre.
    """
    spec = VIEWS[view]
    size = dict(zip("xyz", map(float, block_size_m), strict=True))
    index_of = {"x": "i", "y": "j", "z": "k"}
    shown = blocks if domains is None else blocks[blocks["domain"].isin(list(domains))]
    origin = {
        axis: float(blocks[axis].iloc[0] - blocks[index_of[axis]].iloc[0] * size[axis])
        for axis in "xyz"
    }
    h_idx, v_idx = index_of[spec.horizontal], index_of[spec.vertical]
    # Encuadre: la extensión de los bloques estimados mostrados en este corte (un sondaje aislado
    # a kilómetros no debe estirar todos los cortes); sin estimados, la de todo el modelo.
    framed = shown[(shown[spec.fixed] == index) & shown[_grade_column(shown, "ok")].notna()]
    if framed.empty:
        framed = blocks
    h_range = np.arange(framed[h_idx].min(), framed[h_idx].max() + 1)
    v_range = np.arange(framed[v_idx].min(), framed[v_idx].max() + 1)
    plane = shown[
        (shown[spec.fixed] == index)
        & shown[h_idx].between(h_range[0], h_range[-1])
        & shown[v_idx].between(v_range[0], v_range[-1])
    ]
    grid = np.full((len(v_range), len(h_range)), np.nan)
    gpt = np.full_like(grid, np.nan)
    count = np.full_like(grid, np.nan)
    dom = np.full(grid.shape, "", dtype=object)
    rows = plane[v_idx].to_numpy() - v_range[0]
    cols = plane[h_idx].to_numpy() - h_range[0]
    values = layer_values(plane, layer)
    grid[rows, cols] = values
    gpt[rows, cols] = plane[_grade_column(plane, "ok")].to_numpy(dtype=np.float64) / 1000.0
    count[rows, cols] = plane["n_samples"].to_numpy(dtype=np.float64)
    dom[rows, cols] = plane["domain"].to_numpy(dtype=object)
    h_coord = origin[spec.horizontal] + h_range * size[spec.horizontal]
    v_coord = origin[spec.vertical] + v_range * size[spec.vertical]
    # Valores redondeados: la figura viaja como JSON al navegador (cientos de miles de celdas).
    grid = np.round(grid, 3)
    custom = np.dstack([np.round(gpt, 3), count, dom])
    extra = ""
    if layer in GEOMET_LAYERS:
        detail = np.full((*grid.shape, 3), np.nan)
        detail[rows, cols] = plane[["as_ppm", "recovery", "penalty_usd_t"]].to_numpy(np.float64)
        custom = np.dstack([custom, np.round(detail, 3)])
        extra = (
            "<br>As: %{customdata[3]:.0f} ppm<br>Recuperación: %{customdata[4]:.1%}"
            "<br>Penalidad: %{customdata[5]:.2f} USD/t"
        )
    # Recuperación y penalidad: escala de todo el modelo, para comparar cortes entre sí.
    whole = layer in ("recovery", "penalty")
    scale = _scale(layer, layer_values(shown, layer) if whole else grid)
    fig = go.Figure(
        go.Heatmap(
            x=h_coord,
            y=v_coord,
            z=grid,
            customdata=custom,
            colorbar=_colorbar(layer),
            hoverongaps=False,
            hovertemplate=(
                f"{AXIS_TITLES[spec.horizontal]}: %{{x:,.0f}}<br>"
                f"{AXIS_TITLES[spec.vertical]}: %{{y:,.0f}}<br>"
                "Dominio: %{customdata[2]}<br>Au OK: %{customdata[0]:.2f} g/t<br>"
                f"Compósitos usados: %{{customdata[1]:.0f}}{extra}<extra></extra>"
            ),
            name="Bloques",
            **scale,
        )
    )
    fixed_coord = origin[spec.fixed_coord] + index * size[spec.fixed_coord]
    near = composites if show_composites else composites.iloc[:0]
    near = near[
        (near[COMPOSITE_COORDS[spec.fixed_coord]] - fixed_coord).abs() <= size[spec.fixed_coord] / 2
    ]
    if domains is not None:
        near = near[near["domain"].isin(list(domains))]
    for axis, coord in ((spec.horizontal, h_coord), (spec.vertical, v_coord)):
        half = size[axis] / 2
        near = near[near[COMPOSITE_COORDS[axis]].between(coord[0] - half, coord[-1] + half)]
    grade_scale = _scale("ok", np.array([]))
    fig.add_trace(
        go.Scatter(
            x=near[COMPOSITE_COORDS[spec.horizontal]],
            y=near[COMPOSITE_COORDS[spec.vertical]],
            mode="markers",
            name="Compósitos",
            marker={
                "size": 8,
                "color": grade_color(near["grade"].to_numpy(dtype=np.float64) / 1000.0),
                "colorscale": grade_scale["colorscale"],
                "cmin": grade_scale["zmin"],
                "cmax": grade_scale["zmax"],
                "line": {"color": BASALT, "width": 2},
            },
            customdata=np.column_stack(
                [near["hole_id"], near["depth_from"], near["grade"] / 1000.0]
            )
            if len(near)
            else None,
            hovertemplate=(
                "Sondaje %{customdata[0]} a %{customdata[1]:.0f} m<br>"
                "Au compósito: %{customdata[2]:.2f} g/t<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        template=plotly_template(),
        height=height,
        showlegend=False,
        margin={"l": 64, "r": 8, "t": 8, "b": 48},
        xaxis={"title": {"text": AXIS_TITLES[spec.horizontal]}, "tickformat": ",d"},
        yaxis={
            "title": {"text": AXIS_TITLES[spec.vertical]},
            "tickformat": ",d",
            "scaleanchor": "x",
            "scaleratio": 1,
        },
        font={"color": LOGSHEET},
    )
    return fig
