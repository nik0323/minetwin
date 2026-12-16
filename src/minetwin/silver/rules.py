"""Reglas de calidad bronze → silver como funciones puras (auditoría §2.3, Q1–Q15).

Las reglas de rechazo (`check_*`) devuelven una serie alineada con el índice de entrada: `None`
si la fila cumple y, si no, un texto que explica el motivo (va a la columna `detail` de la
cuarentena). Las reglas de marcado (`flag_*`) devuelven una serie booleana. Q1–Q3 ya se aplican en
bronze (`minetwin.io.readers`); Q10 y Q14 son de la tarea 1.4.
"""

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd

from minetwin.drillholes.intervals import find_overlaps

_HOLE_ID = re.compile(r"^(?P<yy>\d{2})(?P<type>Q[A-Z]+)-\d+$")


def _details(
    index: "pd.Index[Any]", mask: "pd.Series[bool]", messages: Iterable[str]
) -> "pd.Series[str]":
    """Serie de detalles: `messages` (en orden) donde `mask` es verdadero, `None` en el resto."""
    values = np.full(len(index), None, dtype=object)
    values[mask.to_numpy(dtype=bool)] = list(messages)
    return pd.Series(values, index=index, dtype=object)


def _none(index: "pd.Index[Any]") -> "pd.Series[str]":
    return pd.Series(np.full(len(index), None, dtype=object), index=index, dtype=object)


def join_details(index: "pd.Index[Any]", parts: Sequence["pd.Series[str]"]) -> "pd.Series[str]":
    """Une varias series de detalles fila a fila con `"; "`, ignorando los nulos.

    Args:
        index: índice de la tabla.
        parts: series de detalles alineadas con `index`.

    Returns:
        Detalle combinado (`None` si ninguna parte tiene texto en esa fila).
    """
    columns = [p.to_numpy(dtype=object) for p in parts]
    joined = [
        "; ".join(v for v in row if isinstance(v, str)) or None
        for row in zip(*columns, strict=True)
    ]
    return pd.Series(joined if parts else [None] * len(index), index=index, dtype=object)


def parse_numeric(values: "pd.Series[str]") -> tuple["pd.Series[float]", "pd.Series[bool]"]:
    """Convierte texto a número.

    Args:
        values: celdas de texto (nulo = sin dato).

    Returns:
        Valores como `float64` (NaN si el texto falta o no es un número finito) y una máscara de
        celdas con texto que no se pudo interpretar.
    """
    numbers = pd.to_numeric(values, errors="coerce").astype(float)
    numbers = numbers.where(np.isfinite(numbers))
    invalid = values.notna() & numbers.isna()
    return numbers, invalid.astype(bool)


def check_numeric(df: pd.DataFrame, columns: Mapping[str, bool]) -> "pd.Series[str]":
    """Rechaza filas con texto no numérico o con un valor obligatorio faltante.

    Args:
        df: tabla con las columnas de texto de bronze.
        columns: columna → `True` si es obligatoria.

    Returns:
        Detalle por fila (`None` si cumple).
    """
    parts = []
    for column, required in columns.items():
        raw = df[column]
        _, invalid = parse_numeric(raw)
        parts.append(
            _details(
                df.index, invalid, (f"{column}: valor no numérico {v!r}" for v in raw[invalid])
            )
        )
        if required:
            missing = raw.isna()
            parts.append(
                _details(df.index, missing, [f"{column}: falta (obligatorio)"] * int(missing.sum()))
            )
    return join_details(df.index, parts)


def check_required(df: pd.DataFrame, columns: Sequence[str]) -> "pd.Series[str]":
    """Rechaza filas con un valor de texto obligatorio faltante.

    Args:
        df: tabla.
        columns: columnas obligatorias.

    Returns:
        Detalle por fila (`None` si cumple).
    """
    parts = []
    for column in columns:
        missing = df[column].isna()
        parts.append(
            _details(df.index, missing, [f"{column}: falta (obligatorio)"] * int(missing.sum()))
        )
    return join_details(df.index, parts)


def check_exact_duplicates(df: pd.DataFrame, columns: Sequence[str]) -> "pd.Series[str]":
    """Q8: rechaza las copias idénticas de una fila anterior (se conserva la primera).

    Args:
        df: tabla con la columna `source_row` (línea en el archivo de origen).
        columns: columnas que definen la igualdad.

    Returns:
        Detalle por fila (`None` en la primera aparición y en las filas únicas).
    """
    repeated = df.duplicated(list(columns), keep="first")
    first_row = df.groupby(list(columns), dropna=False, sort=False)["source_row"].transform("first")
    messages = (f"duplicado idéntico de la fila {r} del archivo" for r in first_row[repeated])
    return _details(df.index, repeated, messages)


def check_duplicate_key(df: pd.DataFrame, key: Sequence[str]) -> "pd.Series[str]":
    """Rechaza todas las filas cuya clave se repite (no se puede elegir una sin más información).

    Args:
        df: tabla.
        key: columnas de la clave primaria.

    Returns:
        Detalle por fila (`None` si la clave es única).
    """
    repeated = df.duplicated(list(key), keep=False)
    values = zip(*(df.loc[repeated, c].tolist() for c in key), strict=True)
    return _details(
        df.index, repeated, (f"clave duplicada ({', '.join(key)}) = {v!r}" for v in values)
    )


def check_in_set(
    df: pd.DataFrame, column: str, allowed: Collection[str], message: str
) -> "pd.Series[str]":
    """Rechaza filas cuyo valor no pertenece a un conjunto (Q9, claves foráneas).

    Args:
        df: tabla.
        column: columna a revisar.
        allowed: valores aceptados.
        message: detalle para las filas rechazadas.

    Returns:
        Detalle por fila (`None` si el valor pertenece al conjunto).
    """
    outside = ~df[column].isin(list(allowed))
    return _details(df.index, outside, [message] * int(outside.sum()))


def check_positive_length(df: pd.DataFrame) -> "pd.Series[str]":
    """Q5: rechaza intervalos con `depth_to ≤ depth_from` (m).

    Args:
        df: tabla con `depth_from` y `depth_to` numéricos (m).

    Returns:
        Detalle por fila (`None` si el largo es positivo).
    """
    bad = df["depth_to"] <= df["depth_from"]
    pairs = zip(df.loc[bad, "depth_from"].tolist(), df.loc[bad, "depth_to"].tolist(), strict=True)
    return _details(df.index, bad, (f"depth_to ({t}) ≤ depth_from ({f})" for f, t in pairs))


def check_length_matches(df: pd.DataFrame, *, tol: float) -> "pd.Series[str]":
    """Rechaza filas cuyo `length` no coincide con `depth_to − depth_from`.

    Args:
        df: tabla con `depth_from`, `depth_to` y `length` numéricos (m).
        tol: diferencia máxima aceptada (m).

    Returns:
        Detalle por fila (`None` si coinciden).
    """
    computed = df["depth_to"] - df["depth_from"]
    bad = (df["length"] - computed).abs() > tol + 1e-9
    pairs = zip(df.loc[bad, "length"].tolist(), computed[bad].tolist(), strict=True)
    return _details(
        df.index,
        bad,
        (f"Length ({length}) ≠ depth_to − depth_from ({round(c, 6)})" for length, c in pairs),
    )


def check_overlaps(
    df: pd.DataFrame, *, key: str, tol: float, keep_seed: int | None = None
) -> "pd.Series[str]":
    """Q6: rechaza los intervalos que se traslapan con otro del mismo sondaje.

    Distingue el mismo intervalo repetido (típico de un duplicado de campo de QA/QC) de un
    traslape parcial; el detalle nombra las filas con que choca usando la columna `key`.

    Con `keep_seed`, de cada grupo de filas con **exactamente el mismo intervalo** (y sin
    traslapes parciales) se conserva una elegida al azar con esa semilla; las demás se rechazan.
    No se sabe cuál es la original y cuál el duplicado (decisión del usuario, 2026-12-16).

    Args:
        df: tabla con `hole_id`, `depth_from` y `depth_to` (m).
        key: columna que identifica cada fila en el detalle (p. ej. `sample_id`).
        tol: traslape mínimo para contar (m).
        keep_seed: semilla para conservar un duplicado por grupo; `None` = rechazar todos.

    Returns:
        Detalle por fila (`None` si se conserva).
    """
    same: dict[object, list[str]] = {}
    partial: dict[object, list[str]] = {}
    parent: dict[object, object] = {}

    def root(label: object) -> object:
        while parent.get(label, label) != label:
            label = parent[label]
        return label

    for left, right, is_same in find_overlaps(df, tol=tol).itertuples(index=False, name=None):
        target = same if is_same else partial
        target.setdefault(left, []).append(str(df.at[right, key]))
        target.setdefault(right, []).append(str(df.at[left, key]))
        if is_same:
            parent[root(right)] = root(left)

    kept_note: dict[object, str] = {}
    keepers: set[object] = set()
    if keep_seed is not None:
        groups: dict[object, list[object]] = {}
        for label in same:
            groups.setdefault(root(label), []).append(label)
        rng = np.random.default_rng(keep_seed)
        for members in sorted(groups.values(), key=lambda m: sorted(str(df.at[x, key]) for x in m)):
            if any(m in partial for m in members):
                continue
            ordered = sorted(members, key=lambda x: str(df.at[x, key]))
            chosen = ordered[int(rng.integers(len(ordered)))]
            keepers.add(chosen)
            chosen_key = str(df.at[chosen, key])
            for m in ordered:
                if m != chosen:
                    kept_note[m] = (
                        f"duplicado de campo de {chosen_key} (mismo intervalo); se conservó "
                        f"{chosen_key}, elegida al azar (semilla {keep_seed})"
                    )

    messages: list[str | None] = []
    for label in df.index:
        if label in keepers:
            messages.append(None)
            continue
        if label in kept_note:
            messages.append(kept_note[label])
            continue
        parts = []
        if label in same:
            parts.append(f"mismo intervalo que {', '.join(same[label])} (¿duplicado de campo?)")
        if label in partial:
            parts.append(f"traslape parcial con {', '.join(partial[label])}")
        messages.append("; ".join(parts) or None)
    return pd.Series(messages, index=df.index, dtype=object)


def check_range(
    df: pd.DataFrame, column: str, low: float | None, high: float | None
) -> "pd.Series[str]":
    """Rechaza valores fuera de `[low, high]` (los nulos no se revisan).

    Args:
        df: tabla.
        column: columna numérica.
        low: mínimo aceptado (inclusive) o `None` si no hay.
        high: máximo aceptado (inclusive) o `None` si no hay.

    Returns:
        Detalle por fila (`None` si está en rango o es nulo).
    """
    values = df[column].to_numpy(dtype=float)
    bad = np.zeros(len(values), dtype=bool)
    if low is not None:
        bad |= values < low
    if high is not None:
        bad |= values > high
    lo = "(−∞" if low is None else f"[{low}"
    hi = "∞)" if high is None else f"{high}]"
    mask = pd.Series(bad, index=df.index, dtype=bool)
    return _details(
        df.index, mask, (f"{column} = {v} fuera de {lo}, {hi}" for v in values[bad].tolist())
    )


def check_empty_columns(df: pd.DataFrame, columns: Sequence[str]) -> "pd.Series[str]":
    """Q15: rechaza filas con datos en columnas sin nombre (que silver descarta).

    Args:
        df: tabla.
        columns: columnas que deben estar vacías.

    Returns:
        Detalle por fila (`None` si todas están vacías).
    """
    if not columns:
        return _none(df.index)
    present = df[list(columns)].notna()
    messages: list[str | None] = []
    for label in df.index:
        found = [f"{c}={df.at[label, c]!r}" for c in columns if present.at[label, c]]
        messages.append(f"columna sin nombre con dato: {', '.join(found)}" if found else None)
    return pd.Series(messages, index=df.index, dtype=object)


def flag_constant_spacing(df: pd.DataFrame, *, min_points: int, tol: float) -> "pd.Series[bool]":
    """Q12: marca series de puntos consecutivos con el mismo vector de separación.

    Args:
        df: puntos en el orden del archivo, columnas `x`, `y`, `z` (m).
        min_points: mínimo de puntos consecutivos de la serie (≥ 3).
        tol: tolerancia por componente al comparar separaciones (m).

    Returns:
        `True` en los puntos que forman parte de una serie de al menos `min_points`.

    Raises:
        ValueError: si `min_points < 3`.
    """
    if min_points < 3:
        msg = f"min_points debe ser ≥ 3, se recibió {min_points}"
        raise ValueError(msg)
    flags = np.zeros(len(df), dtype=bool)
    xyz = df[["x", "y", "z"]].to_numpy(dtype=float)
    steps = np.diff(xyz, axis=0)
    moving = (np.abs(steps) > tol).any(axis=1)
    repeats = (np.abs(np.diff(steps, axis=0)) <= tol + 1e-9).all(axis=1) & moving[1:] & moving[:-1]
    k = 0
    while k < len(repeats):
        if not repeats[k]:
            k += 1
            continue
        end = k
        while end + 1 < len(repeats) and repeats[end + 1]:
            end += 1
        if end - k + 3 >= min_points:  # repeats[k..end] une los puntos k..end+2
            flags[k : end + 3] = True
        k = end + 1
    return pd.Series(flags, index=df.index, dtype=bool)


def flag_below_detection(
    au_ppb: "pd.Series[float]", detection_limit_ppb: float
) -> "pd.Series[bool]":
    """Q4: marca leyes de Au censuradas (≤ límite de detección).

    Args:
        au_ppb: ley de Au (ppb).
        detection_limit_ppb: límite de detección (ppb).

    Returns:
        `True` donde `au_ppb ≤ detection_limit_ppb`.
    """
    return pd.Series(
        au_ppb.to_numpy(dtype=float) <= detection_limit_ppb, index=au_ppb.index, dtype=bool
    )


def parse_hole_id(hole_ids: "pd.Series[str]") -> pd.DataFrame:
    """Deriva campaña y tipo de sondaje del id (`05QD-179` → 2005, `QD`).

    Args:
        hole_ids: ids de sondaje.

    Returns:
        Columnas `campaign` (`Int64`, año) y `hole_type` (texto); nulos si el id no sigue el patrón.
    """
    parts = hole_ids.str.extract(_HOLE_ID)
    campaign = (pd.to_numeric(parts["yy"], errors="coerce") + 2000).astype("Int64")
    return pd.DataFrame(
        {"campaign": campaign, "hole_type": parts["type"].astype("str")}, index=hole_ids.index
    )
