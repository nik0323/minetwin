"""Desurvey de sondajes por curvatura mínima (tarea 2.1; PLAN §6 M1).

Convenciones (PLAN §3.3): X = Este, Y = Norte, Z = elevación (m, msnm); azimut 0–360° horario
desde el Norte; dip en grados, **negativo hacia abajo**. Las profundidades son largos medidos a
lo largo del sondaje (m).

Entre dos estaciones con direcciones unitarias t₁, t₂ y largo ΔL, la curvatura mínima supone un
arco circular:

    β = arccos(t₁ · t₂)              (ángulo de dogleg, rad)
    RF = (2 / β) · tan(β / 2)        (factor de razón; RF → 1 cuando β → 0)
    Δp = (ΔL / 2) · (t₁ + t₂) · RF

Es exacta para un arco circular y validada contra un ejemplo publicado (tests).
"""

from collections.abc import Sequence

import numpy as np
import numpy.typing as npt
import pandas as pd

FloatArray = npt.NDArray[np.float64]

TRACE_COLUMNS: tuple[str, ...] = ("hole_id", "depth", "x", "y", "z", "azimuth", "dip")
_STATION_COLUMNS: tuple[str, ...] = ("depth", "x", "y", "z", "azimuth", "dip")
_ANTIPARALLEL_COS = -1.0 + 1e-9


def direction_vectors(azimuth_deg: FloatArray, dip_deg: FloatArray) -> FloatArray:
    """Vectores unitarios de dirección (Este, Norte, Arriba).

    Args:
        azimuth_deg: azimut (grados, 0–360 horario desde el N).
        dip_deg: dip (grados, negativo hacia abajo).

    Returns:
        Arreglo `(n, 3)` con las componentes Este, Norte y Arriba.
    """
    az = np.radians(np.asarray(azimuth_deg, dtype=float))
    dip = np.radians(np.asarray(dip_deg, dtype=float))
    horizontal = np.cos(dip)
    return np.column_stack([horizontal * np.sin(az), horizontal * np.cos(az), np.sin(dip)])


def _angles(vectors: FloatArray) -> tuple[FloatArray, FloatArray]:
    """Azimut y dip (grados) de vectores unitarios (Este, Norte, Arriba)."""
    east, north, up = vectors[:, 0], vectors[:, 1], vectors[:, 2]
    azimuth = np.degrees(np.arctan2(east, north)) % 360.0
    dip = np.degrees(np.arcsin(np.clip(up, -1.0, 1.0)))
    return azimuth, dip


def ratio_factor(dogleg_rad: FloatArray) -> FloatArray:
    """Factor de razón de la curvatura mínima, RF = (2/β)·tan(β/2).

    Args:
        dogleg_rad: ángulo de dogleg β (rad, en [0, π)).

    Returns:
        RF (adimensional); para β < 1e-4 se usa la serie 1 + β²/12 (evita 0/0).
    """
    beta = np.asarray(dogleg_rad, dtype=float)
    small = beta < 1e-4
    safe = np.where(small, 1.0, beta)
    exact = (2.0 / safe) * np.tan(safe / 2.0)
    result: FloatArray = np.where(small, 1.0 + beta**2 / 12.0, exact).astype(np.float64)
    return result


def _doglegs(first: FloatArray, second: FloatArray) -> FloatArray:
    cosines = np.clip(np.einsum("ij,ij->i", first, second), -1.0, 1.0)
    if (cosines <= _ANTIPARALLEL_COS).any():
        msg = "dos estaciones consecutivas apuntan en sentidos opuestos (dogleg de 180°)"
        raise ValueError(msg)
    angles: FloatArray = np.arccos(cosines).astype(np.float64)
    return angles


def minimum_curvature_offsets(
    depths: FloatArray, azimuth_deg: FloatArray, dip_deg: FloatArray
) -> FloatArray:
    """Posiciones de las estaciones relativas a la primera, por curvatura mínima.

    Args:
        depths: profundidades medidas de las estaciones (m), crecientes.
        azimuth_deg: azimut en cada estación (grados).
        dip_deg: dip en cada estación (grados, negativo hacia abajo).

    Returns:
        Arreglo `(n, 3)` (Este, Norte, Arriba) en m; la primera fila es cero.

    Raises:
        ValueError: si dos estaciones consecutivas apuntan en sentidos opuestos.
    """
    vectors = direction_vectors(azimuth_deg, dip_deg)
    lengths = np.diff(np.asarray(depths, dtype=float))
    rf = ratio_factor(_doglegs(vectors[:-1], vectors[1:]))
    steps = (lengths * rf / 2.0)[:, None] * (vectors[:-1] + vectors[1:])
    return np.vstack([np.zeros((1, 3)), np.cumsum(steps, axis=0)])


def desurvey_hole(
    collar_xyz: Sequence[float], survey: pd.DataFrame, max_depth: float
) -> pd.DataFrame:
    """Estaciones desurveyadas de un sondaje, desde el collar hasta `max_depth`.

    Si la primera estación está bajo el collar, su orientación se prolonga hasta la profundidad
    0; si la última es menos profunda que `max_depth`, el sondaje sigue recto hasta ahí.

    Args:
        collar_xyz: coordenadas del collar (X, Y en m; Z en msnm).
        survey: estaciones con `depth` (m), `azimuth` y `dip` (grados), en cualquier orden.
        max_depth: profundidad final del sondaje (m).

    Returns:
        Columnas `depth`, `x`, `y`, `z`, `azimuth`, `dip`, ordenadas por profundidad.

    Raises:
        ValueError: si no hay estaciones o si dos consecutivas apuntan en sentidos opuestos.
    """
    if survey.empty:
        msg = "el sondaje no tiene estaciones de survey"
        raise ValueError(msg)
    ordered = survey.sort_values("depth", kind="stable")
    depths = ordered["depth"].to_numpy(dtype=float)
    azimuth = ordered["azimuth"].to_numpy(dtype=float)
    dip = ordered["dip"].to_numpy(dtype=float)
    if depths[0] > 0:
        depths, azimuth, dip = (
            np.concatenate([[0.0], depths]),
            np.concatenate([azimuth[:1], azimuth]),
            np.concatenate([dip[:1], dip]),
        )
    if max_depth > depths[-1]:
        depths, azimuth, dip = (
            np.concatenate([depths, [max_depth]]),
            np.concatenate([azimuth, azimuth[-1:]]),
            np.concatenate([dip, dip[-1:]]),
        )
    offsets = minimum_curvature_offsets(depths, azimuth, dip)
    x0, y0, z0 = (float(v) for v in collar_xyz)
    return pd.DataFrame(
        {
            "depth": depths,
            "x": x0 + offsets[:, 0],
            "y": y0 + offsets[:, 1],
            "z": z0 + offsets[:, 2],
            "azimuth": azimuth,
            "dip": dip,
        }
    )


def locate(stations: pd.DataFrame, depths: FloatArray) -> pd.DataFrame:
    """Posición y orientación a profundidades arbitrarias, sobre los arcos de curvatura mínima.

    Dentro de un tramo la dirección se interpola esféricamente (el arco circular del método),
    así que el resultado en las estaciones coincide con ellas.

    Args:
        stations: resultado de `desurvey_hole`.
        depths: profundidades medidas (m), dentro de `[0, profundidad de la última estación]`.

    Returns:
        Columnas `depth`, `x`, `y`, `z`, `azimuth`, `dip`, en el orden de `depths`.

    Raises:
        ValueError: si alguna profundidad cae fuera del sondaje.
    """
    query = np.asarray(depths, dtype=float)
    md = stations["depth"].to_numpy(dtype=float)
    if (query < md[0]).any() or (query > md[-1]).any():
        msg = f"profundidad fuera del sondaje [{md[0]}, {md[-1]}] m"
        raise ValueError(msg)
    vectors = direction_vectors(
        stations["azimuth"].to_numpy(dtype=float), stations["dip"].to_numpy(dtype=float)
    )
    xyz = stations[["x", "y", "z"]].to_numpy(dtype=float)
    segment = np.clip(np.searchsorted(md, query, side="right") - 1, 0, max(len(md) - 2, 0))
    if len(md) == 1:  # sondaje de largo cero: solo la estación
        return pd.DataFrame(
            {c: stations[c].iloc[0] for c in _STATION_COLUMNS}, index=range(len(query))
        )
    start, end = md[segment], md[segment + 1]
    t1, t2 = vectors[segment], vectors[segment + 1]
    beta = _doglegs(t1, t2)
    fraction = np.where(end > start, (query - start) / np.where(end > start, end - start, 1.0), 0.0)
    partial = fraction * beta
    # Interpolación esférica entre t1 y t2 (lineal si β ≈ 0).
    sin_beta = np.sin(beta)
    straight = beta < 1e-9
    safe = np.where(straight, 1.0, sin_beta)
    w1 = np.where(straight, 1.0 - fraction, np.sin(beta - partial) / safe)
    w2 = np.where(straight, fraction, np.sin(partial) / safe)
    direction = w1[:, None] * t1 + w2[:, None] * t2
    direction /= np.linalg.norm(direction, axis=1)[:, None]
    length = query - start
    position = xyz[segment] + (length * ratio_factor(partial) / 2.0)[:, None] * (t1 + direction)
    azimuth, dip = _angles(direction)
    return pd.DataFrame(
        {
            "depth": query,
            "x": position[:, 0],
            "y": position[:, 1],
            "z": position[:, 2],
            "azimuth": azimuth,
            "dip": dip,
        }
    )


def build_traces(collar: pd.DataFrame, survey: pd.DataFrame) -> pd.DataFrame:
    """Tabla gold `drillhole_traces`: estaciones desurveyadas de todos los sondajes.

    Args:
        collar: `hole_id`, `x`, `y`, `z` (m, msnm) y `max_depth` (m).
        survey: `hole_id`, `depth` (m), `azimuth` y `dip` (grados).

    Returns:
        Columnas `hole_id`, `depth`, `x`, `y`, `z`, `azimuth`, `dip`, ordenadas por sondaje y
        profundidad.

    Raises:
        ValueError: si un collar no tiene survey.
    """
    by_hole: dict[object, pd.DataFrame] = {k: g for k, g in survey.groupby("hole_id", sort=False)}
    missing = sorted(set(collar["hole_id"]) - set(by_hole))
    if missing:
        msg = f"collars sin survey: {missing}"
        raise ValueError(msg)
    frames = []
    ordered = collar.sort_values("hole_id")
    columns_in = [ordered[c].tolist() for c in ("hole_id", "x", "y", "z", "max_depth")]
    for hole, x, y, z, max_depth in zip(*columns_in, strict=True):
        stations = desurvey_hole((float(x), float(y), float(z)), by_hole[hole], float(max_depth))
        stations.insert(0, "hole_id", str(hole))
        frames.append(stations)
    columns = list(TRACE_COLUMNS)
    if not frames:
        return pd.DataFrame(
            {c: pd.Series(dtype="str" if c == "hole_id" else float) for c in columns}
        )
    traces = pd.concat(frames, ignore_index=True)[columns]
    return traces.astype({"hole_id": "str"})
