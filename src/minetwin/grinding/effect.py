"""Cuánto cambia la recuperación con el tamaño de partícula (tarea 10.2, ADR-053).

La comparación en bruto mezcla épocas: la planta mejoró mientras molía más grueso. Aquí cada hora se
compara solo con las de su mismo período, y el intervalo sortea semanas completas porque las horas
vecinas se parecen.
"""

from collections.abc import Sequence
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import GrindingEffectConfig

FloatArray = NDArray[np.float64]

ALL, MONTH, WEEK, DAY = "all", "month", "week", "day"
_FREQUENCY: Final = {MONTH: "M", WEEK: "W", DAY: "D"}
CONTROLS: Final = ("log_feed_au", "log_throughput", "solids")
SPECS: Final[dict[str, tuple[str, tuple[str, ...]]]] = {
    "raw": (ALL, ()),
    "month": (MONTH, ()),
    "week": (WEEK, ()),
    "main": (WEEK, CONTROLS),
    "day": (DAY, CONTROLS),
}
"""Comparación → (período dentro del que se compara, variables que se mantienen iguales)."""
MAIN: Final = "main"
EFFECT_COLUMNS: Final = ("spec", "lag_h", "n", "weeks", "effect", "low", "high")


def _periods(index: pd.DatetimeIndex, period: str) -> NDArray[np.int64]:
    """Número del período de cada hora; uno solo si se compara todo junto."""
    if period == ALL:
        return np.zeros(len(index), dtype=np.int64)
    return np.asarray(index.to_period(_FREQUENCY[period]).astype("int64"), dtype=np.int64)


def with_logs(hours: pd.DataFrame) -> pd.DataFrame:
    """Agrega los logaritmos del tamaño, el tonelaje y la ley: sus efectos son proporcionales."""
    logs = {f"log_{c}": np.log(hours[c]) for c in ("size", "throughput", "feed_au")}
    return hours.assign(**logs)


def _centered(table: pd.DataFrame, columns: list[str], period: str) -> pd.DataFrame:
    """Diferencia de cada hora con la media de su período."""
    index = pd.DatetimeIndex(table.index)
    return table[columns] - table[columns].groupby(_periods(index, period)).transform("mean")


def within_slope(
    table: pd.DataFrame,
    target: str,
    variables: Sequence[str],
    period: str,
    draws: int,
    coverage: float,
    seed: int,
) -> tuple[float, float, float]:
    """Pendiente de la primera variable, comparando solo dentro de cada período.

    Mínimos cuadrados sobre las desviaciones respecto de la media del período (efectos fijos). El
    intervalo repite el ajuste sorteando semanas completas.

    Args:
        table: una fila por hora, con índice de tiempo.
        target: columna que se explica.
        variables: la primera es la que interesa; las otras se mantienen iguales.
        period: `ALL`, `MONTH`, `WEEK` o `DAY`.
        draws: sorteos.
        coverage: cobertura del intervalo (fracción).
        seed: semilla.

    Returns:
        Pendiente y extremos del intervalo, en unidades de `target` por unidad de la variable.

    Raises:
        ValueError: si hay menos de dos semanas.
    """
    index = pd.DatetimeIndex(table.index)
    centered = _centered(table, [target, *variables], period)
    y = centered[target].to_numpy(dtype=np.float64)
    x = centered[list(variables)].to_numpy(dtype=np.float64)
    labels, week = np.unique(_periods(index, WEEK), return_inverse=True)
    if len(labels) < 2:
        raise ValueError("se necesitan al menos dos semanas para el intervalo")
    # Sumas por semana: cada sorteo solo las vuelve a sumar.
    square = np.zeros((len(labels), x.shape[1], x.shape[1]))
    cross = np.zeros((len(labels), x.shape[1]))
    np.add.at(square, week, x[:, :, None] * x[:, None, :])
    np.add.at(cross, week, x * y[:, None])
    slope = float(np.linalg.solve(square.sum(axis=0), cross.sum(axis=0))[0])
    rng = np.random.default_rng(seed)
    drawn = np.empty(draws)
    for k in range(draws):
        pick = rng.integers(0, len(labels), len(labels))
        drawn[k] = np.linalg.solve(square[pick].sum(axis=0), cross[pick].sum(axis=0))[0]
    tail = (1 - coverage) / 2
    low, high = np.quantile(drawn, [tail, 1 - tail])
    return slope, float(low), float(high)


def same_conditions(hours: pd.DataFrame) -> pd.DataFrame:
    """Tamaño y recuperación de cada hora, como si todas las semanas fueran iguales.

    A cada hora se le quita la media de su semana y lo que explican la ley, el tonelaje y los
    sólidos, y se le suma la mediana general. La pendiente entre ambas es la de la lectura `MAIN`.

    Args:
        hours: salida de `valid_hours`.

    Returns:
        `size` (µm) y `recovery` (%), con el índice de `hours`.
    """
    table = with_logs(hours)
    period, controls = SPECS[MAIN]
    both = ["log_size", "recovery"]
    centered = _centered(table, [*both, *controls], period)
    x = centered[list(controls)].to_numpy(dtype=np.float64)
    y = centered[both].to_numpy(dtype=np.float64)
    rest = y - x @ np.linalg.lstsq(x, y, rcond=None)[0] + table[both].median().to_numpy()
    return pd.DataFrame({"size": np.exp(rest[:, 0]), "recovery": rest[:, 1]}, index=hours.index)


def lagged(table: pd.DataFrame, lag_h: int) -> pd.DataFrame:
    """Une cada hora de molienda con la recuperación de `lag_h` horas después."""
    later = table["recovery"].reindex(table.index + pd.Timedelta(hours=lag_h))
    return table.assign(recovery=later.to_numpy()).dropna(subset=["recovery"])


def size_effects(hours: pd.DataFrame, config: GrindingEffectConfig, seed: int) -> pd.DataFrame:
    """Efecto en la recuperación de moler `config.finer` más fino.

    Args:
        hours: salida de `valid_hours`.
        config: `effect` de `configs/grinding.yaml`.
        seed: semilla.

    Returns:
        `EFFECT_COLUMNS`: una fila por comparación de `SPECS` sin desfase, y una por desfase de la
        principal. `effect`, `low` y `high` en puntos de % de recuperación.
    """
    table = with_logs(hours)
    step = float(np.log(1 - config.finer))
    cases = [(name, 0) for name in SPECS] + [(MAIN, lag) for lag in config.lags_h if lag]
    rows = []
    for name, lag in cases:
        period, controls = SPECS[name]
        part = lagged(table, lag)
        slope, low, high = within_slope(
            part, "recovery", ("log_size", *controls), period, config.draws, config.coverage, seed
        )
        weeks = len(np.unique(_periods(pd.DatetimeIndex(part.index), WEEK)))
        # El paso es negativo (más fino): los extremos se dan vuelta.
        rows.append((name, lag, len(part), weeks, slope * step, high * step, low * step))
    return pd.DataFrame(rows, columns=list(EFFECT_COLUMNS))


def size_by_throughput(
    hours: pd.DataFrame, config: GrindingEffectConfig, seed: int
) -> tuple[float, float, float]:
    """Cuánto engrosa el producto al subir 1 % el tonelaje, dentro de la misma semana.

    Args:
        hours: salida de `valid_hours`.
        config: `effect` de `configs/grinding.yaml`.
        seed: semilla.

    Returns:
        Elasticidad (% por %) y extremos de su intervalo.
    """
    return within_slope(
        with_logs(hours),
        "log_size",
        ("log_throughput",),
        WEEK,
        config.draws,
        config.coverage,
        seed,
    )
