"""Relaciones entre intervalos de un mismo sondaje: traslapes (Q6) y gaps (Q7).

Un intervalo es `[depth_from, depth_to)` en metros a lo largo del sondaje. Dos intervalos se
traslapan si `max(from) < min(to) − tol`; hay un gap cuando un intervalo empieza más de `tol`
después del final más profundo de los anteriores.
"""

import numpy as np
import pandas as pd

OVERLAP_COLUMNS = ("left", "right", "same_interval")
GAP_COLUMNS = ("hole_id", "gap_from", "gap_to")


def find_overlaps(
    df: pd.DataFrame,
    *,
    tol: float,
    hole_col: str = "hole_id",
    from_col: str = "depth_from",
    to_col: str = "depth_to",
) -> pd.DataFrame:
    """Pares de intervalos traslapados dentro de cada sondaje.

    Args:
        df: intervalos; `from_col` y `to_col` en metros, numéricos y sin nulos.
        tol: traslape mínimo para contar (m); absorbe errores de redondeo.
        hole_col: columna con el id del sondaje.
        from_col: columna con la profundidad inicial (m).
        to_col: columna con la profundidad final (m).

    Returns:
        Columnas `left`, `right` (etiquetas del índice de `df`; `left` es el intervalo que empieza
        antes) y `same_interval` (`True` si ambos extremos coinciden dentro de `tol`). Ordenado por
        sondaje y posición en profundidad.
    """
    records: list[tuple[object, object, bool]] = []
    for _, group in df.groupby(hole_col, sort=True):
        ordered = group.sort_values([from_col, to_col], kind="stable")
        starts = ordered[from_col].to_numpy(dtype=float)
        ends = ordered[to_col].to_numpy(dtype=float)
        overlap = np.maximum.outer(starts, starts) < np.minimum.outer(ends, ends) - tol
        left, right = np.nonzero(np.triu(overlap, k=1))
        labels = ordered.index.to_numpy()
        for i, j in zip(left.tolist(), right.tolist(), strict=True):
            same = abs(starts[i] - starts[j]) <= tol and abs(ends[i] - ends[j]) <= tol
            records.append((labels[i], labels[j], same))
    return pd.DataFrame.from_records(records, columns=list(OVERLAP_COLUMNS)).astype(
        {"same_interval": bool}
    )


def find_gaps(
    df: pd.DataFrame,
    *,
    tol: float,
    hole_col: str = "hole_id",
    from_col: str = "depth_from",
    to_col: str = "depth_to",
) -> pd.DataFrame:
    """Tramos sin intervalos entre el primero y el último de cada sondaje.

    Args:
        df: intervalos; `from_col` y `to_col` en metros, numéricos y sin nulos.
        tol: largo mínimo para contar como gap (m).
        hole_col: columna con el id del sondaje.
        from_col: columna con la profundidad inicial (m).
        to_col: columna con la profundidad final (m).

    Returns:
        Columnas `hole_id`, `gap_from`, `gap_to` (m), ordenadas por sondaje y profundidad.
    """
    records: list[tuple[str, float, float]] = []
    for hole, group in df.groupby(hole_col, sort=True):
        ordered = group.sort_values([from_col, to_col], kind="stable")
        starts = ordered[from_col].to_numpy(dtype=float)
        deepest_before = np.maximum.accumulate(ordered[to_col].to_numpy(dtype=float))[:-1]
        for start, previous_end in zip(starts[1:].tolist(), deepest_before.tolist(), strict=True):
            if start > previous_end + tol:
                records.append((str(hole), previous_end, start))
    return pd.DataFrame.from_records(records, columns=list(GAP_COLUMNS)).astype(
        {"hole_id": "str", "gap_from": float, "gap_to": float}
    )
