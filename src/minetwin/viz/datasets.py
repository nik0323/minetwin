"""Conjuntos de tablas que usa cada página de la web (tarea 8.2, ADR-037).

Quien carga la base los arma desde gold (`build_datasets`) y los guarda como Parquet; la web los
pide a la API y los abre con `from_parquet`. La web no lee `data/`.
"""

import hashlib
import io
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

from minetwin.block_model.resources_io import load_realizations
from minetwin.config import (
    load_composites_config,
    load_contrast_config,
    load_kriging_config,
    load_project_config,
    load_silver_config,
    load_solids_config,
)
from minetwin.geostats.sgs_io import ZARR_NAME
from minetwin.io.vtk import TriangleMesh
from minetwin.viz.block_model3d import parent_cells, simulate_cells
from minetwin.viz.domains import load_domain_tables
from minetwin.viz.estimation import load_estimation
from minetwin.viz.geomet import load_geomet
from minetwin.viz.ml import load_ml
from minetwin.viz.pit import load_pit
from minetwin.viz.plan import load_plan
from minetwin.viz.plant import load_plant
from minetwin.viz.prices import load_prices
from minetwin.viz.resources import load_resources
from minetwin.viz.simulation import load_simulation
from minetwin.viz.solids import Solid, load_solids
from minetwin.viz.validation import load_validation
from minetwin.viz.variography import load_variography, load_variography_views
from minetwin.viz.viewer_data import ViewerData, load_viewer_data

type Tables = dict[str, pd.DataFrame]

_AXES: Final = ["x", "y", "z"]
_CORNERS: Final = ["a", "b", "c"]
_EXACT: Final = (*_AXES, "sgs_prob_above_cutoff")
_NOT_DRAWN: Final = ("n_octants", "n_holes", "mean_distance_m", "lagrange", "slope")
"""Columnas de `block_model` que ninguna figura usa."""


@dataclass(frozen=True)
class WebTable:
    """Tabla lista para enviar.

    Attributes:
        name: nombre dentro del conjunto.
        version: huella del contenido.
        rows: filas.
        content: Parquet.
    """

    name: str
    version: str
    rows: int
    content: bytes


@dataclass(frozen=True)
class Dataset:
    """Tablas de una página.

    Attributes:
        name: nombre del conjunto (clave de `BUILDERS`).
        tables: tablas; vacío si no se ha calculado.
        missing: qué falta y cómo calcularlo; `None` si está completo.
    """

    name: str
    tables: tuple[WebTable, ...] = ()
    missing: str | None = None


def to_parquet(frame: pd.DataFrame) -> bytes:
    """Tabla en Parquet; la misma tabla da siempre los mismos bytes."""
    sink = io.BytesIO()
    frame.to_parquet(sink, index=False, compression="zstd")
    return sink.getvalue()


def from_parquet(content: bytes) -> pd.DataFrame:
    """Tabla desde los bytes de `to_parquet`."""
    return pd.read_parquet(io.BytesIO(content))


def web_blocks(blocks: pd.DataFrame) -> pd.DataFrame:
    """Modelo de bloques con lo que se dibuja, en menos espacio.

    Args:
        blocks: `blocks` de `minetwin.viz.estimation.load_estimation`.

    Returns:
        Sin las columnas que ninguna figura usa y con las propiedades en precisión simple. Quedan
        en doble las coordenadas (m), que en simple perderían decimales, y las probabilidades
        simuladas (0-1), que son múltiplos exactos de 1/n. Los textos quedan como categorías y
        los índices, en 16 bits si caben.
    """
    kept = blocks.drop(columns=[c for c in _NOT_DRAWN if c in blocks])
    floats = [c for c in kept.select_dtypes("float64") if c not in _EXACT]
    # Estricto: las figuras recorren hasta el índice mayor más uno.
    integers = [c for c in kept.select_dtypes("int64") if kept[c].max() < np.iinfo(np.int16).max]
    return kept.astype(
        dict.fromkeys(floats, "float32")
        | dict.fromkeys(integers, "int16")
        | dict.fromkeys(kept.select_dtypes("str"), "category")
    )


def _gold(root: Path) -> Path:
    return load_project_config(root / "configs" / "project.yaml").paths.resolve("gold", root)


def _viewer(root: Path) -> Tables:
    mapping = load_silver_config(root / "configs" / "silver.yaml").domain_mapping_path(root)
    data = load_viewer_data(_gold(root), mapping)
    colors = pd.DataFrame({"domain": list(data.colors), "color": list(data.colors.values())})
    return {
        "segments": data.segments,
        "traces": data.traces,
        "collars": data.collars,
        "colors": colors,
    }


def viewer_from(tables: Mapping[str, pd.DataFrame]) -> ViewerData:
    """Datos del visor desde las tablas del conjunto `viewer`."""
    collars, colors = tables["collars"], tables["colors"]
    return ViewerData(
        tables["segments"],
        tables["traces"],
        collars,
        dict(zip(colors["domain"].astype(str), colors["color"].astype(str), strict=True)),
        tuple(sorted(int(c) for c in collars["campaign"].dropna().unique())),
    )


def _solids(root: Path) -> Tables:
    solids = load_solids(_gold(root))
    if not solids:
        raise FileNotFoundError("no hay sólidos: corre `make solids`")
    vertices = [
        pd.DataFrame(s.mesh.vertices, columns=_AXES).assign(domain=d) for d, s in solids.items()
    ]
    faces = [
        pd.DataFrame(s.mesh.faces, columns=_CORNERS).assign(domain=d) for d, s in solids.items()
    ]
    volumes = [s.volume_m3 for s in solids.values()]
    return {
        "volumes": pd.DataFrame({"domain": list(solids), "volume_m3": volumes}),
        "vertices": pd.concat(vertices, ignore_index=True),
        "faces": pd.concat(faces, ignore_index=True),
    }


def solids_from(tables: Mapping[str, pd.DataFrame]) -> dict[str, Solid]:
    """Sólidos por dominio desde las tablas del conjunto `solids`."""
    vertices, faces = tables["vertices"], tables["faces"]
    return {
        str(domain): Solid(
            TriangleMesh(
                vertices.loc[vertices["domain"] == domain, _AXES].to_numpy(dtype=np.float64),
                faces.loc[faces["domain"] == domain, _CORNERS].to_numpy(dtype=np.int64),
            ),
            float(volume),
        )
        for domain, volume in tables["volumes"].itertuples(index=False)
    }


def _estimation(root: Path) -> Tables:
    composites = load_composites_config(root / "configs" / "composites.yaml")
    kriging = load_kriging_config(root / "configs" / "kriging.yaml")
    cell_m = load_solids_config(root / "configs" / "solids.yaml").cell_m
    table = composites.table_name(composites.default_length_m)
    found = load_estimation(_gold(root), table, kriging.variable)
    blocks = found["blocks"]
    # El visor dibuja celdas de los sólidos: con ellas no necesita bajar los bloques.
    factor = tuple(round(cell_m / size) for size in kriging.block_size_m)
    cells = parent_cells(blocks, factor)
    if (_gold(root) / ZARR_NAME).exists():
        simulated = load_realizations(_gold(root), blocks, kriging.variable)
        cutoff_gpt = load_contrast_config(root / "configs" / "contrast.yaml").cutoff_gpt
        cells = simulate_cells(cells, blocks, simulated, factor, cutoff_gpt)
    return {**found, "blocks": web_blocks(blocks), "cells": cells}


def _from_gold(load: Callable[[Path], Tables]) -> Callable[[Path], Tables]:
    return lambda root: load(_gold(root))


BUILDERS: Final[Mapping[str, Callable[[Path], Tables]]] = {
    "viewer": _viewer,
    "solids": _solids,
    "domains": _from_gold(load_domain_tables),
    "variography": _from_gold(load_variography),
    "variography_views": _from_gold(load_variography_views),
    "estimation": _estimation,
    "validation": _from_gold(load_validation),
    "simulation": _from_gold(load_simulation),
    "resources": _from_gold(load_resources),
    "geomet": _from_gold(load_geomet),
    "pit": _from_gold(load_pit),
    "plan": _from_gold(load_plan),
    # Las claves son los campos de `PriceResult`.
    "prices": _from_gold(lambda gold: dict(vars(load_prices(gold)))),
    "ml": _from_gold(load_ml),
    "plant": _from_gold(load_plant),
}
"""Conjunto → función que lo arma desde la raíz del repositorio."""


def _table(name: str, frame: pd.DataFrame) -> WebTable:
    content = to_parquet(frame)
    return WebTable(name, hashlib.sha256(content).hexdigest()[:16], len(frame), content)


def build_datasets(root: Path) -> list[Dataset]:
    """Arma los conjuntos de todas las páginas.

    Args:
        root: raíz del repositorio.

    Returns:
        Un conjunto por página; los que no se han calculado dicen qué comando falta, sin rutas de
        este equipo, porque el mensaje se muestra en la web.
    """
    out = []
    for name, build in BUILDERS.items():
        try:
            frames = build(root)
        except FileNotFoundError as exc:
            out.append(Dataset(name, missing=str(exc).replace(f" en {_gold(root)}", "")))
        else:
            out.append(Dataset(name, tuple(_table(key, frame) for key, frame in frames.items())))
    return out
