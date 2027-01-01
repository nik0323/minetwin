"""Resultados de la molienda, resumidos para su página (tarea 10.3, ADR-053)."""

from collections.abc import Mapping
from typing import Any, Final

import numpy as np
import pandas as pd

from minetwin.config import GrindingConfig
from minetwin.grinding.effect import MAIN
from minetwin.grinding.grinding_io import (
    BINS_TABLE,
    EFFECTS_TABLE,
    TRADEOFF_TABLE,
    change_size,
)
from minetwin.serving.web_store import TableKey

GRINDING_TABLES: Final[tuple[TableKey, ...]] = tuple(
    ("grinding", name) for name in (EFFECTS_TABLE, BINS_TABLE, TRADEOFF_TABLE)
)


def _targets(
    size: float,
    recovery: float,
    main: pd.Series,
    limits: tuple[float, float],
    config: GrindingConfig,
) -> list[dict[str, Any]]:
    """Qué cambia con cada tamaño, de 1 en 1 %.

    El efecto medido es proporcional al logaritmo del tamaño: el de otro paso es una regla de tres.

    Args:
        size: tamaño actual (µm).
        recovery: recuperación actual (%).
        main: fila principal de `grinding_effects`, para un tamaño `effect.finer` más fino.
        limits: tamaño mínimo y máximo (µm).
        config: `configs/grinding.yaml`.

    Returns:
        Una fila por tamaño, del más fino al más grueso; siempre está el paso que se informa.
    """
    informed = -round(100 * config.effect.finer)
    first = min(informed, int(np.ceil(100 * (limits[0] / size - 1))))
    last = int(np.floor(100 * (limits[1] / size - 1)))
    rows = []
    for step in range(first, last + 1):
        share = float(np.log1p(step / 100) / np.log(1 - config.effect.finer))
        gain = float(main["effect"]) * share
        low, high = sorted(float(main[c]) * share for c in ("low", "high"))
        new_size = size * (1 + step / 100)
        change = change_size(size, new_size, recovery, gain, config.bond)
        grade = change.pop("breakeven_au")
        rows.append(
            {
                "step": step,
                "size_um": new_size,
                "recovery_gain": gain,
                "recovery_low": low,
                "recovery_high": high,
                "breakeven_gpt": grade if np.isfinite(grade) else None,
                **change,
            }
        )
    return rows


def build_grinding_view(
    tables: Mapping[TableKey, pd.DataFrame], config: GrindingConfig
) -> dict[str, Any]:
    """Contenido de la página de molienda.

    Args:
        tables: las de `GRINDING_TABLES`.
        config: `configs/grinding.yaml`.

    Returns:
        `effects` y `lags` (puntos de recuperación al moler `finer` más fino), `bins` (recuperación
        por grupo de tamaño, en bruto y dentro de la semana), `targets` (ver `_targets`) y los
        supuestos de Bond. Los tamaños no salen de los que comparan las semanas.
    """
    effects, bins, tradeoff = (tables[key] for key in GRINDING_TABLES)
    row = tradeoff.iloc[0]
    now = effects[effects["lag_h"] == 0]
    main = effects[effects["spec"] == MAIN]
    change = ["effect", "low", "high"]

    def groups(reading: str) -> list[dict[str, float]]:
        part = bins[bins["reading"] == reading].sort_values("group")
        return [
            {"size_um": float(s), "recovery": float(r)}
            for s, r in zip(part["size"], part["recovery"], strict=True)
        ]

    same = groups(MAIN)
    size, recovery = float(row["size"]), float(row["recovery"])
    limits = (same[0]["size_um"], same[-1]["size_um"])
    return {
        "source": config.source.citation,
        "hours": int(now["n"].iloc[0]),
        "weeks": int(now["weeks"].iloc[0]),
        "finer": config.effect.finer,
        "coverage": config.effect.coverage,
        "size_um": size,
        "recovery": recovery,
        "effects": now.rename(columns={"spec": "reading"})[["reading", *change]].to_dict("records"),
        "lags": main[main["lag_h"] > 0][["lag_h", *change]].to_dict("records"),
        "bins": {"raw": groups("raw"), "main": same},
        "work_index": config.bond.work_index,
        "feed_um": config.bond.feed_um,
        "energy_usd_kwh": config.bond.energy_usd_kwh,
        "gold_usd_oz": config.bond.gold_usd_oz,
        "targets": _targets(size, recovery, main[main["lag_h"] == 0].iloc[0], limits, config),
    }
