"""Variografía lista para explorar en la web: modelo, direcciones y mapas (tarea 9.3).

Reúne por dominio lo que ya calculó el pipeline sobre los normal scores. No ajusta ni recalcula
nada, salvo el centro de los compósitos, donde se dibuja el elipsoide.
"""

import json
from collections.abc import Mapping
from typing import Any, Final

import pandas as pd

from minetwin.serving.web_store import TableKey

TABLES: Final[tuple[TableKey, ...]] = (
    ("variography", "experimental"),
    ("variography", "maps"),
    ("variography", "models"),
    ("variography_views", "fan"),
    ("variography_views", "sections"),
    ("variography_views", "azimuths"),
    ("estimation", "composites"),
)
"""Conjunto y tabla de la web de donde sale."""


def _rows(frame: pd.DataFrame, columns: list[str], min_pairs: int) -> list[list[float]]:
    """Filas con pares suficientes, redondeadas a lo que se puede leer en un gráfico."""
    used = frame.loc[frame["n_pairs"] >= min_pairs, columns]
    return [[round(float(v), 4) for v in row] for row in used.itertuples(index=False)]


def build_variography_views(tables: Mapping[TableKey, pd.DataFrame]) -> list[dict[str, Any]]:
    """Variografía de cada dominio.

    Args:
        tables: las de `TABLES`.

    Returns:
        Por dominio: `n`, `variance`, `azimuth_deg`, `nugget`, `structures` (meseta y alcances en
        m), `center` (este, norte y cota medianos de sus compósitos, m), `min_pairs`, `directions`
        y `vertical` (distancia media en m, γ y pares), `scores` (γ medio por azimut) y `maps`
        (dos coordenadas en m, γ y pares) para los planos `horizontal`, `mayor` y `menor`. Las
        clases y celdas con menos de `min_pairs` pares no van.
    """
    models = tables[("variography", "models")]
    composites = tables[("estimation", "composites")]
    out = []
    for row in models[models["variable"].str.endswith("_ns")].to_dict("records"):
        domain, variable, least = str(row["domain"]), str(row["variable"]), int(row["min_pairs"])

        def of(
            dataset: str, name: str, domain: str = domain, variable: str = variable
        ) -> pd.DataFrame:
            table = tables[(dataset, name)]
            keep = table["domain"] == domain
            return table[keep & (table["variable"] == variable) if "variable" in table else keep]

        model = json.loads(str(row["model_json"]))
        experimental, fan = of("variography", "experimental"), of("variography_views", "fan")
        sections, scores = of("variography_views", "sections"), of("variography_views", "azimuths")
        classes = ["mean_distance_m", "gamma", "n_pairs"]
        points = composites.loc[composites["domain"] == domain, ["x_mid", "y_mid", "z_mid"]]
        maps = {
            "horizontal": _rows(
                of("variography", "maps"), ["hx_m", "hy_m", "gamma", "n_pairs"], least
            )
        }
        for plane, part in sections.groupby("plane"):
            maps[str(plane)] = _rows(part, ["along_m", "up_m", "gamma", "n_pairs"], least)
        out.append(
            {
                "domain": domain,
                "n": int(row["n"]),
                "variance": float(row["variance"]),
                "azimuth_deg": float(row["azimuth_deg"]),
                "nugget": float(model["nugget"]),
                "structures": model["structures"],
                "center": [float(v) for v in points.median()],
                "min_pairs": least,
                "directions": {
                    f"{float(str(azimuth)):g}": _rows(part, classes, least)
                    for azimuth, part in fan.groupby("azimuth_deg")
                },
                "vertical": _rows(
                    experimental[experimental["direction"] == "vertical"], classes, least
                ),
                "scores": {
                    f"{a:g}": float(g)
                    for a, g in zip(scores["azimuth_deg"], scores["mean_gamma"], strict=True)
                    if pd.notna(g)
                },
                "maps": maps,
            }
        )
    return out
