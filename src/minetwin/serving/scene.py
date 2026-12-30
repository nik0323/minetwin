"""Escena 3D de la portada: lo que se dibuja y las cifras que se cuentan (tarea 9.2, ADR-045).

Sale de las mismas tablas que usa la web (`web_table`), sin calcular nada nuevo. Cada capa es un
arreglo binario que el navegador pasa directo a la tarjeta gráfica: números de 32 bits, por filas,
en metros desde `Scene.origin`. Con coordenadas completas, 32 bits dejan errores de decímetros.
"""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.serving.queries import NotFoundError
from minetwin.serving.web_store import TableKey

type Span = tuple[float, float]

SCENARIO: Final = "sgs"
TABLES: Final[tuple[TableKey, ...]] = (
    ("viewer", "segments"),
    ("viewer", "collars"),
    ("solids", "vertices"),
    ("solids", "faces"),
    ("estimation", "cells"),
    ("estimation", "composites"),
    ("plan", "surface"),
    ("plan", "surface_years"),
    ("plan", "summary"),
    ("domains", "domain_grade_stats"),
    ("resources", "summary"),
)
"""Conjunto y tabla de la web de donde sale la escena."""
_PLAN_FACTS: Final = ("ore_t", "au_gpt", "strip_ratio", "operating_years")


@dataclass(frozen=True)
class Layer:
    """Una capa binaria.

    Attributes:
        rows: filas.
        version: huella del contenido.
        content: valores en orden de filas, little-endian: `float32`, o `uint32` en las caras.
    """

    rows: int
    version: str
    content: bytes


@dataclass(frozen=True)
class Scene:
    """Escena completa.

    Attributes:
        origin: este, norte y cota que valen cero en las capas (m, msnm).
        bounds: extensión en cada eje, desde `origin` (m).
        grid: nodos de la superficie en este y en norte.
        solids: dominios con sólido.
        domains: dominios del modelo; su posición es el código que lleva la capa `model`.
        layers: `segments` (inicio, fin, Au en g/t; −1 sin ensayo), `cells` (centro, Au), `surface`
            (este, norte, terreno, rajo), `pit_years` (cota de cada nodo de `surface` al final de
            cada año de `facts["pit_years"]`), `model` (todas las celdas estimadas: centro, código
            del dominio, Au del kriging, P10, P50 y P90 de la simulación en g/t, probabilidad de
            superar la ley de corte y 1 si está clasificada), y `solid_<dominio>` con su
            `solid_<dominio>_faces`.
        facts: cifras del recorrido.
    """

    origin: tuple[float, float, float]
    bounds: tuple[Span, Span, Span]
    grid: tuple[int, int]
    solids: tuple[str, ...]
    domains: tuple[str, ...]
    layers: Mapping[str, Layer]
    facts: Mapping[str, Any]


def _layer(values: NDArray[Any], dtype: str = "<f4") -> Layer:
    content = np.ascontiguousarray(values, dtype=dtype).tobytes()
    return Layer(len(values), hashlib.sha256(content).hexdigest()[:16], content)


def _span(low: float, high: float) -> Span:
    return float(low), float(high)


def underground(
    cells: pd.DataFrame, heights: NDArray[np.float64], grid: tuple[int, int]
) -> NDArray[np.bool_]:
    """Qué celdas tienen su centro bajo el terreno.

    Args:
        cells: `estimation/cells`.
        heights: este, norte y terreno de cada nodo, ordenados por columna y fila (m).
        grid: nodos en este y en norte.

    Returns:
        Una marca por celda; las que caen fuera de la superficie se comparan con su borde.
    """
    low, high = heights[0, :2], heights[-1, :2]
    steps = (high - low) / np.maximum(np.array(grid) - 1, 1)
    node = np.rint((cells[["x", "y"]].to_numpy(np.float64) - low) / steps).astype(np.int64)
    ix, iy = np.clip(node[:, 0], 0, grid[0] - 1), np.clip(node[:, 1], 0, grid[1] - 1)
    terrain = heights[ix * grid[1] + iy, 2]
    below: NDArray[np.bool_] = cells["z"].to_numpy(np.float64) <= terrain
    return below


def build_scene(tables: Mapping[TableKey, pd.DataFrame], cutoff_gpt: float) -> Scene:
    """Arma la escena.

    Args:
        tables: las de `TABLES`.
        cutoff_gpt: ley desde la que se dibuja una celda y se cuentan los recursos (g/t Au).

    Los sondajes sin compósitos no entraron a la estimación (coordenadas sospechosas, ADR-033): se
    cuentan, pero no se dibujan. Tampoco las celdas sin clasificar o sobre el terreno, que no están
    en los recursos o no se podrían sacar.

    Returns:
        Capas y cifras.

    Raises:
        ValueError: si la superficie no es una grilla completa.
        NotFoundError: si no hay recursos con esa ley de corte o falta el plan.
    """
    surface = tables[("plan", "surface")].sort_values(["ix", "iy"])
    grid = int(surface["ix"].max()) + 1, int(surface["iy"].max()) + 1
    if len(surface) != grid[0] * grid[1]:
        raise ValueError("la superficie del rajo no es una grilla completa")
    x, y = (_span(surface[c].min(), surface[c].max()) for c in ("x", "y"))
    origin = (
        float(round(sum(x) / 2, -2)),
        float(round(sum(y) / 2, -2)),
        float(round(surface["terrain_m"].median(), -2)),
    )

    collars, segments = tables[("viewer", "collars")], tables[("viewer", "segments")]
    used = collars["hole_id"].isin(tables[("estimation", "composites")]["hole_id"])
    near = used & collars["x_m"].between(*x) & collars["y_m"].between(*y)
    segments = segments[segments["hole_id"].isin(collars.loc[near, "hole_id"])]
    ends = segments[["x0", "y0", "z0", "x1", "y1", "z1"]].to_numpy(np.float64)
    below = segments["au_below_dl"].fillna(False).to_numpy(np.bool_)
    grade = np.where(below, 0.0, segments["au_gpt"].fillna(-1.0).to_numpy(np.float64))

    heights = surface[["x", "y", "terrain_m", "sgs_m"]].to_numpy(np.float64)
    whole = tables[("estimation", "cells")]
    domains = tuple(sorted(str(d) for d in whole["domain"].unique()))
    # Lo que queda sobre el terreno es aire: no se dibuja en ninguna capa.
    model = whole[underground(whole, heights, grid)]
    cells = model[model["category"] != "Sin clasificar"].query("ok >= @cutoff_gpt")
    codes = model["domain"].astype(str).map({d: i for i, d in enumerate(domains)})
    values = ["ok", "sgs_p10", "sgs_p50", "sgs_p90", "sgs_prob"]
    layers = {
        "segments": _layer(np.column_stack([ends - np.tile(origin, 2), grade])),
        "cells": _layer(
            np.column_stack([cells[["x", "y", "z"]].to_numpy(np.float64) - origin, cells["ok"]])
        ),
        "model": _layer(
            np.column_stack(
                [
                    model[["x", "y", "z"]].to_numpy(np.float64) - origin,
                    codes.to_numpy(np.float64),
                    model[values].to_numpy(np.float64),
                    model["category"] != "Sin clasificar",
                ]
            )
        ),
        "surface": _layer(heights - np.array([*origin, origin[2]])),
    }
    floors = tables[("plan", "surface_years")].pivot(
        index=["ix", "iy"], columns="year", values="floor_m"
    )
    nodes = pd.MultiIndex.from_frame(surface[["ix", "iy"]])
    by_year = floors.reindex(nodes).to_numpy(np.float64)
    # Lo que no se excava queda en el terreno.
    by_year = np.where(np.isnan(by_year), heights[:, [2]], by_year)
    layers["pit_years"] = _layer(by_year - origin[2])
    vertices, faces = tables[("solids", "vertices")], tables[("solids", "faces")]
    solids = tuple(str(d) for d in faces["domain"].unique())
    drawn = [heights[:, [0, 1, 2]], heights[:, [0, 1, 3]], ends[:, :3], ends[:, 3:]]
    for domain in solids:
        points = vertices.loc[vertices["domain"] == domain, ["x", "y", "z"]].to_numpy(np.float64)
        drawn.append(points)
        corners = faces.loc[faces["domain"] == domain, ["a", "b", "c"]].to_numpy()
        layers[f"solid_{domain}"] = _layer(points - origin)
        layers[f"solid_{domain}_faces"] = _layer(corners, "<u4")

    everything = np.concatenate(drawn) - origin
    lows, highs = everything.min(axis=0), everything.max(axis=0)
    bounds = _span(lows[0], highs[0]), _span(lows[1], highs[1]), _span(lows[2], highs[2])

    stats = tables[("domains", "domain_grade_stats")].query("level == 'estimación'")
    resources = tables[("resources", "summary")]
    overall = resources[
        (resources["domain"] == "TOTAL") & ((resources["cutoff_gpt"] - cutoff_gpt).abs() < 1e-9)
    ].drop_duplicates("category")
    totals = overall[overall["category"] == "Clasificado"]
    inferred = float(overall.loc[overall["category"] == "Inferido", "ounces_p50"].sum())
    plans = tables[("plan", "summary")].query("scenario == @SCENARIO")
    if totals.empty or plans.empty:
        raise NotFoundError(f"no hay recursos sobre {cutoff_gpt:g} g/t o falta el plan {SCENARIO}")
    total, plan = totals.iloc[0], plans.iloc[0]
    facts = {
        "holes": len(collars),
        "holes_used": int(used.sum()),
        "holes_shown": int(near.sum()),
        "metres": float(collars["max_depth_m"].sum()),
        "grade_gpt": {
            str(d): float(g)
            for d, g in zip(stats["estimation_domain"], stats["mean_gpt"], strict=True)
        },
        "cutoff_gpt": cutoff_gpt,
        "ounces": {p: float(total[f"ounces_{p}"]) for p in ("p10", "p50", "p90")},
        "inferred_share": inferred / float(total["ounces_p50"]),
        "plan": {name: float(plan[name]) for name in _PLAN_FACTS},
        "pit_years": [int(year) for year in floors.columns],
    }
    return Scene(origin, bounds, grid, solids, domains, layers, facts)
