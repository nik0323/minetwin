"""Planta de oro sintética con una respuesta conocida (tarea 10.2)."""

import numpy as np
import pandas as pd

from minetwin.grinding.circuit import RAW_COLUMNS

TRUE_SLOPE = -5.0
"""Puntos de recuperación por unidad de ln(tamaño): moler más fino recupera más."""
ELASTICITY = 0.4
"""Engrosamiento del producto por tonelaje (% por %)."""


def circuit_hours(weeks: int = 40, seed: int = 0) -> pd.DataFrame:
    """Horas válidas: en la historia, la planta muele más grueso y a la vez recupera más.

    La deriva semanal engaña a la comparación en bruto; dentro de cada semana manda `TRUE_SLOPE`.
    """
    rng = np.random.default_rng(seed)
    n = 168 * weeks
    index = pd.date_range("2016-01-04", periods=n, freq="h", name="hour")
    drift = np.repeat(np.arange(weeks) / weeks, 168)
    log_rate = rng.normal(0, 0.05, n)
    log_size = np.log(50) + 0.4 * drift + ELASTICITY * log_rate + rng.normal(0, 0.05, n)
    feed = 8 * np.exp(rng.normal(0, 0.1, n))
    recovery = 80 + 10 * drift + TRUE_SLOPE * (log_size - np.log(50)) + rng.normal(0, 0.3, n)
    product = np.full(n, 20.0)
    share = recovery / 100
    # Cola que cierra el balance de dos productos con esa recuperación.
    tail = feed * product * (1 - share) / (product - share * feed)
    return pd.DataFrame(
        {
            "size": np.exp(log_size),
            "throughput": 500 * np.exp(log_rate),
            "solids": rng.normal(36, 1, n),
            "feed_au": feed,
            "tail_au": tail,
            "concentrate_au": product,
            "recovery": recovery,
        },
        index=index,
    )


def raw_csv(hours: pd.DataFrame) -> bytes:
    """El CSV como lo entrega la fuente, con una columna que no se usa."""
    names = {new: old for old, new in RAW_COLUMNS.items()}
    table = hours.rename(columns=names).assign(**{"final.output.recovery": 70.0})
    return table.rename_axis("date").to_csv().encode()
