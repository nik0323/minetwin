"""SGS por dominio: realizaciones en Zarr, estadísticos por bloque y reporte (tarea 5.1).

Entradas (gold): `block_model` (bloques y dominios estimados por OK, 4.2), `composites_<L>m` del
largo principal y `variogram_models` (`<variable>_ns`, 4.1). Por dominio con modelo:

1. normal scores desagrupados y tabla inversa (`minetwin.geostats.sgs`);
2. nodos (subdivisión de los bloques estimados) y reubicación de los datos;
3. realizaciones por lotes, transformación inversa y promedio por bloque.

Salidas: `data/03_gold/block_model_sgs.zarr` (ADR-028), gold `block_model_sgs_summary`,
`sgs_realizations`, `sgs_summary` y `reports/sgs.md`.
"""

import argparse
import shutil
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

import numpy as np
import pandas as pd

from minetwin.config import (
    DeclusteringConfig,
    KrigingConfig,
    SgsConfig,
    find_project_root,
    load_composites_config,
    load_contrast_config,
    load_eda_config,
    load_kriging_config,
    load_project_config,
    load_sgs_config,
    load_variography_config,
)
from minetwin.geostats.declustering import cell_declustering_weights
from minetwin.geostats.kriging_io import COORDS, declustered_mean, domain_models, grade_prefix
from minetwin.geostats.sgs import (
    NodeGrid,
    NormalScoreTable,
    back_transform,
    block_average,
    node_grid,
    normal_score_transform,
    relocate_data,
    simulate,
)
from minetwin.io.parquet import write_parquet_atomic
from minetwin.utils.seeds import derive_seed

if TYPE_CHECKING:
    import xarray as xr

ZARR_NAME: Final = "block_model_sgs.zarr"
BLOCK_TABLE: Final = "block_model_sgs_summary"
REALIZATIONS_TABLE: Final = "sgs_realizations"
SUMMARY_TABLE: Final = "sgs_summary"
TABLES: Final = (BLOCK_TABLE, REALIZATIONS_TABLE, SUMMARY_TABLE)
REPORT_NAME: Final = "sgs.md"
DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"
BLOCK_STATS: Final = ("mean", "sd", "p10", "p50", "p90", "prob_above_cutoff")
"""Estadísticos por bloque sobre las realizaciones (ley en su unidad; probabilidad en [0, 1])."""
SUMMARY_COLUMNS: Final = (
    "domain",
    "blocks",
    "nodes",
    "data_outside",
    "data_used",
    "composites",
    "declustered_mean",
    "ok_mean",
    "sgs_mean",
    "mean_p10",
    "mean_p90",
    "mean_sd",
    "mean_prob_above",
)
"""Por dominio: bloques y sus nodos, nodos con dato fuera de los bloques (condicionan sin
simularse), nodos con dato en total y compósitos, medias desagrupada,
OK y de las realizaciones (unidad de la ley), P10 y P90 de la media del dominio entre
realizaciones, desviación media por bloque y probabilidad media de superar la ley de corte."""
ZARR_CHUNKS: Final = (65536, 10)


@dataclass(frozen=True)
class SgsResult:
    """Resultado de la SGS.

    Attributes:
        values: leyes de bloque `(bloques del modelo, realizaciones)`, NaN donde no se simuló.
        blocks: bloques del modelo (`i`, `j`, `k`, `x`, `y`, `z`, `domain`).
        block_stats: `BLOCK_STATS` por bloque (en el orden de `blocks`).
        realizations: dominio × realización: media y varianza de los bloques.
        summary: `SUMMARY_COLUMNS`.
    """

    values: np.ndarray
    blocks: pd.DataFrame
    block_stats: pd.DataFrame
    realizations: pd.DataFrame
    summary: pd.DataFrame


@dataclass(frozen=True)
class DomainSetup:
    """Preparación de la SGS de un dominio.

    Attributes:
        nodes: grilla de nodos de los bloques estimados.
        known: nodos con dato reubicado.
        fixed: normal score del dato de cada nodo con dato.
        table: tabla de la transformación inversa.
        declustered_mean: media desagrupada de las leyes (unidad de la ley).
        data_used: datos reubicados en nodos.
    """

    nodes: NodeGrid
    known: np.ndarray
    fixed: np.ndarray
    table: NormalScoreTable
    declustered_mean: float
    data_used: int


def prepare_domain(
    data: pd.DataFrame,
    blocks: pd.DataFrame,
    variable: str,
    kriging: KrigingConfig,
    config: SgsConfig,
    declustering: DeclusteringConfig,
    rng: np.random.Generator,
) -> DomainSetup:
    """Normal scores desagrupados, nodos y reubicación de datos de un dominio.

    Args:
        data: compósitos estimables del dominio (coordenadas, tramos y la variable).
        blocks: bloques estimados del dominio (`i`, `j`, `k`, `x`, `y`, `z`).
        variable: columna de ley.
        kriging: `configs/kriging.yaml` (tamaño del bloque).
        config: `configs/sgs.yaml`.
        declustering: desagrupamiento de `configs/eda.yaml`.
        rng: generador (desempate de los normal scores).

    Returns:
        Lo necesario para simular el dominio.
    """
    xyz = data[list(COORDS)].to_numpy(dtype=np.float64)
    grades = data[variable].to_numpy(dtype=np.float64)
    dmean, cell = declustered_mean(data, variable, declustering)
    weights = cell_declustering_weights(
        xyz,
        (data["depth_to"] - data["depth_from"]).to_numpy(dtype=np.float64),
        cell,
        n_offsets=declustering.n_offsets,
        anisotropy_z=declustering.anisotropy_z,
    )
    y, table = normal_score_transform(
        grades, weights, rng, config.lower_tail, float(grades.max()) * config.upper_tail_factor
    )
    nodes = node_grid(
        blocks[["i", "j", "k"]].to_numpy(dtype=np.int64),
        blocks[["x", "y", "z"]].to_numpy(dtype=np.float64),
        kriging.block_size_m,
        config.nodes_per_block,
        xyz,
    )
    known, fixed, used = relocate_data(nodes, xyz, y)
    return DomainSetup(nodes, known, fixed, table, dmean, used)


def block_statistics(values: np.ndarray, cutoff: float) -> pd.DataFrame:
    """Estadísticos por bloque sobre las realizaciones.

    Args:
        values: `(bloques, realizaciones)`; filas NaN = bloques sin simular.
        cutoff: ley de corte (unidad de la ley).

    Returns:
        `BLOCK_STATS` por bloque (NaN en las filas sin simular).
    """
    done = np.isfinite(values).all(axis=1)
    out = pd.DataFrame(np.nan, index=range(len(values)), columns=list(BLOCK_STATS))
    if done.any():
        v = values[done].astype(np.float64)
        p10, p50, p90 = np.percentile(v, [10, 50, 90], axis=1)
        out.loc[done, "mean"] = v.mean(axis=1)
        out.loc[done, "sd"] = v.std(axis=1)
        out.loc[done, "p10"] = p10
        out.loc[done, "p50"] = p50
        out.loc[done, "p90"] = p90
        out.loc[done, "prob_above_cutoff"] = (v > cutoff).mean(axis=1)
    return out


def build_sgs(
    blocks: pd.DataFrame,
    composites: pd.DataFrame,
    models: pd.DataFrame,
    normal_score_variable: str,
    kriging: KrigingConfig,
    config: SgsConfig,
    declustering: DeclusteringConfig,
    cutoff: float,
    seed: int,
) -> SgsResult:
    """SGS de los bloques estimados por OK, por dominio.

    Args:
        blocks: gold `block_model`.
        composites: compósitos del largo principal (se usan los estimables con ley).
        models: gold `variogram_models`.
        normal_score_variable: variable del variograma de normal scores (p. ej.
            `au_ppb_cap_ns`).
        kriging: `configs/kriging.yaml` (variable, bloque y radio de búsqueda).
        config: `configs/sgs.yaml`.
        declustering: desagrupamiento de `configs/eda.yaml`.
        cutoff: ley de corte (unidad de la ley).
        seed: semilla del proyecto (una derivada por dominio).

    Returns:
        Realizaciones de bloque y tablas.
    """
    variable = kriging.variable
    ok_column = f"{grade_prefix(variable)}_ok"
    usable = composites[composites["estimable"] & composites[variable].notna()]
    ns_models = domain_models(models, normal_score_variable)
    n_real = config.realizations
    values = np.full((len(blocks), n_real), np.nan, dtype=np.float32)
    real_rows, summary_rows = [], []
    estimated = blocks[blocks[ok_column].notna()]
    for domain, mine in estimated.groupby("domain", sort=True):
        name = str(domain)
        data = usable[usable["domain"] == name]
        if name not in ns_models or data.empty:
            continue
        model = ns_models[name]
        rng = np.random.default_rng(derive_seed(seed, "sgs", name))
        setup = prepare_domain(data, mine, variable, kriging, config, declustering, rng)
        nodes, known, fixed, table = setup.nodes, setup.known, setup.fixed, setup.table
        dmean, used = setup.declustered_mean, setup.data_used
        rows = blocks.index.get_indexer(mine.index)
        for start in range(0, n_real, config.batch_realizations):
            size = min(config.batch_realizations, n_real - start)
            sims = simulate(
                nodes,
                known,
                fixed,
                model,
                size,
                config.max_neighbors,
                config.max_offsets,
                kriging.search.max_radius_m,
                rng,
            )
            flat = sims.astype(np.float64).ravel()
            grade_nodes = back_transform(flat, table).reshape(sims.shape)
            block_values = block_average(grade_nodes.astype(np.float32), nodes.block, len(mine))
            values[rows, start : start + size] = block_values.T
        domain_values = values[rows].astype(np.float64)
        means = domain_values.mean(axis=0)
        real_rows += [
            {"domain": name, "realization": r, "mean": float(m), "variance": float(v)}
            for r, (m, v) in enumerate(zip(means, domain_values.var(axis=0), strict=True))
        ]
        stats = block_statistics(domain_values, cutoff)
        summary_rows.append(
            {
                "domain": name,
                "blocks": len(mine),
                "nodes": int((nodes.block >= 0).sum()),
                "data_outside": int((nodes.block < 0).sum()),
                "data_used": used,
                "composites": len(data),
                "declustered_mean": dmean,
                "ok_mean": float(mine[ok_column].mean()),
                "sgs_mean": float(means.mean()),
                "mean_p10": float(np.percentile(means, 10)),
                "mean_p90": float(np.percentile(means, 90)),
                "mean_sd": float(stats["sd"].mean()),
                "mean_prob_above": float(stats["prob_above_cutoff"].mean()),
            }
        )
    base = blocks[["i", "j", "k", "x", "y", "z", "domain"]].reset_index(drop=True)
    return SgsResult(
        values,
        base,
        base.join(block_statistics(values, cutoff)),
        pd.DataFrame(real_rows, columns=["domain", "realization", "mean", "variance"]),
        pd.DataFrame(summary_rows, columns=list(SUMMARY_COLUMNS)),
    )


def to_dataset(result: SgsResult, variable: str) -> "xr.Dataset":
    """Dataset xarray de las realizaciones (ADR-028).

    Args:
        result: salida de `build_sgs`.
        variable: nombre de la variable (p. ej. `au_ppb_sgs`).

    Returns:
        Dataset con dimensiones `block` y `realization` y las coordenadas de los bloques.
    """
    import xarray as xr

    blocks = result.blocks
    coords: dict[str, tuple[str, np.ndarray] | np.ndarray] = {
        column: ("block", blocks[column].to_numpy()) for column in ("i", "j", "k", "x", "y", "z")
    }
    coords["domain"] = ("block", blocks["domain"].astype(str).to_numpy())
    coords["realization"] = np.arange(result.values.shape[1])
    return xr.Dataset({variable: (("block", "realization"), result.values)}, coords=coords)


def write_zarr(dataset: "xr.Dataset", path: Path) -> None:
    """Escribe el Dataset en Zarr de forma atómica (carpeta temporal y renombre).

    Args:
        dataset: salida de `to_dataset`.
        path: carpeta `.zarr` de destino (se reemplaza si existe).
    """
    tmp = path.with_name(path.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    encoding = {
        name: {"chunks": tuple(min(c, s) for c, s in zip(ZARR_CHUNKS, var.shape, strict=False))}
        for name, var in dataset.data_vars.items()
    }
    dataset.to_zarr(tmp, mode="w", encoding=encoding, consolidated=False)
    shutil.rmtree(path, ignore_errors=True)
    tmp.rename(path)


def _n(value: float, digits: int = 0) -> str:
    """Número con espacio como separador de miles (— si es NaN)."""
    if not np.isfinite(value):
        return "—"
    return f"{value:,.{digits}f}".replace(",", " ")


def build_sgs_report(result: SgsResult, config: SgsConfig, cutoff: float) -> str:
    """Reporte Markdown de la SGS.

    Args:
        result: salida de `build_sgs`.
        config: `configs/sgs.yaml`.
        cutoff: ley de corte (unidad de la ley).

    Returns:
        Texto de `reports/sgs.md`.
    """
    rows = "\n".join(
        f"| {r['domain']} | {_n(float(r['blocks']))} | {_n(float(r['nodes']))} | "
        f"{_n(float(r['data_used']))} ({_n(float(r['data_outside']))}) / "
        f"{_n(float(r['composites']))} | "
        f"{_n(float(r['declustered_mean']))} | {_n(float(r['ok_mean']))} | "
        f"{_n(float(r['sgs_mean']))} | {_n(float(r['mean_p10']))}–{_n(float(r['mean_p90']))} | "
        f"{_n(float(r['mean_sd']))} | {float(r['mean_prob_above']):.2f} |"
        for r in result.summary.to_dict("records")
    )
    nx, ny, nz = config.nodes_per_block
    sections = [
        "# Simulación gaussiana secuencial (tarea 5.1)",
        f"> {DISCLAIMER}.",
        "## Método\n\n"
        f"SGS propia (núcleo numba, una realización por hilo), {config.realizations} "
        "realizaciones por dominio con bordes duros. Normal scores desagrupados (pesos por "
        "celdas) con desempate al azar; transformación inversa con colas lineales hasta "
        f"{_n(config.lower_tail)} y {config.upper_tail_factor:g} veces el máximo. Nodos de "
        f"{nx} × {ny} × {nz} por bloque; los compósitos se reubican en el nodo que los contiene "
        "(si caen varios, gana el más cercano al centro) y quedan fijos. Los compósitos del "
        "dominio que caen fuera de sus bloques, en celdas que el sólido asignó a otro dominio, "
        "también condicionan, como en el kriging. Camino aleatorio; en cada nodo, kriging "
        "simple con media 0 y el variograma de normal scores de la 4.1 reescalado a meseta 1, "
        "con hasta "
        f"{config.max_neighbors} nodos conocidos buscados en una plantilla de "
        f"{_n(config.max_offsets)} desplazamientos dentro del elipsoide del variograma. La ley "
        "del bloque es el promedio de sus nodos ya transformados (cambio de soporte). "
        f"Realizaciones en `data/03_gold/{ZARR_NAME}` (ADR-028).",
        "## Resumen por dominio\n\n"
        "Leyes en la unidad de la variable. Rango de la media: P10–P90 de la media del dominio "
        "entre realizaciones. σ: desviación media por bloque entre realizaciones. P(> corte): "
        f"probabilidad media por bloque de superar {_n(cutoff)}. La validación de histograma y "
        "variograma de las realizaciones es la tarea 5.2.\n\n"
        "| Dominio | Bloques | Nodos | Nodos con dato (fuera de bloques) / compósitos | "
        "Media desagr. | Media OK | "
        "Media SGS | Rango de la media | σ por bloque | P(> corte) |\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n" + rows,
    ]
    return "\n\n".join(sections) + "\n"


def write_sgs(root: Path) -> SgsResult:
    """Lee las entradas gold, simula y escribe Zarr, tablas y reporte.

    Args:
        root: raíz del repositorio.

    Returns:
        Resultado de la SGS.

    Raises:
        FileNotFoundError: si falta alguna tabla de entrada.
    """
    project = load_project_config(root / "configs" / "project.yaml")
    composites_config = load_composites_config(root / "configs" / "composites.yaml")
    kriging = load_kriging_config(root / "configs" / "kriging.yaml")
    variography = load_variography_config(root / "configs" / "variography.yaml")
    config = load_sgs_config(root / "configs" / "sgs.yaml")
    declustering = load_eda_config(root / "configs" / "eda.yaml").declustering
    cutoff = load_contrast_config(root / "configs" / "contrast.yaml").cutoff_gpt * 1000.0
    gold = project.paths.resolve("gold", root)
    name = composites_config.table_name(composites_config.default_length_m)
    sources = {
        "blocks": (gold / "block_model.parquet", "make kriging"),
        "composites": (gold / f"{name}.parquet", "make composites"),
        "models": (gold / "variogram_models.parquet", "make variography"),
    }
    for path, command in sources.values():
        if not path.is_file():
            raise FileNotFoundError(f"falta {path}: corre antes `{command}`")
    frames = {key: pd.read_parquet(path) for key, (path, _) in sources.items()}
    result = build_sgs(
        frames["blocks"],
        frames["composites"],
        frames["models"],
        variography.normal_score_variable,
        kriging,
        config,
        declustering,
        cutoff,
        project.seed,
    )
    variable = f"{grade_prefix(kriging.variable)}_sgs"
    write_zarr(to_dataset(result, variable), gold / ZARR_NAME)
    for table_name, frame in zip(
        TABLES, (result.block_stats, result.realizations, result.summary), strict=True
    ):
        write_parquet_atomic(frame, gold / f"{table_name}.parquet")
    reports = project.paths.resolve("reports", root)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_sgs_report(result, config, cutoff), encoding="utf-8", newline="\n"
    )
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make sgs`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una entrada.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.geostats.sgs_io",
        description="SGS por dominio → block_model_sgs.zarr + reports/sgs.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        result = write_sgs(root)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(
        f"SGS: {len(result.summary)} dominios, {result.values.shape[1]} realizaciones, "
        f"reporte en reports/{REPORT_NAME}"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
