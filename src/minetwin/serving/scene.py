"""Escena 3D de la portada: lo que se dibuja y las cifras que se cuentan (tarea 9.2, ADR-045).

Sale de las mismas tablas que usa la web (`web_table`), sin calcular nada nuevo. Cada capa es un
arreglo binario que el navegador pasa directo a la tarjeta gráfica: números de 32 bits, por filas,
en metros desde `Scene.origin`. Con coordenadas completas, 32 bits dejan errores de decímetros.
"""

import hashlib
import io
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from sqlalchemy import Connection

from minetwin.serving.queries import NotFoundError, web_content, web_versions

type TableKey = tuple[str, str]
type Span = tuple[float, float]

SCENARIO: Final = "sgs"
TABLES: Final[tuple[TableKey, ...]] = (
    ("viewer", "segments"),
    ("viewer", "collars"),
    ("solids", "vertices"),
    ("solids", "faces"),
    ("estimation", "cells"),
    ("plan", "surface"),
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
        layers: `segments` (inicio, fin, Au en g/t; −1 sin ensayo), `cells` (centro, Au), `surface`
            (este, norte, terreno, rajo), y `solid_<dominio>` con su `solid_<dominio>_faces`.
        facts: cifras del recorrido.
    """

    origin: tuple[float, float, float]
    bounds: tuple[Span, Span, Span]
    grid: tuple[int, int]
    solids: tuple[str, ...]
    layers: Mapping[str, Layer]
    facts: Mapping[str, Any]


def _layer(values: NDArray[Any], dtype: str = "<f4") -> Layer:
    content = np.ascontiguousarray(values, dtype=dtype).tobytes()
    return Layer(len(values), hashlib.sha256(content).hexdigest()[:16], content)


def _span(low: float, high: float) -> Span:
    return float(low), float(high)


def build_scene(tables: Mapping[TableKey, pd.DataFrame], cutoff_gpt: float) -> Scene:
    """Arma la escena.

    Args:
        tables: las de `TABLES`.
        cutoff_gpt: ley desde la que se dibuja una celda y se cuentan los recursos (g/t Au).

    Returns:
        Capas y cifras.

    Raises:
        ValueError: si la superficie no es una grilla completa.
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
    near = collars["x_m"].between(*x) & collars["y_m"].between(*y)
    segments = segments[segments["hole_id"].isin(collars.loc[near, "hole_id"])]
    ends = segments[["x0", "y0", "z0", "x1", "y1", "z1"]].to_numpy(np.float64)
    below = segments["au_below_dl"].fillna(False).to_numpy(np.bool_)
    grade = np.where(below, 0.0, segments["au_gpt"].fillna(-1.0).to_numpy(np.float64))

    cells = tables[("estimation", "cells")].query("ok >= @cutoff_gpt")
    heights = surface[["x", "y", "terrain_m", "sgs_m"]].to_numpy(np.float64)
    layers = {
        "segments": _layer(np.column_stack([ends - np.tile(origin, 2), grade])),
        "cells": _layer(
            np.column_stack([cells[["x", "y", "z"]].to_numpy(np.float64) - origin, cells["ok"]])
        ),
        "surface": _layer(heights - np.array([*origin, origin[2]])),
    }
    vertices, faces = tables[("solids", "vertices")], tables[("solids", "faces")]
    solids = tuple(str(d) for d in faces["domain"].unique())
    for domain in solids:
        points = vertices.loc[vertices["domain"] == domain, ["x", "y", "z"]].to_numpy(np.float64)
        corners = faces.loc[faces["domain"] == domain, ["a", "b", "c"]].to_numpy()
        layers[f"solid_{domain}"] = _layer(points - origin)
        layers[f"solid_{domain}_faces"] = _layer(corners, "<u4")

    lows = [heights[:, 3].min(), *ends[:, [2, 5]].min(axis=0)] if len(ends) else heights[:, 3]
    z = _span(min(lows) - origin[2], heights[:, 2].max() - origin[2])
    bounds = (
        _span(x[0] - origin[0], x[1] - origin[0]),
        _span(y[0] - origin[1], y[1] - origin[1]),
        z,
    )

    stats = tables[("domains", "domain_grade_stats")].query("level == 'estimación'")
    resources = tables[("resources", "summary")]
    total = resources[
        (resources["domain"] == "TOTAL")
        & (resources["category"] == "Clasificado")
        & ((resources["cutoff_gpt"] - cutoff_gpt).abs() < 1e-9)
    ].iloc[0]
    plan = tables[("plan", "summary")].query("scenario == @SCENARIO").iloc[0]
    facts = {
        "holes": len(collars),
        "holes_shown": int(near.sum()),
        "metres": float(collars["max_depth_m"].sum()),
        "grade_gpt": {
            str(d): float(g)
            for d, g in zip(stats["estimation_domain"], stats["mean_gpt"], strict=True)
        },
        "cutoff_gpt": cutoff_gpt,
        "ounces": {p: float(total[f"ounces_{p}"]) for p in ("p10", "p50", "p90")},
        "plan": {name: float(plan[name]) for name in _PLAN_FACTS},
    }
    return Scene(origin, bounds, grid, solids, layers, facts)


class SceneStore:
    """Guarda la escena en memoria y la rehace solo si cambian sus tablas."""

    def __init__(self, cutoff_gpt: float) -> None:
        """Prepara el almacén, vacío.

        Args:
            cutoff_gpt: ver `build_scene`.
        """
        self._cutoff_gpt = cutoff_gpt
        self._lock = threading.Lock()
        self._known: tuple[Mapping[TableKey, str], Scene] | None = None

    def get(self, connection: Connection) -> Scene:
        """Escena de las tablas vigentes.

        Args:
            connection: conexión de lectura.

        Returns:
            La escena.

        Raises:
            NotFoundError: si falta alguna tabla; dice cuáles.
        """
        found = web_versions(connection)
        missing = sorted({dataset for dataset, name in TABLES if (dataset, name) not in found})
        if missing:
            raise NotFoundError(f"faltan datos para la escena: {', '.join(missing)}")
        versions = {key: found[key] for key in TABLES}
        with self._lock:
            if self._known is None or self._known[0] != versions:
                tables = {
                    key: pd.read_parquet(io.BytesIO(web_content(connection, *key).content))
                    for key in TABLES
                }
                self._known = versions, build_scene(tables, self._cutoff_gpt)
            return self._known[1]
