"""Tablas de gold que la API necesita para armar las páginas de la web (tareas 8.2 y 9.9, ADR-050).

Quien carga la base las lee con `build_datasets` y las guarda como Parquet. La API las abre con
`minetwin.serving.web_store` y solo entrega resultados ya armados. Aquí está cada tabla que usa
alguna página y ninguna más: una prueba compara los nombres con los que piden las vistas.
"""

import hashlib
import io
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pandas as pd

from minetwin.block_model import resources_io
from minetwin.block_model.cells import parent_cells, simulate_cells
from minetwin.config import (
    load_composites_config,
    load_contrast_config,
    load_kriging_config,
    load_project_config,
    load_solids_config,
)
from minetwin.economics import pit_io, plan_io, prices_io
from minetwin.geology import solids_io
from minetwin.geomet import geomet_io
from minetwin.geostats import (
    kriging_io,
    sgs_io,
    sgs_validation_io,
    validation_io,
    variography_io,
    variography_views,
)
from minetwin.io.vtk import read_vtk_polydata
from minetwin.serving.grinding import GRINDING_TABLES
from minetwin.serving.lab import ML_TABLES, PLANT_TABLES
from minetwin.serving.model_views import ROCK_TABLES
from minetwin.viz import viewer_data

type Tables = dict[str, pd.DataFrame]

_COMPOSITE_COLUMNS: Final = ("hole_id", "domain", "x_mid", "y_mid", "z_mid")
"""Los que se estimaron y dónde están (m); su ley no se dibuja."""


@dataclass(frozen=True)
class WebTable:
    """Tabla lista para guardar.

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
    """Tablas que salen de un mismo paso del pipeline.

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


def _gold(root: Path) -> Path:
    return load_project_config(root / "configs" / "project.yaml").paths.resolve("gold", root)


def _paths(gold: Path, names: Mapping[str, str], command: str) -> dict[str, Path]:
    """Archivo de cada tabla.

    Raises:
        FileNotFoundError: si falta alguno; dice con qué comando se calcula.
    """
    paths = {key: gold / f"{name}.parquet" for key, name in names.items()}
    missing = [p.name for p in paths.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing}: corre `{command}`")
    return paths


def _from_gold(command: str, names: Mapping[str, str]) -> Callable[[Path], Tables]:
    """Conjunto que es una copia de tablas gold.

    Args:
        command: comando que las calcula.
        names: nombre en el conjunto → tabla gold.

    Returns:
        Función que las lee desde la raíz del repositorio.
    """

    def read(root: Path) -> Tables:
        return {k: pd.read_parquet(p) for k, p in _paths(_gold(root), names, command).items()}

    return read


def _same_names(tables: tuple[tuple[str, str], ...]) -> dict[str, str]:
    """Tablas que se llaman igual en gold y en su conjunto."""
    return {name: name for _, name in tables}


def _solids(root: Path) -> Tables:
    """Vértices (m) y caras de los sólidos, en el orden de `domain_solids`."""
    gold = _gold(root)
    table = _paths(gold, {"solids": solids_io.TABLE}, "make solids")["solids"]
    names = [str(domain) for domain in pd.read_parquet(table)["domain"]]
    paths = {name: gold / solids_io.SOLIDS_DIR / f"{name}.vtk" for name in names}
    # Un dominio sin muestras no tiene archivo.
    meshes = {name: read_vtk_polydata(path) for name, path in paths.items() if path.is_file()}
    if not meshes:
        raise FileNotFoundError("no hay sólidos: corre `make solids`")
    vertices = [
        pd.DataFrame(m.vertices, columns=list("xyz")).assign(domain=d) for d, m in meshes.items()
    ]
    faces = [pd.DataFrame(m.faces, columns=list("abc")).assign(domain=d) for d, m in meshes.items()]
    return {
        "vertices": pd.concat(vertices, ignore_index=True),
        "faces": pd.concat(faces, ignore_index=True),
    }


def _estimation(root: Path) -> Tables:
    """Celdas del modelo de bloques y compósitos con que se estimó."""
    gold, configs = _gold(root), root / "configs"
    composites = load_composites_config(configs / "composites.yaml")
    kriging = load_kriging_config(configs / "kriging.yaml")
    cell_m = load_solids_config(configs / "solids.yaml").cell_m
    cutoff_gpt = load_contrast_config(configs / "contrast.yaml").cutoff_gpt
    names = {
        "blocks": kriging_io.BLOCK_TABLE,
        "composites": composites.table_name(composites.default_length_m),
    }
    paths = _paths(gold, names, "make kriging")
    if not (gold / sgs_io.ZARR_NAME).exists():
        raise FileNotFoundError(f"falta {sgs_io.ZARR_NAME}: corre `make sgs`")
    paths |= _paths(gold, {"classes": resources_io.CLASS_TABLE}, "make resources")

    index = ["i", "j", "k"]
    classes = pd.read_parquet(paths["classes"], columns=[*index, "category", "above_terrain"])
    blocks = pd.read_parquet(paths["blocks"])
    simulated = resources_io.load_realizations(gold, blocks, kriging.variable)
    blocks = blocks.merge(resources_io.counted_category(classes), on=index, how="left")
    factor = tuple(round(cell_m / size) for size in kriging.block_size_m)
    cells = simulate_cells(parent_cells(blocks, factor), blocks, simulated, factor, cutoff_gpt)

    samples = pd.read_parquet(paths["composites"])
    usable = samples[samples["estimable"] & samples[kriging.variable].notna()]
    return {"cells": cells, "composites": usable[list(_COMPOSITE_COLUMNS)]}


BUILDERS: Final[Mapping[str, Callable[[Path], Tables]]] = {
    "viewer": _from_gold(
        "make viewer",
        {"segments": viewer_data.SEGMENTS_TABLE, "collars": viewer_data.COLLARS_TABLE},
    ),
    "solids": _solids,
    "domains": _from_gold("make domains", _same_names(ROCK_TABLES)),
    "variography": _from_gold(
        "make variography",
        {
            "experimental": variography_io.EXPERIMENTAL_TABLE,
            "maps": variography_io.MAPS_TABLE,
            "models": variography_io.MODELS_TABLE,
        },
    ),
    "variography_views": _from_gold(
        "make variography-views",
        {
            "fan": variography_views.FAN_TABLE,
            "sections": variography_views.SECTIONS_TABLE,
            "azimuths": variography_io.AZIMUTHS_TABLE,
        },
    ),
    "estimation": _estimation,
    "validation": _from_gold(
        "make validation",
        {
            "global": validation_io.GLOBAL_TABLE,
            "summary": validation_io.SUMMARY_TABLE,
            "swaths": validation_io.SWATHS_TABLE,
        },
    ),
    "simulation": _from_gold("make sgs-validation", {"summary": sgs_validation_io.SUMMARY_TABLE}),
    "resources": _from_gold("make resources", {"summary": resources_io.SUMMARY_TABLE}),
    "geomet": _from_gold(
        "make geomet",
        {
            "summary": geomet_io.SUMMARY_TABLE,
            "bins": geomet_io.BINS_TABLE,
            "sensitivity": geomet_io.SENSITIVITY_TABLE,
        },
    ),
    "pit": _from_gold("make pit", {"scenarios": pit_io.SCENARIO_TABLE}),
    "plan": _from_gold(
        "make plan",
        {
            "nested": plan_io.NESTED_TABLE,
            "years": plan_io.PLAN_TABLE,
            "summary": plan_io.SUMMARY_TABLE,
            "surface": plan_io.SURFACE_TABLE,
            "surface_years": plan_io.YEARLY_SURFACE_TABLE,
        },
    ),
    "prices": _from_gold(
        "make prices",
        {
            "prices": prices_io.PRICES_TABLE,
            "summary": prices_io.SUMMARY_TABLE,
            "crosscheck": prices_io.CROSSCHECK_TABLE,
            "sources": prices_io.SOURCES_TABLE,
        },
    ),
    "ml": _from_gold("make ml", _same_names(ML_TABLES)),
    "plant": _from_gold("make plant", _same_names(PLANT_TABLES)),
    "grinding": _from_gold("make grinding", _same_names(GRINDING_TABLES)),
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
        Los conjuntos de `BUILDERS`; los que no se han calculado dicen qué comando falta.
    """
    out = []
    for name, build in BUILDERS.items():
        try:
            frames = build(root)
        except FileNotFoundError as exc:
            out.append(Dataset(name, missing=str(exc)))
        else:
            out.append(Dataset(name, tuple(_table(key, frame) for key, frame in frames.items())))
    return out
