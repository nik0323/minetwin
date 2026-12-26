"""Arma las tablas de servicio desde silver y gold (tarea 8.1)."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from minetwin.block_model.resources_io import CLASS_TABLE, SUMMARY_TABLE, counted_category
from minetwin.config import (
    load_composites_config,
    load_economics_config,
    load_geomet_config,
    load_kriging_config,
    load_mine_plan_config,
    load_project_config,
)
from minetwin.drillholes.merged import MERGED_TABLE
from minetwin.drillholes.traces import TRACES_TABLE
from minetwin.economics.pit_io import VALUE_TABLE
from minetwin.economics.plan_io import (
    CASE_BENCHES_TABLE,
    CASE_BLOCKS_TABLE,
    DISTRIBUTION_TABLE,
    SENSITIVITY_SCENARIO,
)
from minetwin.economics.plan_io import SUMMARY_TABLE as PLAN_SUMMARY_TABLE
from minetwin.geomet.geomet_io import BLOCK_TABLE as GEOMET_BLOCK_TABLE
from minetwin.geostats.kriging_io import BLOCK_TABLE
from minetwin.geostats.kriging_io import SUMMARY_TABLE as KRIGING_SUMMARY_TABLE
from minetwin.geostats.sgs_io import BLOCK_TABLE as SGS_BLOCK_TABLE
from minetwin.geostats.variography_io import EXPERIMENTAL_TABLE, MODELS_TABLE
from minetwin.serving.schema import SERVING, serving
from minetwin.viz.viewer_data import COLLARS_TABLE

PPB_PER_GPT: Final = 1000.0
_INDEX: Final = ["i", "j", "k"]


def sources(root: Path) -> dict[str, Path]:
    """Parquet que alimentan la capa de servicio.

    Args:
        root: raíz del repositorio.

    Returns:
        Nombre de la tabla → archivo.
    """
    paths = load_project_config(root / "configs" / "project.yaml").paths
    gold = paths.resolve("gold", root)
    composites = load_composites_config(root / "configs" / "composites.yaml")
    names = (
        COLLARS_TABLE,
        TRACES_TABLE,
        MERGED_TABLE,
        composites.table_name(composites.default_length_m),
        MODELS_TABLE,
        EXPERIMENTAL_TABLE,
        BLOCK_TABLE,
        KRIGING_SUMMARY_TABLE,
        SGS_BLOCK_TABLE,
        CLASS_TABLE,
        GEOMET_BLOCK_TABLE,
        VALUE_TABLE,
        SUMMARY_TABLE,
        DISTRIBUTION_TABLE,
        PLAN_SUMMARY_TABLE,
        CASE_BLOCKS_TABLE,
        CASE_BENCHES_TABLE,
    )
    found = {name: gold / f"{name}.parquet" for name in names}
    return {"collar": paths.resolve("silver", root) / "collar.parquet", **found}


def case_config(root: Path) -> dict[str, Any]:
    """Configuración económica vigente; `load.check_plan` comprueba que el plan se hizo con ella."""
    configs = root / "configs"
    return {
        "economics": load_economics_config(configs / "economics.yaml").model_dump(mode="json"),
        "geomet": load_geomet_config(configs / "geomet.yaml").model_dump(mode="json"),
        "mine_plan": load_mine_plan_config(configs / "mine_plan.yaml").model_dump(mode="json"),
    }


def load_identity(files: dict[str, Path], config: dict[str, Any]) -> str:
    """Huella del contenido cargado: la misma para los mismos archivos y configuración."""
    digest = hashlib.sha256(json.dumps(config, sort_keys=True).encode())
    for name in sorted(files):
        digest.update(name.encode())
        digest.update(files[name].read_bytes())
    return digest.hexdigest()[:16]


def _ewkt(frame: pd.DataFrame) -> pd.Series:
    """Punto `POINT Z` de cada fila desde `x`, `y`, `z` (m)."""
    return pd.Series(
        [
            f"POINT Z ({x!r} {y!r} {z!r})"
            for x, y, z in frame[["x", "y", "z"]].astype(float).itertuples(index=False)
        ],
        index=frame.index,
        dtype="str",
    )


def _traces(stations: pd.DataFrame) -> pd.Series:
    """`LINESTRING Z` por sondaje; sin los que tienen un solo punto."""
    lines = {}
    for hole, points in stations.sort_values(["hole_id", "depth_m"]).groupby("hole_id"):
        if len(points) > 1:
            at = points[["x", "y", "z"]].astype(float).itertuples(index=False)
            lines[hole] = f"LINESTRING Z ({', '.join(f'{x!r} {y!r} {z!r}' for x, y, z in at)})"
    return pd.Series(lines, dtype="str", name="trace")


def _drillholes(collar: pd.DataFrame, viewer: pd.DataFrame, stations: pd.DataFrame) -> pd.DataFrame:
    out = collar[["hole_id", "campaign", "hole_type", "x", "y", "z"]].merge(
        viewer[["hole_id", "max_depth_m", "au_ppb_wavg", "main_domain"]],
        on="hole_id",
        how="left",
        validate="one_to_one",
    )
    out["au_gpt"] = out.pop("au_ppb_wavg") / PPB_PER_GPT
    out["geom"] = _ewkt(out)
    out["trace"] = out["hole_id"].map(_traces(stations))
    return out


def _blocks(read: Callable[[str], pd.DataFrame], variable: str) -> pd.DataFrame:
    """Une las tablas por bloque; falta el dato, no la fila, donde no se estimó."""
    out = read(BLOCK_TABLE)[[*_INDEX, "x", "y", "z", "domain", f"{variable}_ok"]].rename(
        columns={f"{variable}_ok": "au_ok"}
    )
    simulated = {"mean": "au_sgs", "p10": "p10", "p50": "p50", "p90": "p90"}
    parts = (
        read(SGS_BLOCK_TABLE)[[*_INDEX, *simulated, "prob_above_cutoff"]].rename(
            columns={**simulated, "prob_above_cutoff": "prob_above"}
        ),
        counted_category(read(CLASS_TABLE)[[*_INDEX, "category", "tonnes", "above_terrain"]]),
        read(GEOMET_BLOCK_TABLE)[[*_INDEX, "as_ppm", "recovery"]],
        read(VALUE_TABLE)[
            [*_INDEX, f"margin_{SENSITIVITY_SCENARIO}_usd_t", f"pit_{SENSITIVITY_SCENARIO}"]
        ].set_axis([*_INDEX, "margin_usd_t", "in_pit"], axis=1),
    )
    for part in parts:
        out = out.merge(part, on=_INDEX, how="left", validate="one_to_one")
    grades = ["au_ok", *simulated.values()]
    out[grades] = out[grades] / PPB_PER_GPT
    return out.sort_values(["k", "j", "i"], ignore_index=True)


def _planes(blocks: pd.DataFrame) -> pd.DataFrame:
    """Índice y centro de cada plano de bloques, por eje."""
    parts = [
        blocks[[index, axis]].drop_duplicates(index).set_axis(["level", "at"], axis=1)
        for index, axis in zip(_INDEX, ("x", "y", "z"), strict=True)
    ]
    return pd.concat(parts, keys=["x", "y", "z"], names=["axis"]).reset_index("axis")


def serving_frames(root: Path) -> dict[str, pd.DataFrame]:
    """Contenido de cada tabla de `serving`, salvo `load_info`.

    Args:
        root: raíz del repositorio.

    Returns:
        Tabla → filas, con los nombres de columna de `minetwin.serving.schema`.

    Raises:
        FileNotFoundError: si falta alguna tabla de origen.
    """
    files = sources(root)
    missing = [p.name for p in files.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"faltan {missing}: corre antes `make pipeline` o `make repro`")

    def read(name: str) -> pd.DataFrame:
        return pd.read_parquet(files[name])

    length = load_composites_config(root / "configs" / "composites.yaml")
    variable = load_kriging_config(root / "configs" / "kriging.yaml").variable.removesuffix("_cap")
    depths = {"depth_from": "depth_from_m", "depth_to": "depth_to_m"}
    middle = {"x_mid": "x", "y_mid": "y", "z_mid": "z"}

    stations = read(TRACES_TABLE).rename(
        columns={"depth": "depth_m", "azimuth": "azimuth_deg", "dip": "dip_deg"}
    )
    intervals = read(MERGED_TABLE).rename(columns=depths)
    intervals["au_gpt"] = intervals["au_ppb"] / PPB_PER_GPT
    composites = read(length.table_name(length.default_length_m)).rename(columns=depths | middle)
    composites["au_gpt"] = composites["au_ppb"] / PPB_PER_GPT
    composites["au_capped_gpt"] = composites["au_ppb_cap"] / PPB_PER_GPT
    composites["geom"] = _ewkt(composites)
    models = read(MODELS_TABLE).rename(columns={"n": "samples", "model_json": "model"})
    points = read(EXPERIMENTAL_TABLE).rename(
        columns={"mean_distance_m": "distance_m", "n_pairs": "pairs"}
    )
    summary = read(KRIGING_SUMMARY_TABLE)
    summary["declustered_au_gpt"] = summary["declustered_mean"] / PPB_PER_GPT
    summary["au_ok_gpt"] = summary["ok_mean"] / PPB_PER_GPT
    plans = read(PLAN_SUMMARY_TABLE).rename(
        columns={f"npv_total_p{p}_usd": f"npv_p{p}_usd" for p in (10, 50, 90)}
    )
    cases = read(CASE_BLOCKS_TABLE)
    blocks = _blocks(read, variable)
    frames = {
        "drillhole": _drillholes(read("collar"), read(COLLARS_TABLE), stations),
        "station": stations,
        "interval": intervals,
        "composite": composites.assign(id=np.arange(len(composites))),
        "variogram": models,
        "variogram_point": points,
        "block": blocks,
        "block_plane": _planes(blocks),
        "block_summary": summary,
        "resource": read(SUMMARY_TABLE),
        "npv_bin": read(DISTRIBUTION_TABLE),
        "plan": plans,
        "plan_case_block": cases.assign(id=np.arange(len(cases))),
        "plan_case_bench": read(CASE_BENCHES_TABLE),
    }
    # Sin ningún plan que pague, las tablas del VAN salen vacías y sin todas sus columnas.
    return {
        name: frame.reindex(columns=[c.name for c in serving.tables[f"{SERVING}.{name}"].columns])
        if frame.empty
        else frame
        for name, frame in frames.items()
    }
