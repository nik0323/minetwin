"""Modelo de bloques por kriging ordinario y simple: tablas gold y reporte (tarea 4.2).

Entradas (gold): `domain_cells` (partición de los sólidos, 3.2), `composites_<L>m` del largo
principal (3.3) y `variogram_models` (4.1). Cada celda se divide en bloques
(`minetwin.block_model.grid`) y cada dominio con modelo de variograma se estima con sus propios
compósitos (bordes duros) por OK y SK (`minetwin.geostats.kriging`). La media del SK es la media
desagrupada del dominio (celdas, `configs/eda.yaml`).

Salidas: gold `block_model` (un bloque por fila), `block_model_summary` (por dominio) y
`reports/estimacion.md`.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

from minetwin.block_model.grid import BLOCK_COLUMNS, blocks_from_cells
from minetwin.config import (
    DeclusteringConfig,
    KrigingConfig,
    find_project_root,
    load_composites_config,
    load_eda_config,
    load_kriging_config,
    load_project_config,
    load_solids_config,
)
from minetwin.geostats.declustering import declustering_curve, optimal_cell_size
from minetwin.geostats.kriging import KRIGING_COLUMNS, discretization_offsets, krige
from minetwin.geostats.variography import VariogramModel
from minetwin.io.parquet import write_parquet_atomic

BLOCK_TABLE: Final = "block_model"
SUMMARY_TABLE: Final = "block_model_summary"
TABLES: Final = (BLOCK_TABLE, SUMMARY_TABLE)
REPORT_NAME: Final = "estimacion.md"
DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"
COORDS: Final = ("x_mid", "y_mid", "z_mid")
SUMMARY_COLUMNS: Final = (
    "domain",
    "has_model",
    "blocks",
    "estimated_blocks",
    "volume_m3",
    "composites",
    "composite_mean",
    "declustered_mean",
    "decluster_cell_m",
    "sk_mean_used",
    "ok_mean",
    "sk_mean",
    "ok_negative",
    "sk_negative",
    "mean_samples",
    "mean_distance_m",
    "mean_efficiency",
    "mean_slope",
)
"""Resumen por dominio: bloques (todos y estimados), volumen (m³), compósitos usados, medias de
compósitos, desagrupada (celda en m) y del SK, medias de los bloques OK / SK (unidad de la ley),
bloques con estimación negativa, y medias por bloque de muestras, distancia a ellas (m),
eficiencia y pendiente."""

MEAN_DIFFERENCE_WARNING: Final = 0.10
"""Diferencia relativa entre la media OK y la desagrupada sobre la que se avisa."""
UNESTIMATED_WARNING: Final = 0.05
"""Fracción de bloques sin estimar sobre la que se avisa."""


def grade_prefix(variable: str) -> str:
    """Prefijo de las columnas de ley del modelo de bloques (`au_ppb_cap` → `au_ppb`)."""
    return variable.removesuffix("_cap")


def _estimate_columns(variable: str) -> dict[str, str]:
    prefix = grade_prefix(variable)
    return {
        "ok": f"{prefix}_ok",
        "ok_var": f"{prefix}_ok_var",
        "sk": f"{prefix}_sk",
        "sk_var": f"{prefix}_sk_var",
    }


def domain_models(models: pd.DataFrame, variable: str) -> dict[str, VariogramModel]:
    """Modelos de variograma de una variable, por dominio.

    Args:
        models: gold `variogram_models` (`domain`, `variable`, `model_json`).
        variable: variable estimada (p. ej. `au_ppb_cap`).

    Returns:
        Dominio → modelo.
    """
    rows = models[models["variable"] == variable]
    return {
        str(row.domain): VariogramModel.from_dict(json.loads(str(row.model_json)))
        for row in rows.itertuples()
    }


def declustered_mean(
    data: pd.DataFrame, variable: str, config: DeclusteringConfig
) -> tuple[float, float]:
    """Media desagrupada por celdas de un dominio (la celda que minimiza la media).

    Args:
        data: compósitos del dominio (`x_mid`, `y_mid`, `z_mid`, `depth_from`, `depth_to` y la
            variable).
        variable: columna de ley.
        config: desagrupamiento de `configs/eda.yaml`.

    Returns:
        `(media, celda en m)`; NaN sin datos.
    """
    if data.empty:
        return float("nan"), float("nan")
    curve = declustering_curve(
        data[list(COORDS)].to_numpy(dtype=np.float64),
        (data["depth_to"] - data["depth_from"]).to_numpy(dtype=np.float64),
        data[variable].to_numpy(dtype=np.float64),
        config.cell_sizes_m,
        n_offsets=config.n_offsets,
        anisotropy_z=config.anisotropy_z,
    )
    cell = optimal_cell_size(curve)
    mean = float(curve.loc[curve["cell_size_m"] == cell, "declustered_mean"].iloc[0])
    return mean, cell


def estimate_domains(
    composites: pd.DataFrame,
    models: pd.DataFrame,
    blocks: pd.DataFrame,
    config: KrigingConfig,
    declustering: DeclusteringConfig,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Estima por OK y SK los bloques de cada dominio con modelo de variograma.

    Args:
        composites: compósitos del largo principal (se usan los estimables con ley).
        models: gold `variogram_models`.
        blocks: bloques de `blocks_from_cells` (`BLOCK_COLUMNS`).
        config: `configs/kriging.yaml`.
        declustering: desagrupamiento de `configs/eda.yaml` (media del SK).

    Returns:
        `(block_model, resumen)`: los bloques con estimaciones (NaN donde no se estima) y
        diagnósticos de `KRIGING_COLUMNS`; el resumen con `SUMMARY_COLUMNS`, por dominio.
    """
    variable = config.variable
    names = _estimate_columns(variable)
    usable = composites[composites["estimable"] & composites[variable].notna()]
    by_domain = dict(tuple(usable.groupby("domain", sort=True)))
    fitted = domain_models(models, variable)
    offsets = discretization_offsets(config.block_size_m, config.discretization)
    block_size = float(np.prod(config.block_size_m))
    estimates = pd.DataFrame(np.nan, index=blocks.index, columns=list(KRIGING_COLUMNS))
    rows = []
    for domain in sorted(blocks["domain"].astype(str).unique()):
        mine = blocks["domain"].astype(str) == domain
        data = by_domain.get(domain, usable.iloc[:0])
        mean, cell = declustered_mean(data, variable, declustering)
        model = fitted.get(domain)
        if model is not None and not data.empty:
            holes = pd.factorize(data["hole_id"])[0].astype(np.int64)
            result = krige(
                data[list(COORDS)].to_numpy(dtype=np.float64),
                data[variable].to_numpy(dtype=np.float64),
                holes,
                blocks.loc[mine, ["x", "y", "z"]].to_numpy(dtype=np.float64),
                model,
                offsets,
                config.search,
                mean,
                batch=config.batch_blocks,
            )
            estimates.loc[mine, list(KRIGING_COLUMNS)] = result.to_numpy()
        part = estimates[mine]
        estimated = part["ok"].notna()
        rows.append(
            {
                "domain": domain,
                "has_model": model is not None,
                "blocks": int(mine.sum()),
                "estimated_blocks": int(estimated.sum()),
                "volume_m3": float(mine.sum()) * block_size,
                "composites": len(data),
                "composite_mean": float(data[variable].mean()) if len(data) else np.nan,
                "declustered_mean": mean,
                "decluster_cell_m": cell,
                "sk_mean_used": mean if model is not None else np.nan,
                "ok_mean": float(part["ok"].mean()),
                "sk_mean": float(part["sk"].mean()),
                "ok_negative": int((part["ok"] < 0).sum()),
                "sk_negative": int((part["sk"] < 0).sum()),
                "mean_samples": float(part.loc[estimated, "n_samples"].mean()),
                "mean_distance_m": float(part["mean_distance_m"].mean()),
                "mean_efficiency": float(part["efficiency"].mean()),
                "mean_slope": float(part["slope"].mean()),
            }
        )
    for column in ("n_samples", "n_octants", "n_holes"):
        estimates[column] = estimates[column].fillna(0).astype(np.int64)
    block_model = pd.concat(
        [blocks[list(BLOCK_COLUMNS)], estimates.rename(columns=names)], axis=1
    ).reset_index(drop=True)
    return block_model, pd.DataFrame(rows, columns=list(SUMMARY_COLUMNS))


def _n(value: float, digits: int = 0) -> str:
    """Número con espacio como separador de miles (— si es NaN)."""
    if not np.isfinite(value):
        return "—"
    return f"{value:,.{digits}f}".replace(",", " ")


def review_notes(summary: pd.DataFrame) -> list[str]:
    """Avisos del modelo de bloques por dominio.

    Args:
        summary: resumen de `estimate_domains`.

    Returns:
        Líneas Markdown (una por aviso, o una que dice que no hay avisos).
    """
    notes = []
    for r in summary.to_dict("records"):
        domain = str(r["domain"])
        blocks = int(r["blocks"])
        if not bool(r["has_model"]):
            notes.append(
                f"- {domain}: sin modelo de variograma ({_n(float(r['composites']))} compósitos, "
                f"muy pocos para la 4.1; media desagrupada {_n(float(r['declustered_mean']))}). "
                f"Sus {_n(blocks)} bloques quedan sin ley y los rajos los tratan como estéril."
            )
            continue
        missing = 1 - int(r["estimated_blocks"]) / blocks if blocks else 0.0
        if missing > UNESTIMATED_WARNING:
            notes.append(
                f"- {domain}: {100 * missing:.0f} % de los bloques sin estimar (menos de los "
                "compósitos mínimos dentro del elipsoide de búsqueda)."
            )
        for method in ("OK", "SK"):
            count = int(r[f"{method.lower()}_negative"])
            if count:
                notes.append(
                    f"- {domain}: {_n(count)} bloques con {method} negativo (pesos negativos "
                    "junto a leyes extremas); se dejan como salen y la 4.3 los revisa."
                )
        mean = float(r["declustered_mean"])
        if np.isfinite(mean) and mean > 0:
            difference = float(r["ok_mean"]) / mean - 1
            if abs(difference) > MEAN_DIFFERENCE_WARNING:
                notes.append(
                    f"- {domain}: la media OK difiere {100 * difference:+.0f} % de la "
                    "desagrupada; los bloques cubren todo el sólido (distancia media a las "
                    f"muestras {_n(float(r['mean_distance_m']))} m) y los compósitos se agrupan "
                    "donde hay ley. La validación global de la 4.3 lo revisa."
                )
    return notes or ["- Sin avisos."]


def build_kriging_report(summary: pd.DataFrame, config: KrigingConfig) -> str:
    """Reporte Markdown del modelo de bloques.

    Args:
        summary: resumen de `estimate_domains`.
        config: `configs/kriging.yaml`.

    Returns:
        Texto de `reports/estimacion.md`.
    """
    s = config.search
    bx, by, bz = config.block_size_m
    dx, dy, dz = config.discretization
    rows = []
    for r in summary.to_dict("records"):
        values = [
            _n(float(r["blocks"])),
            _n(float(r["estimated_blocks"])),
            _n(float(r["volume_m3"]) / 1e6, 1),
            _n(float(r["composites"])),
            _n(float(r["composite_mean"])),
            _n(float(r["declustered_mean"])),
            _n(float(r["ok_mean"])),
            _n(float(r["sk_mean"])),
            _n(float(r["mean_samples"]), 1),
            _n(float(r["mean_distance_m"])),
            _n(float(r["mean_efficiency"]), 2),
            _n(float(r["mean_slope"]), 2),
        ]
        rows.append(f"| {r['domain']} | " + " | ".join(values) + " |")
    sections = [
        "# Estimación por kriging (tarea 4.2)",
        f"> {DISCLAIMER}.",
        "## Método\n\n"
        f"Bloques de {bx:g} × {by:g} × {bz:g} m que dividen las celdas de los sólidos (3.2) y "
        "heredan su dominio. Cada dominio con modelo de variograma (4.1) se estima solo con sus "
        f"compósitos estimables (bordes duros), variable `{config.variable}`, por kriging "
        "ordinario (OK) y simple (SK) de bloque con código propio (núcleo numba). "
        f"Discretización {dx} × {dy} × {dz}. Búsqueda: elipsoide orientado como el variograma, "
        "con los alcances de la estructura más larga como radios (a lo sumo "
        f"{s.max_radius_m:g} m); entre los {s.candidates} candidatos más cercanos se toman a lo "
        f"sumo {s.max_per_octant} por octante, {s.max_per_hole} por sondaje y {s.max_samples} en "
        f"total; con menos de {s.min_samples} el bloque no se estima. La media del SK es la "
        "media desagrupada del dominio (celdas; la celda que minimiza la media). Validación en "
        "los tests: OK puntual igual a pykrige y OK / SK con anisotropía iguales a gstools. "
        "Por bloque se guardan además las varianzas, la eficiencia de kriging y la pendiente de "
        "regresión (insumos del QKNA de la 4.3).",
        "## Resumen por dominio\n\n"
        "Leyes en la unidad de la variable; medias de bloques sin ponderar (bloques iguales). "
        "Muestras, distancia media a ellas, eficiencia y pendiente: medias por bloque. La "
        "eficiencia es negativa en bloques lejos de los datos (extrapolación): la clasificación "
        "(Fase 6) y el QKNA (4.3) usan esa información.\n\n"
        "| Dominio | Bloques | Estimados | Volumen (Mm³) | Compósitos | Media comp. | "
        "Media desagr. | Media OK | Media SK | Muestras | Distancia (m) | Eficiencia | "
        "Pendiente |\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n" + "\n".join(rows),
        "## Revisión\n\n"
        "La página **Estimación** de la web muestra plantas y secciones del modelo con los "
        "compósitos encima. Avisos:\n\n" + "\n".join(review_notes(summary)),
    ]
    return "\n\n".join(sections) + "\n"


def write_kriging(root: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Lee las entradas gold, estima el modelo de bloques y escribe tablas y reporte.

    Args:
        root: raíz del repositorio.

    Returns:
        `(block_model, resumen)`.

    Raises:
        FileNotFoundError: si falta alguna tabla de entrada.
    """
    project = load_project_config(root / "configs" / "project.yaml")
    composites_config = load_composites_config(root / "configs" / "composites.yaml")
    config = load_kriging_config(root / "configs" / "kriging.yaml")
    solids = load_solids_config(root / "configs" / "solids.yaml")
    declustering = load_eda_config(root / "configs" / "eda.yaml").declustering
    gold = project.paths.resolve("gold", root)
    name = composites_config.table_name(composites_config.default_length_m)
    sources = {
        "make composites": gold / f"{name}.parquet",
        "make variography": gold / "variogram_models.parquet",
        "make solids": gold / "domain_cells.parquet",
    }
    for command, path in sources.items():
        if not path.is_file():
            raise FileNotFoundError(f"falta {path}: corre antes `{command}`")
    _, blocks = blocks_from_cells(
        pd.read_parquet(sources["make solids"]), solids.cell_m, config.block_size_m
    )
    block_model, summary = estimate_domains(
        pd.read_parquet(sources["make composites"]),
        pd.read_parquet(sources["make variography"]),
        blocks,
        config,
        declustering,
    )
    write_parquet_atomic(block_model, gold / f"{BLOCK_TABLE}.parquet")
    write_parquet_atomic(summary, gold / f"{SUMMARY_TABLE}.parquet")
    reports = project.paths.resolve("reports", root)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_kriging_report(summary, config), encoding="utf-8", newline="\n"
    )
    return block_model, summary


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make kriging`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una entrada.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.geostats.kriging_io",
        description="Modelo de bloques por OK y SK → block_model + reports/estimacion.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        block_model, summary = write_kriging(root)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    estimated = int(summary["estimated_blocks"].sum())
    print(
        f"kriging: {_n(estimated)} de {_n(len(block_model))} bloques estimados, "
        f"reporte en reports/{REPORT_NAME}"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
