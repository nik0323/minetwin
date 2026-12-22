"""Capa del modelo de bloques para el visor 3D (cierre de la Fase 4).

Diseño en `docs/superpowers/specs/2026-12-21-bloques-3d-design.md`. Los bloques estimados por OK
se agrupan en sus celdas madre (las de 20 m de los sólidos) y se dibujan como marcadores
cuadrados con la escala de ley de la plataforma; es solo visual.
"""

from collections.abc import Sequence
from typing import Final

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from minetwin.viz.theme import AU_RANGE_GPT, BASALT, grade_colorscale

CELL_COLUMNS: Final = ("x", "y", "z", "domain", "au_gpt", "blocks")
MARKER_SIZE: Final = 4
"""Lado del marcador (px): con ~7 000 celdas la escena se lee como un volumen."""


def parent_cells(blocks: pd.DataFrame, factor: Sequence[int]) -> pd.DataFrame:
    """Agrupa los bloques estimados en celdas madre.

    Args:
        blocks: `block_model` (`i`, `j`, `k`, `x`, `y`, `z`, `domain` y la columna `*_ok`).
        factor: bloques por celda en i, j, k (p. ej. `(2, 2, 4)` para celdas de 20 m).

    Returns:
        `CELL_COLUMNS` por celda con algún bloque estimado: centro de la celda (media de
        todos sus bloques; m, m, msnm), dominio, ley media OK de los bloques estimados (g/t) y
        cuántos son.
    """
    grade = next(c for c in blocks.columns if c.endswith("_ok"))
    fi, fj, fk = (int(f) for f in factor)
    keyed = blocks.assign(_ci=blocks["i"] // fi, _cj=blocks["j"] // fj, _ck=blocks["k"] // fk)
    keys = ["_ci", "_cj", "_ck"]
    # Centro con todos los bloques de la celda (la grilla es regular); ley con los estimados.
    centres = keyed.groupby(keys).agg(
        x=("x", "mean"), y=("y", "mean"), z=("z", "mean"), domain=("domain", "first")
    )
    grades = (
        keyed[keyed[grade].notna()]
        .groupby(keys)
        .agg(au_ppb=(grade, "mean"), blocks=(grade, "size"))
    )
    cells = centres.join(grades, how="inner")
    cells["au_gpt"] = cells["au_ppb"] / 1000.0
    return cells.reset_index(drop=True)[list(CELL_COLUMNS)]


def block_trace(cells: pd.DataFrame, cutoff_gpt: float) -> go.Scatter3d:
    """Marcadores de las celdas con ley media igual o mayor que el corte.

    Args:
        cells: salida de `parent_cells`.
        cutoff_gpt: ley de corte (g/t Au).

    Returns:
        Traza `Scatter3d` coloreada con la escala de ley (log10, g/t).
    """
    shown = cells[cells["au_gpt"] >= cutoff_gpt]
    low, high = AU_RANGE_GPT
    color = np.log10(np.clip(shown["au_gpt"].to_numpy(dtype=np.float64), low, high))
    return go.Scatter3d(
        x=shown["x"],
        y=shown["y"],
        z=shown["z"],
        mode="markers",
        name=f"Bloques OK ≥ {cutoff_gpt:g} g/t",
        marker={
            "size": MARKER_SIZE,
            "symbol": "square",
            "color": color,
            "colorscale": grade_colorscale(),
            "cmin": float(np.log10(low)),
            "cmax": float(np.log10(high)),
            "opacity": 0.9,
            "line": {"color": BASALT, "width": 0},
        },
        customdata=np.column_stack([shown["domain"], shown["au_gpt"], shown["blocks"]])
        if len(shown)
        else None,
        hovertemplate=(
            "<b>Bloques %{customdata[0]}</b><br>Au OK medio %{customdata[1]:.2f} g/t<br>"
            "%{customdata[2]} bloques de la celda<extra></extra>"
        ),
        showlegend=True,
    )
