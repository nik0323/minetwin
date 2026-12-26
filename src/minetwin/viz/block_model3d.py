"""Capa del modelo de bloques para el visor 3D (cierre de la Fase 4; propiedades SGS en la 5.3).

Diseño en `docs/superpowers/specs/2026-12-21-bloques-3d-design.md` y
`2026-12-21-recursos-design.md`. Los bloques estimados se agrupan en sus celdas madre (las de
20 m de los sólidos) y se dibujan como marcadores cuadrados; es solo visual.
"""

from collections.abc import Sequence
from typing import Final, Literal

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from numpy.typing import NDArray

from minetwin.viz.theme import (
    AU_RANGE_GPT,
    BASALT,
    CATEGORY_COLORS,
    RECOVERY_COLORSCALE,
    SEQUENTIAL_COLORSCALE,
    grade_colorscale,
)

BlockLayer = Literal["ok", "sgs_p10", "sgs_p50", "sgs_p90", "sgs_prob", "category", "recovery"]
BLOCK_LAYERS: Final[dict[BlockLayer, str]] = {
    "ok": "Ley OK",
    "sgs_p10": "Ley P10 (SGS)",
    "sgs_p50": "Ley P50 (SGS)",
    "sgs_p90": "Ley P90 (SGS)",
    "sgs_prob": "P(Au > corte)",
    "category": "Categoría",
    "recovery": "Recuperación de Au",
}
"""Propiedades de los bloques que muestra el visor."""
OK_FILTERED: Final[tuple[BlockLayer, ...]] = ("category", "recovery")
"""Propiedades que se filtran por la ley OK, no por su propio valor."""
SOURCES: Final[dict[BlockLayer, str]] = {
    "sgs_p10": "sgs_p10",
    "sgs_p50": "sgs_p50",
    "sgs_p90": "sgs_p90",
    "sgs_prob": "sgs_prob_above_cutoff",
}
"""Columna de `load_estimation` de cada propiedad opcional (leyes en ppb)."""
MARKER_SIZE: Final = 4
"""Lado del marcador (px): con ~7 000 celdas la escena se lee como un volumen."""


def available_block_layers(blocks: pd.DataFrame) -> list[BlockLayer]:
    """Propiedades que trae el modelo (solo la ley OK es fija)."""
    return [
        layer
        for layer in BLOCK_LAYERS
        if layer == "ok" or SOURCES.get(layer, layer) in blocks.columns
    ]


def available_cell_layers(cells: pd.DataFrame) -> list[BlockLayer]:
    """Propiedades que traen las celdas de `parent_cells`."""
    return [layer for layer in BLOCK_LAYERS if layer in cells.columns]


def parent_cells(blocks: pd.DataFrame, factor: Sequence[int]) -> pd.DataFrame:
    """Agrupa los bloques estimados en celdas madre.

    Args:
        blocks: bloques de `load_estimation` (`i`, `j`, `k`, `x`, `y`, `z`, `domain`, la columna
            `*_ok` y, si existen, las de la SGS, `category` y `recovery`).
        factor: bloques por celda en i, j, k (p. ej. `(2, 2, 4)` para celdas de 20 m).

    Returns:
        Por celda con algún bloque estimado: centro (`x`, `y`, `z`; media de todos sus bloques),
        `domain`, `blocks` (estimados) y una columna por propiedad disponible: leyes en g/t y
        probabilidad como media de los valores de sus bloques estimados (la media de los P10 no
        es el P10 de la celda), y la categoría más frecuente.
    """
    grade = next(c for c in blocks.columns if c.endswith("_ok"))
    fi, fj, fk = (int(f) for f in factor)
    keyed = blocks.assign(_ci=blocks["i"] // fi, _cj=blocks["j"] // fj, _ck=blocks["k"] // fk)
    keys = ["_ci", "_cj", "_ck"]
    # Centro con todos los bloques de la celda (la grilla es regular); valores con los estimados.
    cells = keyed.groupby(keys).agg(
        x=("x", "mean"), y=("y", "mean"), z=("z", "mean"), domain=("domain", "first")
    )
    done = keyed[keyed[grade].notna()]
    grouped = done.groupby(keys)
    cells = cells.join(grouped.size().rename("blocks"), how="inner")
    for layer in available_block_layers(blocks):
        if layer == "category":
            counts = done.groupby([*keys, "category"]).size().rename("n").reset_index()
            top = counts.sort_values("n", kind="stable").drop_duplicates(keys, keep="last")
            cells = cells.join(top.set_index(keys)["category"])
        else:
            scale = 1.0 if layer in ("sgs_prob", "recovery") else 1000.0
            cells[layer] = (
                grouped[grade if layer == "ok" else SOURCES.get(layer, layer)].mean() / scale
            )
    return cells.reset_index(drop=True)


def simulate_cells(
    cells: pd.DataFrame,
    blocks: pd.DataFrame,
    realizations: NDArray[np.float32],
    factor: Sequence[int],
    cutoff_gpt: float,
) -> pd.DataFrame:
    """Rango y probabilidad de cada celda, con la ley de la celda en cada realización.

    Promediar los P10 de los bloques exagera el rango: los bloques altos y bajos de una misma
    realización se compensan. Aquí se promedia primero la celda y después se toman los percentiles.

    Args:
        cells: salida de `parent_cells` con los mismos `blocks` y `factor`.
        blocks: los de `parent_cells`.
        realizations: ley simulada `(bloques, realizaciones)` en ppb, alineada con `blocks`.
        factor: bloques por celda en i, j, k.
        cutoff_gpt: ley de corte (g/t).

    Returns:
        `cells` con `sgs_p10`, `sgs_p50`, `sgs_p90` (g/t) y `sgs_prob` (0-1) de la celda; NaN donde
        algún bloque estimado no se simuló.

    Raises:
        ValueError: si las celdas no son las de esos bloques.
    """
    grade = next(c for c in blocks.columns if c.endswith("_ok"))
    done = blocks[grade].notna().to_numpy()
    index = blocks.loc[done, ["i", "j", "k"]].to_numpy(np.int64) // np.array(factor)
    # Orden por i, j, k: el mismo de `parent_cells`.
    _, inverse, count = np.unique(index, axis=0, return_inverse=True, return_counts=True)
    if len(count) != len(cells) or not np.array_equal(count, cells["blocks"].to_numpy()):
        raise ValueError("las celdas no corresponden a esos bloques")
    if cells.empty:
        return cells
    order = np.argsort(inverse, kind="stable")
    starts = np.concatenate([[0], np.cumsum(count)[:-1]])
    values = realizations[done][order].astype(np.float64)
    means = np.add.reduceat(values, starts, axis=0) / count[:, None] / 1000.0
    p10, p50, p90 = np.percentile(means, [10, 50, 90], axis=1)
    above = np.where(np.isnan(p50), np.nan, (means >= cutoff_gpt).mean(axis=1))
    return cells.assign(sgs_p10=p10, sgs_p50=p50, sgs_p90=p90, sgs_prob=above)


def block_traces(cells: pd.DataFrame, layer: BlockLayer, threshold: float) -> list[go.Scatter3d]:
    """Marcadores de las celdas que alcanzan un umbral, coloreadas por una propiedad.

    Args:
        cells: salida de `parent_cells`.
        layer: propiedad a mostrar.
        threshold: mínimo de la propiedad: ley (g/t) o probabilidad (0–1); con las
            de `OK_FILTERED`, ley OK mínima (g/t).

    Returns:
        Una traza `Scatter3d`; con `category`, una por categoría presente.
    """
    if layer == "category":
        rich = cells[cells["ok"] >= threshold]
        return [
            _trace(rich[rich["category"] == name], f"{name} (OK ≥ {threshold:g} g/t)", color)
            for name, color in CATEGORY_COLORS.items()
            if (rich["category"] == name).any()
        ]
    if layer == "recovery":
        rich = cells[cells["ok"] >= threshold]
        value = rich["recovery"].to_numpy(dtype=np.float64)
        known = cells["recovery"].dropna()
        low, high = np.quantile(known, [0.02, 0.98]) if len(known) else (0.0, 1.0)
        scale = {
            "colorscale": [list(p) for p in RECOVERY_COLORSCALE],
            "cmin": float(low),
            "cmax": float(max(high, low + 0.01)),
        }
        span = f"{100 * low:.0f} % (oscuro) a {100 * high:.0f} % (claro)"
        name = f"Recuperación de Au: {span}, OK ≥ {threshold:g} g/t"
        return [_trace(rich, name, value, scale)]
    shown = cells[cells[layer] >= threshold]
    value = shown[layer].to_numpy(dtype=np.float64)
    if layer == "sgs_prob":
        name = f"Bloques con P(Au > corte) ≥ {100 * threshold:.0f} %"
        scale = {"colorscale": [list(p) for p in SEQUENTIAL_COLORSCALE], "cmin": 0.0, "cmax": 1.0}
        return [_trace(shown, name, value, scale)]
    low, high = AU_RANGE_GPT
    label = "OK" if layer == "ok" else layer.removeprefix("sgs_").upper()
    scale = {
        "colorscale": grade_colorscale(),
        "cmin": float(np.log10(low)),
        "cmax": float(np.log10(high)),
    }
    color = np.log10(np.clip(value, low, high))
    return [_trace(shown, f"Bloques {label} ≥ {threshold:g} g/t", color, scale)]


def _trace(
    cells: pd.DataFrame,
    name: str,
    color: str | np.ndarray,
    scale: dict[str, object] | None = None,
) -> go.Scatter3d:
    """Traza de celdas con el detalle disponible al pasar el mouse."""
    lines = ["<b>Bloques %{customdata[0]}</b>", "Au OK %{customdata[1]:.2f} g/t"]
    columns = [cells["domain"], cells["ok"]]
    for column, text in (
        ("sgs_p10", "P10 %{{customdata[{k}]:.2f}} g/t"),
        ("sgs_p50", "P50 %{{customdata[{k}]:.2f}} g/t"),
        ("sgs_p90", "P90 %{{customdata[{k}]:.2f}} g/t"),
        ("sgs_prob", "P(Au > corte) %{{customdata[{k}]:.0%}}"),
        ("category", "%{{customdata[{k}]}}"),
        ("recovery", "Recuperación %{{customdata[{k}]:.1%}}"),
    ):
        if column in cells.columns:
            lines.append(text.format(k=len(columns)))
            columns.append(cells[column])
    return go.Scatter3d(
        x=cells["x"],
        y=cells["y"],
        z=cells["z"],
        mode="markers",
        name=name,
        marker={
            "size": MARKER_SIZE,
            "symbol": "square",
            "color": color,
            "opacity": 0.9,
            "line": {"color": BASALT, "width": 0},
            **(scale or {}),
        },
        customdata=np.column_stack(columns) if len(cells) else None,
        hovertemplate="<br>".join(lines) + "<extra></extra>",
        showlegend=True,
    )
