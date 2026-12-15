"""Relaciones entre intervalos de un mismo sondaje: traslapes (Q6), gaps (Q7) y merge (M1).

Un intervalo es `[depth_from, depth_to)` en metros a lo largo del sondaje. Dos intervalos se
traslapan si `max(from) < min(to) − tol`; hay un gap cuando un intervalo empieza más de `tol`
después del final más profundo de los anteriores. `merge_intervals` combina dos tablas de
intervalos (p. ej. ensayos y litología) dividiendo en cada contacto.
"""

from collections.abc import Sequence

import numpy as np
import pandas as pd

OVERLAP_COLUMNS = ("left", "right", "same_interval")
GAP_COLUMNS = ("hole_id", "gap_from", "gap_to")
MERGE_KEY_COLUMNS = ("hole_id", "depth_from", "depth_to", "length")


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


def _snap_edges(edges: "np.ndarray[tuple[int], np.dtype[np.float64]]", tol: float) -> list[float]:
    """Bordes únicos ordenados, descartando los que quedan a ≤ `tol` del anterior conservado."""
    kept: list[float] = []
    for edge in np.unique(edges).tolist():
        if not kept or edge - kept[-1] > tol:
            kept.append(edge)
    return kept


def _covering(
    table: pd.DataFrame, mids: "np.ndarray[tuple[int], np.dtype[np.float64]]"
) -> list[int]:
    """Posición (en `table`) del intervalo que contiene cada punto medio, o −1 si ninguno."""
    if table.empty:
        return [-1] * len(mids)
    ordered = table.sort_values("depth_from", kind="stable")
    starts = ordered["depth_from"].to_numpy(dtype=float)
    ends = ordered["depth_to"].to_numpy(dtype=float)
    positions = ordered["_position"].to_numpy()
    idx = np.searchsorted(starts, mids, side="right") - 1
    inside = (idx >= 0) & (mids < ends[np.clip(idx, 0, None)])
    covering: list[int] = np.where(inside, positions[np.clip(idx, 0, None)], -1).tolist()
    return covering


def merge_intervals(
    left: pd.DataFrame,
    left_values: Sequence[str],
    right: pd.DataFrame,
    right_values: Sequence[str],
    *,
    tol: float,
) -> pd.DataFrame:
    """Une dos tablas de intervalos dividiendo en cada contacto (PLAN §6 M1).

    Por sondaje, los bordes de ambas tablas definen segmentos; cada segmento hereda los valores
    del intervalo de cada tabla que lo contiene (nulos si ninguno). Los tramos que ninguna tabla
    cubre no generan segmentos. Cada tabla no debe tener traslapes internos (silver lo garantiza).

    Args:
        left: intervalos con `hole_id`, `depth_from`, `depth_to` (m) y las columnas `left_values`.
        left_values: columnas de `left` que se copian a cada segmento.
        right: idem para la segunda tabla.
        right_values: columnas de `right` que se copian a cada segmento.
        tol: los bordes a ≤ `tol` (m) de otro se fusionan, para no crear segmentos espurios.

    Returns:
        Columnas `hole_id`, `depth_from`, `depth_to`, `length` (m), `left_values` y
        `right_values`, ordenadas por sondaje y profundidad. Los tipos de las columnas copiadas
        se conservan (las booleanas pasan a `object` si quedan nulos).

    Raises:
        ValueError: si una columna de valores choca con las columnas de la clave o entre tablas.
    """
    clash = sorted(
        (set(left_values) | set(right_values)) & set(MERGE_KEY_COLUMNS)
        | set(left_values) & set(right_values)
    )
    if clash:
        msg = f"columnas de valores repetidas o reservadas: {clash}"
        raise ValueError(msg)
    a = left.reset_index(drop=True).assign(_position=lambda d: np.arange(len(d)))
    b = right.reset_index(drop=True).assign(_position=lambda d: np.arange(len(d)))
    holes = sorted(set(a["hole_id"].tolist()) | set(b["hole_id"].tolist()))
    a_groups = {h: g for h, g in a.groupby("hole_id", sort=False)}
    b_groups = {h: g for h, g in b.groupby("hole_id", sort=False)}
    empty_a, empty_b = a.iloc[0:0], b.iloc[0:0]

    hole_col: list[str] = []
    starts: list[float] = []
    ends: list[float] = []
    a_idx: list[int] = []
    b_idx: list[int] = []
    for hole in holes:
        ga, gb = a_groups.get(hole, empty_a), b_groups.get(hole, empty_b)
        edges = np.concatenate(
            [ga["depth_from"], ga["depth_to"], gb["depth_from"], gb["depth_to"]]
        ).astype(float)
        snapped = _snap_edges(edges, tol)
        seg_from = np.array(snapped[:-1], dtype=float)
        seg_to = np.array(snapped[1:], dtype=float)
        mids = (seg_from + seg_to) / 2.0
        in_a, in_b = _covering(ga, mids), _covering(gb, mids)
        for f, t, ia, ib in zip(seg_from.tolist(), seg_to.tolist(), in_a, in_b, strict=True):
            if ia >= 0 or ib >= 0:
                hole_col.append(str(hole))
                starts.append(f)
                ends.append(t)
                a_idx.append(ia)
                b_idx.append(ib)

    out = pd.DataFrame(
        {
            "hole_id": pd.Series(hole_col, dtype="str"),
            "depth_from": pd.Series(starts, dtype=float),
            "depth_to": pd.Series(ends, dtype=float),
        }
    )
    out["length"] = out["depth_to"] - out["depth_from"]
    for table, idx, columns in ((a, a_idx, left_values), (b, b_idx, right_values)):
        positions = pd.Index(idx, dtype="int64")
        for column in columns:
            # −1 no existe en el índice → nulo; reindex conserva el tipo de la columna.
            out[column] = table[column].reindex(positions).set_axis(out.index)
    return out
