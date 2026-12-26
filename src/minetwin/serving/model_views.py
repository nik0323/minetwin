"""Resúmenes para las páginas de rocas, estimación, recursos, mina y precio (tarea 9.7).

Reúne tablas ya calculadas, sin recalcular nada. Unidades de salida: leyes en g/t, tonelajes en t,
oro en onzas troy, dinero en USD y distancias en m.
"""

from collections.abc import Mapping, Sequence
from typing import Any, Final

import numpy as np
import pandas as pd

from minetwin.serving.queries import NotFoundError
from minetwin.serving.scene import underground
from minetwin.serving.web_store import TableKey

PPB_PER_GPT: Final = 1000.0
SCENARIO: Final = "sgs"
LEVEL: Final = "estimación"

ROCK_TABLES: Final[tuple[TableKey, ...]] = (
    ("domains", "domain_grade_stats"),
    ("domains", "contact_classes"),
    ("domains", "contact_profiles"),
)
VALIDATION_TABLES: Final[tuple[TableKey, ...]] = (
    ("validation", "global"),
    ("validation", "summary"),
    ("validation", "swaths"),
    ("simulation", "summary"),
)
RESOURCE_TABLES: Final[tuple[TableKey, ...]] = (
    ("resources", "summary"),
    ("geomet", "summary"),
    ("geomet", "bins"),
    ("geomet", "sensitivity"),
    ("estimation", "cells"),
    ("plan", "surface"),
)
MINE_TABLES: Final[tuple[TableKey, ...]] = (
    ("pit", "scenarios"),
    ("plan", "nested"),
    ("plan", "years"),
    ("plan", "summary"),
)
PRICE_TABLES: Final[tuple[TableKey, ...]] = (
    ("prices", "prices"),
    ("prices", "summary"),
    ("prices", "crosscheck"),
    ("prices", "sources"),
)


def _records(frame: pd.DataFrame, columns: Sequence[str]) -> list[dict[str, Any]]:
    """Filas como diccionarios; los faltantes, nulos."""
    found = frame[list(columns)].astype(object)
    return [
        {str(k): v for k, v in row.items()}
        for row in found.where(found.notna(), None).to_dict("records")
    ]


def build_rocks(tables: Mapping[TableKey, pd.DataFrame]) -> dict[str, Any]:
    """Leyes por tipo de roca y cómo cambian al cruzar un contacto.

    Args:
        tables: las de `ROCK_TABLES`.

    Returns:
        `rocks` (percentiles, g/t) y `contacts`: por par con datos suficientes, `kind` (`duro` o
        `blando`), leyes cerca y lejos (g/t) y `profile` (roca, distancia al contacto con signo en
        m, ley y metros).
    """
    stats, classes, profiles = (tables[key] for key in ROCK_TABLES)
    known = classes[(classes["level"] == LEVEL) & classes["kind"].isin(["duro", "blando"])]
    contacts = _records(
        known.sort_values("n_contacts", ascending=False),
        [
            *("pair", "domain_a", "domain_b", "n_contacts", "kind"),
            *("near_a_gpt", "near_b_gpt", "far_a_gpt", "far_b_gpt"),
        ],
    )
    mine = profiles[profiles["level"] == LEVEL].sort_values("distance_m")
    for contact in contacts:
        contact["profile"] = _records(
            mine[mine["pair"] == contact["pair"]], ["domain", "distance_m", "au_gpt", "metres"]
        )
    columns = ["domain", "n", "metres", "mean_gpt", "cv"]
    percentiles = ["p10_gpt", "p25_gpt", "p50_gpt", "p75_gpt", "p90_gpt", "max_gpt"]
    return {
        "rocks": _records(stats[stats["level"] == LEVEL], [*columns, *percentiles]),
        "contacts": contacts,
    }


def build_validation(tables: Mapping[TableKey, pd.DataFrame]) -> dict[str, Any]:
    """Comprobaciones del kriging y de la simulación.

    Args:
        tables: las de `VALIDATION_TABLES`.

    Returns:
        `bias` (kriging frente al vecino más cercano, fracción, con su rango por muestreo), `skill`
        (parte del error cuadrático que se evita frente a usar la media), `swaths` (ley media por
        franja, g/t) y `simulation` (control en escala normal).
    """
    whole, crossval, swaths, simulation = (tables[key] for key in VALIDATION_TABLES)
    grades = ["ok_mean", "nn_mean", "composite_mean"]
    bands = swaths.assign(**{c: swaths[c] / PPB_PER_GPT for c in grades})
    levels = ["ok_mean", "nn_mean"]
    bias = whole.assign(**{c: whole[c] / PPB_PER_GPT for c in levels})
    return {
        "bias": _records(
            bias, ["domain", *levels, "difference", "difference_low", "difference_high"]
        ),
        "skill": _records(crossval, ["domain", "scheme", "n", "skill"]),
        "swaths": _records(bands, ["domain", "axis", "band_center", "blocks", *grades]),
        "simulation": _records(
            simulation, ["domain", "realizations", "ns_mean", "ns_variance", "variogram_error"]
        ),
    }


def _share_in_the_air(cells: pd.DataFrame, surface: pd.DataFrame, cutoff_gpt: float) -> float:
    """Parte del oro contado que queda sobre el terreno interpolado (0-1).

    Args:
        cells: `estimation/cells`; ley de kriging en g/t y bloques estimados por celda.
        surface: `plan/surface`; terreno en m.
        cutoff_gpt: ley de corte (g/t).

    Returns:
        Fracción de ley por bloques de las celdas clasificadas sobre el corte. No pesa por
        densidad: es una medida aproximada, no un recurso.
    """
    nodes = surface.sort_values(["ix", "iy"])
    grid = int(nodes["ix"].max()) + 1, int(nodes["iy"].max()) + 1
    counted = cells[(cells["category"] != "Sin clasificar") & (cells["ok"] >= cutoff_gpt)]
    metal = (counted["ok"] * counted["blocks"]).to_numpy(np.float64)
    below = underground(counted, nodes[["x", "y", "terrain_m"]].to_numpy(np.float64), grid)
    return float(metal[~below].sum() / metal.sum()) if len(metal) else 0.0


def build_resources(tables: Mapping[TableKey, pd.DataFrame], cutoff_gpt: float) -> dict[str, Any]:
    """Tonelaje, ley y onzas según la ley de corte, y qué hace el arsénico.

    Args:
        tables: las de `RESOURCE_TABLES`.
        cutoff_gpt: ley de corte del proyecto (g/t).

    Returns:
        `cutoff_gpt`, `above_terrain` (parte del oro que queda sobre el terreno, 0-1), `curve` (por
        roca y ley de corte, material clasificado), `categories` (por ley de corte), `arsenic`
        (onzas por tramo de As, ppm), `recovery` (onzas recuperables por ley de corte) y `slopes`
        (onzas recuperables si la curva de recuperación fuera otra). Estas tres usan el kriging: el
        As solo se estimó así.
    """
    summary, metal, bins, slopes, cells, surface = (tables[key] for key in RESOURCE_TABLES)
    values = [
        f"{name}_{case}"
        for name in ("tonnes", "grade_gpt", "ounces")
        for case in ("p10", "p50", "p90", "ok")
    ]
    whole = metal[metal["domain"] == "TOTAL"]
    total = bins[bins["domain"] == "TOTAL"]
    return {
        "cutoff_gpt": cutoff_gpt,
        "above_terrain": _share_in_the_air(cells, surface, cutoff_gpt),
        "curve": _records(
            summary[summary["category"] == "Clasificado"], ["domain", "cutoff_gpt", *values]
        ),
        "categories": _records(
            summary[
                (summary["domain"] == "TOTAL")
                & summary["category"].isin(["Medido", "Indicado", "Inferido"])
            ],
            ["category", "cutoff_gpt", "tonnes_p50", "ounces_p50"],
        ),
        "arsenic": _records(
            total.assign(as_to_ppm=total["as_to_ppm"].where(total["as_to_ppm"] < 1e9)),
            ["as_from_ppm", "as_to_ppm", "ounces", "recovered_ounces"],
        ),
        "recovery": _records(whole, ["cutoff_gpt", "recovered_ounces_ok", "recovery_ok"]),
        "slopes": _records(slopes, ["slope_per_decade", "current", "recovered_ounces_ok"]),
    }


def build_mine(tables: Mapping[TableKey, pd.DataFrame]) -> dict[str, Any]:
    """Rajos anidados, producción por año y los cuatro escenarios.

    Args:
        tables: las de `MINE_TABLES`.

    Returns:
        `nested` (por factor del precio; `phase` distinto de cero si el plan lo usa), `years` y
        `scenarios` (rajo óptimo sin descontar y plan elegido; `npv_grade_p50_usd` es el VAN central
        del mismo plan con las leyes simuladas y el precio fijo, y `negative_share` incluye ley y
        precio).
    """
    pits, nested, years, plans = (tables[key] for key in MINE_TABLES)
    money = ["npv_usd", "irr", "negative_share", "npv_grade_p50_usd"]
    plan = plans[["scenario", "ore_t", "recovered_ounces", *money]]
    joined = pits[["scenario", "total_t", "ore_t", "value_usd", "max_depth_m"]].merge(
        plan, on="scenario", suffixes=("_pit", "_plan"), validate="1:1"
    )
    return {
        "nested": _records(
            nested[nested["scenario"] == SCENARIO].sort_values("revenue_factor"),
            [
                *("revenue_factor", "price_usd_oz", "total_t", "ore_t", "strip_ratio"),
                *("recovered_ounces", "value_usd", "npv_plan_usd", "phase"),
            ],
        ),
        "years": _records(
            years[years["scenario"] == SCENARIO].sort_values("year"),
            [
                *("year", "stage", "rock_t", "ore_t", "au_gpt", "recovered_ounces"),
                *("recovered_ounces_p10", "recovered_ounces_p90"),
            ],
        ),
        "scenarios": _records(joined, list(joined.columns)),
    }


def build_prices(tables: Mapping[TableKey, pd.DataFrame], base_usd_oz: float) -> dict[str, Any]:
    """Serie del precio del oro y su contraste con otra fuente.

    Args:
        tables: las de `PRICE_TABLES`.
        base_usd_oz: precio con que se evalúa el proyecto (USD/oz).

    Returns:
        `base_usd_oz`, `months` (mes y precio, USD/oz nominales), `means` (último mes y promedios),
        `check` (primer y último mes comparados, cuántos son, y diferencia relativa mediana y máxima
        en valor absoluto, con el mes de la máxima) y `sources`.
    """
    prices, summary, crosscheck, sources = (tables[key] for key in PRICE_TABLES)
    gold = prices.dropna(subset=["gold_usd_oz"])
    means = summary[summary["metal"] == "gold"].set_index("statistic")["value_usd_oz"]
    both = crosscheck[crosscheck["metal"] == "gold"].dropna(subset=["relative_difference"])
    if both.empty:
        raise NotFoundError("no hay meses comparados entre las dos fuentes del precio del oro")
    apart = both["relative_difference"].abs()
    return {
        "base_usd_oz": base_usd_oz,
        "months": [
            (month, float(price))
            for month, price in zip(
                gold["month"].dt.strftime("%Y-%m"), gold["gold_usd_oz"], strict=True
            )
        ],
        "means": {str(k): float(v) for k, v in means.items()},
        "check": {
            "months": len(apart),
            "first": both["month"].min().strftime("%Y-%m"),
            "last": both["month"].max().strftime("%Y-%m"),
            "worst_month": both["month"].iloc[int(apart.to_numpy().argmax())].strftime("%Y-%m"),
            "median": float(apart.median()),
            "worst": float(apart.max()),
        },
        "sources": _records(
            sources[~sources["name"].str.contains("silver")],
            ["name", "role", "citation", "url"],
        ),
    }
