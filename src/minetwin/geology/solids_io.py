"""Sólidos de dominio: tabla gold, archivos VTK y reporte (tarea 3.2).

Entrada: gold `intervals_merged` (muestras con dominio litológico y punto medio en 3D), agrupada en
dominios de estimación (`configs/domains.yaml`). Modelo: `minetwin.geology.implicit` con
`configs/solids.yaml`. Salidas:

- `data/03_gold/solids/<DOM>.vtk`: un sólido cerrado por dominio (VTK legacy, m y msnm).
- gold `domain_solids`: volumen, tamaño de malla, muestras y aciertos de la validación por
  plataformas.
- gold `domain_cells`: la partición en celdas (índices, centro y dominio de cada celda modelada),
  que el modelo de bloques (4.2) usa para asignar el dominio de cada bloque.
- `reports/solidos.md`.
"""

import argparse
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

from minetwin.config import (
    DomainsConfig,
    SolidsConfig,
    find_project_root,
    load_domains_config,
    load_project_config,
    load_solids_config,
)
from minetwin.drillholes.merged import estimation_intervals
from minetwin.geology.domain_validation import assign_estimation_domains
from minetwin.geology.implicit import COORDS, SolidsResult, build_solids
from minetwin.io.parquet import write_parquet_atomic
from minetwin.io.vtk import write_vtk_polydata
from minetwin.utils.seeds import derive_seed

TABLE: Final = "domain_solids"
CELLS_TABLE: Final = "domain_cells"
SOLIDS_DIR: Final = "solids"
REPORT_NAME: Final = "solidos.md"
DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"
_COLUMNS: Final = ("hole_id", "depth_from", "depth_to", "domain", *COORDS)


def solid_samples(merged: pd.DataFrame, domains: DomainsConfig) -> pd.DataFrame:
    """Muestras para modelar: dominio de estimación y punto medio; sin los tramos sin litología.

    Args:
        merged: gold `intervals_merged` (`domain` litológico; m, msnm).
        domains: agrupación de `configs/domains.yaml`.

    Returns:
        `hole_id`, `depth_from`, `depth_to`, `domain` (código de estimación), `x_mid`, `y_mid`,
        `z_mid`.
    """
    grouped = assign_estimation_domains(merged, domains)
    logged = grouped[grouped["domain"].notna()]
    return logged[list(_COLUMNS)].reset_index(drop=True)


def _n(value: float, digits: int = 0) -> str:
    """Número con espacio como separador de miles."""
    return f"{value:,.{digits}f}".replace(",", " ")


def _pct(value: float) -> str:
    return "—" if np.isnan(value) else f"{100 * value:.1f} %"


def _domain_rows(summary: pd.DataFrame) -> list[str]:
    rows = []
    for r in summary.to_dict("records"):
        rows.append(
            f"| {r['domain']} | {_n(float(r['volume_m3']) / 1e6, 2)} | {_n(int(r['faces']))} | "
            f"{_n(int(r['samples']))} | {_n(float(r['sample_m']))} | "
            f"{_pct(float(r['cv_accuracy']))} | {_pct(float(r['nn_accuracy']))} |"
        )
    return rows


def _versus(difference: float) -> str:
    """Comparación con la línea base; menos de un punto porcentual es un empate."""
    if abs(difference) < 0.01:
        return "empata"
    return "supera" if difference > 0 else "queda bajo"


def _notes(summary: pd.DataFrame, overall: dict[str, float]) -> list[str]:
    notes = []
    if overall["folds"] >= 2:
        weighted = overall["cv_accuracy"] - overall["nn_accuracy"]
        balanced = overall["cv_balanced"] - overall["nn_balanced"]
        notes.append(
            f"- Ponderado por metros, el modelo {_versus(weighted)} al vecino más cercano "
            f"({weighted * 100:+.1f} puntos); en el promedio por dominio {_versus(balanced)} "
            f"({balanced * 100:+.1f} puntos). El acierto por metros lo domina el dominio con más "
            "metros."
        )
    for r in summary.to_dict("records"):
        model, nearest = float(r["cv_accuracy"]), float(r["nn_accuracy"])
        if int(r["samples"]) == 0:
            notes.append(f"- {r['domain']}: sin muestras; no tiene sólido.")
        elif model < nearest:
            notes.append(
                f"- {r['domain']}: el modelo acierta menos que el vecino más cercano "
                f"({_pct(model)} frente a {_pct(nearest)}); "
                "el sólido suaviza un dominio de cuerpos chicos o dispersos."
            )
    notes.append(
        "- El acierto de cada dominio es la fracción de sus metros que el modelo predice bien "
        "(sensibilidad); no mide cuánto se predice el dominio donde no está."
    )
    return notes


def _validation_text(overall: dict[str, float], config: SolidsConfig) -> str:
    if overall["folds"] < 2:
        return "No hay plataformas ni muestras suficientes para validar el modelo."
    return (
        f"Los sondajes se agrupan en {_n(overall['pads'])} plataformas (collares a "
        f"{config.pad_m:g} m o menos, de forma transitiva) y las plataformas se reparten en "
        f"{overall['folds']:.0f} grupos; cada grupo se predice con un modelo ajustado sin él "
        "(GroupKFold). Agrupar por plataforma evita que sondajes en abanico desde un mismo collar, "
        "con muestras casi coincidentes, queden a ambos lados de la validación. El acierto es la "
        "fracción de metros cuyo dominio predicho coincide con el logueado; el balanceado es el "
        "promedio simple del acierto de cada dominio. La línea base es el vecino más cercano: la "
        "roca de la muestra más próxima de otro grupo.\n\n"
        f"- Acierto del modelo: **{_pct(overall['cv_accuracy'])}** "
        f"(balanceado {_pct(overall['cv_balanced'])}).\n"
        f"- Acierto del vecino más cercano: {_pct(overall['nn_accuracy'])} "
        f"(balanceado {_pct(overall['nn_balanced'])})."
    )


def build_solids_report(result: SolidsResult, config: SolidsConfig) -> str:
    """Reporte Markdown de los sólidos de dominio.

    Args:
        result: salida de `build_solids`.
        config: parámetros usados (`configs/solids.yaml`).

    Returns:
        Texto del reporte (`reports/solidos.md`).
    """
    overall = result.overall
    nx, ny, nz = result.grid.shape
    sections = [
        "# Sólidos de dominio (tarea 3.2)",
        f"> {DISCLAIMER}.",
        "## Método\n\n"
        "Para cada muestra y dominio de estimación se mide la distancia, a lo largo del sondaje, "
        "al contacto más cercano de ese dominio: negativa adentro, positiva afuera y truncada en "
        f"±{config.cap_m:g} m. Cada campo se interpola con una RBF local "
        f"(núcleo `{config.kernel}`, {config.neighbors} vecinos, suavizado {config.smoothing:g} m) "
        f"en una grilla de celdas de {config.cell_m:g} m ({nx} × {ny} × {nz}). En cada celda "
        "gana el dominio de menor distancia, así que los sólidos no se traslapan. Solo se modelan "
        f"las celdas a menos de {config.mask_m:g} m de una muestra. Las superficies salen por "
        f"marching cubes, se suavizan con {config.mesh_smoothing} pasadas de Taubin (solo visual: "
        "los volúmenes salen de las celdas) y se exportan a VTK "
        "(`data/03_gold/solids/<DOM>.vtk`).",
        "## Validación por plataformas\n\n" + _validation_text(overall, config) + "\n"
        f"- Volumen modelado: {_n(overall['modelled_m3'] / 1e6, 1)} Mm³ "
        f"({_n(overall['cells'])} celdas).",
        "## Sólidos por dominio\n\n"
        "| Dominio | Volumen (Mm³) | Triángulos | Muestras | Metros | Acierto modelo | "
        "Acierto vecino |\n|---|---:|---:|---:|---:|---:|---:|\n"
        + "\n".join(_domain_rows(result.summary)),
        "## Observaciones\n\n" + "\n".join(_notes(result.summary, overall)),
    ]
    return "\n\n".join(sections) + "\n"


def write_domain_solids(root: Path) -> SolidsResult:
    """Lee `intervals_merged`, modela los sólidos y escribe VTK, tabla gold y reporte.

    Args:
        root: raíz del repositorio.

    Returns:
        Resultado del modelamiento.

    Raises:
        FileNotFoundError: si falta `intervals_merged`.
    """
    project = load_project_config(root / "configs" / "project.yaml")
    domains = load_domains_config(root / "configs" / "domains.yaml")
    config = load_solids_config(root / "configs" / "solids.yaml")
    gold = project.paths.resolve("gold", root)
    source = gold / "intervals_merged.parquet"
    if not source.is_file():
        raise FileNotFoundError(f"falta {source}: corre antes la tarea 2.2 (intervals_merged)")
    samples = solid_samples(estimation_intervals(pd.read_parquet(source)), domains)
    seed = derive_seed(project.seed, "solids", "cv")
    result = build_solids(samples, list(domains.estimation_domains), config, seed)

    folder = gold / SOLIDS_DIR
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for domain, mesh in result.meshes.items():
        if mesh.n_faces:
            write_vtk_polydata(
                mesh, folder / f"{domain}.vtk", f"minetwin solido de dominio {domain}"
            )
    write_parquet_atomic(result.summary, gold / f"{TABLE}.parquet")
    write_parquet_atomic(result.cells, gold / f"{CELLS_TABLE}.parquet")
    reports = project.paths.resolve("reports", root)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_solids_report(result, config), encoding="utf-8", newline="\n"
    )
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make solids`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta `intervals_merged`.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.geology.solids_io",
        description="Sólidos de dominio → data/03_gold/solids + reports/solidos.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        result = write_domain_solids(root)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    built = sum(1 for mesh in result.meshes.values() if mesh.n_faces)
    print(
        f"sólidos: {built} dominios, acierto por plataformas "
        f"{_pct(result.overall['cv_accuracy'])}, reporte en reports/{REPORT_NAME}"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
