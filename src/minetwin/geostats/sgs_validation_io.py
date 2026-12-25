"""Validación de las realizaciones SGS: tablas gold y reporte (tarea 5.2).

Entradas (gold): `block_model`, `composites_<L>m` del largo principal, `variogram_models` y
`variogram_experimental` (4.1, el experimental de normal scores de los datos). Por dominio con
modelo, se vuelve a simular a soporte de nodo con la preparación de la 5.1 y se comparan:

- el histograma de normal scores con N(0, 1) y el de leyes con la distribución desagrupada;
- los variogramas experimentales de las realizaciones con el modelo y con los datos.

Salidas: gold `sgs_validation_histogram`, `sgs_validation_variogram`, `sgs_validation_summary` y
`reports/sgs_validation.md`.
"""

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

from minetwin.config import (
    DeclusteringConfig,
    KrigingConfig,
    SgsConfig,
    VariographyConfig,
    find_project_root,
    load_composites_config,
    load_eda_config,
    load_kriging_config,
    load_project_config,
    load_sgs_config,
    load_variography_config,
)
from minetwin.geostats.declustering import cell_declustering_weights
from minetwin.geostats.indicator import weighted_quantile
from minetwin.geostats.kriging_io import COORDS, declustered_mean, domain_models, grade_prefix
from minetwin.geostats.sgs import back_transform, simulate, unit_sill
from minetwin.geostats.sgs_io import prepare_domain
from minetwin.geostats.sgs_validation import (
    HISTOGRAM_COLUMNS,
    VARIOGRAM_COLUMNS,
    histogram_stats,
    principal_directions,
    reproduction_error,
    variogram_reproduction,
)
from minetwin.geostats.validation import nearest_values
from minetwin.io.parquet import write_parquet_atomic
from minetwin.utils.seeds import derive_seed

HISTOGRAM_TABLE: Final = "sgs_validation_histogram"
VARIOGRAM_TABLE: Final = "sgs_validation_variogram"
SUMMARY_TABLE: Final = "sgs_validation_summary"
TABLES: Final = (HISTOGRAM_TABLE, VARIOGRAM_TABLE, SUMMARY_TABLE)
REPORT_NAME: Final = "sgs_validation.md"
DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"
REFERENCE: Final = -1
"""`realization` de la fila de referencia (N(0, 1) o la distribución desagrupada de los datos)."""
SUMMARY_COLUMNS: Final = (
    "domain",
    "nodes",
    "realizations",
    "ns_mean",
    "ns_variance",
    "grade_mean_sim",
    "grade_mean_data",
    "grade_mean_nn",
    "grade_p90_sim",
    "grade_p90_data",
    "variogram_error",
)
"""Por dominio: nodos y realizaciones, media y varianza de los normal scores simulados (media
entre realizaciones), media y P90 de las leyes simuladas y de los datos desagrupados, media del
vecino más cercano de cada bloque (unidad de la ley) y error de reproducción del variograma
(fracción de la meseta)."""
DIRECTIONS: Final = ("mayor", "menor", "vertical")


@dataclass(frozen=True)
class SgsValidationResult:
    """Tablas de la validación de la SGS.

    Attributes:
        histogram: `HISTOGRAM_COLUMNS` con `domain` y `space` (`ns` o `grade`); la referencia
            tiene `realization` = `REFERENCE`.
        variogram: `VARIOGRAM_COLUMNS` con `domain` y `gamma_data` (experimental de los datos).
        summary: `SUMMARY_COLUMNS`.
    """

    histogram: pd.DataFrame
    variogram: pd.DataFrame
    summary: pd.DataFrame


def build_sgs_validation(
    blocks: pd.DataFrame,
    composites: pd.DataFrame,
    models: pd.DataFrame,
    experimental: pd.DataFrame,
    kriging: KrigingConfig,
    variography: VariographyConfig,
    config: SgsConfig,
    declustering: DeclusteringConfig,
    seed: int,
) -> SgsValidationResult:
    """Valida la SGS por dominio a soporte de nodo.

    Args:
        blocks: gold `block_model`.
        composites: compósitos del largo principal (se usan los estimables con ley).
        models: gold `variogram_models`.
        experimental: gold `variogram_experimental` (4.1).
        kriging: `configs/kriging.yaml`.
        variography: `configs/variography.yaml` (clases y direcciones).
        config: `configs/sgs.yaml` (incluida `validation`).
        declustering: desagrupamiento de `configs/eda.yaml`.
        seed: semilla del proyecto.

    Returns:
        Tablas de la validación (vacías con sus columnas sin dominios con modelo).
    """
    from scipy.stats import norm

    variable = kriging.variable
    ns_variable = variography.normal_score_variable
    ok_column = f"{grade_prefix(variable)}_ok"
    usable = composites[composites["estimable"] & composites[variable].notna()]
    ns_models = domain_models(models, ns_variable)
    v = config.validation
    histograms, variograms, rows = [], [], []
    estimated = blocks[blocks[ok_column].notna()]
    for domain, mine in estimated.groupby("domain", sort=True):
        name = str(domain)
        data = usable[usable["domain"] == name]
        if name not in ns_models or data.empty:
            continue
        model = unit_sill(ns_models[name])  # el que usa la simulación
        rng = np.random.default_rng(derive_seed(seed, "sgs-validation", name))
        setup = prepare_domain(data, mine, variable, kriging, config, declustering, rng)
        sims = simulate(
            setup.nodes,
            setup.known,
            setup.fixed,
            model,
            v.realizations,
            config.max_neighbors,
            config.max_offsets,
            kriging.search.max_radius_m,
            rng,
        ).astype(np.float64)
        # Solo los nodos de los bloques: los de datos fuera de ellos condicionan, no son modelo.
        mine_nodes = setup.nodes.block >= 0
        sims, node_xyz = sims[:, mine_nodes], setup.nodes.xyz[mine_nodes]
        grades = back_transform(sims.ravel(), setup.table).reshape(sims.shape)
        ns_stats = histogram_stats(sims)
        grade_stats = histogram_stats(grades)
        reference_ns = pd.DataFrame(
            [[REFERENCE, 0.0, 1.0, *np.asarray(norm.ppf([0.1, 0.5, 0.9]), dtype=np.float64)]],
            columns=list(HISTOGRAM_COLUMNS),
        )
        data_grades = data[variable].to_numpy(dtype=np.float64)
        _, cell = declustered_mean(data, variable, declustering)
        weights = cell_declustering_weights(
            data[list(COORDS)].to_numpy(dtype=np.float64),
            (data["depth_to"] - data["depth_from"]).to_numpy(dtype=np.float64),
            cell,
            n_offsets=declustering.n_offsets,
            anisotropy_z=declustering.anisotropy_z,
        )
        mean = float(np.average(data_grades, weights=weights))
        variance = float(np.average((data_grades - mean) ** 2, weights=weights))
        quantiles = weighted_quantile(data_grades, weights, np.array([0.1, 0.5, 0.9]))
        reference_grade = pd.DataFrame(
            [[REFERENCE, mean, variance, *quantiles]], columns=list(HISTOGRAM_COLUMNS)
        )
        histograms += [
            pd.concat([reference_ns, ns_stats]).assign(domain=name, space="ns"),
            pd.concat([reference_grade, grade_stats]).assign(domain=name, space="grade"),
        ]
        take = min(v.sample_nodes, len(node_xyz))
        sample = np.sort(rng.choice(len(node_xyz), size=take, replace=False))
        table = variogram_reproduction(
            node_xyz[sample],
            sims[:, sample],
            principal_directions(model.azimuth_deg, variography.directions),
            variography.lag_m,
            variography.max_lag_m,
            model,
        )
        reference = experimental[
            (experimental["domain"] == name)
            & (experimental["variable"] == ns_variable)
            & experimental["direction"].isin(DIRECTIONS)
        ][["direction", "lag", "gamma"]].rename(columns={"gamma": "gamma_data"})
        variograms.append(
            table.merge(reference, on=["direction", "lag"], how="left").assign(domain=name)
        )
        rows.append(
            {
                "domain": name,
                "nodes": len(node_xyz),
                "realizations": v.realizations,
                "ns_mean": float(ns_stats["mean"].mean()),
                "ns_variance": float(ns_stats["variance"].mean()),
                "grade_mean_sim": float(grade_stats["mean"].mean()),
                "grade_mean_data": mean,
                "grade_mean_nn": float(
                    nearest_values(
                        data[list(COORDS)].to_numpy(dtype=np.float64),
                        data_grades,
                        mine[["x", "y", "z"]].to_numpy(dtype=np.float64),
                    ).mean()
                ),
                "grade_p90_sim": float(grade_stats["p90"].mean()),
                "grade_p90_data": float(quantiles[2]),
                "variogram_error": reproduction_error(
                    table, model.total_sill, variography.min_pairs
                ),
            }
        )
    hist_columns = ["domain", "space", *HISTOGRAM_COLUMNS]
    var_columns = ["domain", *VARIOGRAM_COLUMNS, "gamma_data"]
    return SgsValidationResult(
        pd.concat(histograms, ignore_index=True)[hist_columns]
        if histograms
        else pd.DataFrame(columns=hist_columns),
        pd.concat(variograms, ignore_index=True)[var_columns]
        if variograms
        else pd.DataFrame(columns=var_columns),
        pd.DataFrame(rows, columns=list(SUMMARY_COLUMNS)),
    )


def _n(value: float, digits: int = 0) -> str:
    """Número con espacio como separador de miles (— si es NaN)."""
    if not np.isfinite(value):
        return "—"
    return f"{value:,.{digits}f}".replace(",", " ")


def review_notes(result: SgsValidationResult, config: SgsConfig) -> list[str]:
    """Avisos de la validación.

    Args:
        result: salida de `build_sgs_validation`.
        config: `configs/sgs.yaml`.

    Returns:
        Líneas Markdown (una por aviso, o una que dice que no hay avisos).
    """
    v = config.validation
    low, high = v.variance_band
    notes = []
    for r in result.summary.to_dict("records"):
        domain = str(r["domain"])
        mean, variance = float(r["ns_mean"]), float(r["ns_variance"])
        if abs(mean) > v.max_abs_mean:
            notes.append(f"- {domain}: media de los normal scores simulados {mean:+.2f} (≈ 0).")
        if not low <= variance <= high:
            notes.append(
                f"- {domain}: varianza de los normal scores simulados {variance:.2f} (≈ 1)."
            )
        grade = float(r["grade_mean_sim"])
        bounds = sorted((float(r["grade_mean_nn"]), float(r["grade_mean_data"])))
        if grade < bounds[0] * (1 - v.max_mean_deviation) or grade > bounds[1] * (
            1 + v.max_mean_deviation
        ):
            notes.append(
                f"- {domain}: ley media simulada {_n(grade)} fuera del rango entre el vecino más "
                f"cercano y los datos desagrupados ({_n(bounds[0])}–{_n(bounds[1])}, ±"
                f"{100 * v.max_mean_deviation:.0f} %)."
            )
        error = float(r["variogram_error"])
        if np.isfinite(error) and error > v.max_variogram_error:
            notes.append(
                f"- {domain}: error de reproducción del variograma {error:.2f} de la meseta "
                f"(tolerancia {v.max_variogram_error:g})."
            )
    return notes or ["- Sin avisos."]


def build_sgs_validation_report(result: SgsValidationResult, config: SgsConfig) -> str:
    """Reporte Markdown de la validación de la SGS.

    Args:
        result: salida de `build_sgs_validation`.
        config: `configs/sgs.yaml`.

    Returns:
        Texto de `reports/sgs_validation.md`.
    """
    v = config.validation
    rows = "\n".join(
        f"| {r['domain']} | {_n(float(r['nodes']))} | {float(r['ns_mean']):+.3f} | "
        f"{float(r['ns_variance']):.3f} | {_n(float(r['grade_mean_sim']))} | "
        f"{_n(float(r['grade_mean_data']))} | {_n(float(r['grade_mean_nn']))} | "
        f"{_n(float(r['grade_p90_sim']))} | "
        f"{_n(float(r['grade_p90_data']))} | {float(r['variogram_error']):.3f} |"
        for r in result.summary.to_dict("records")
    )
    sections = [
        "# Validación de las realizaciones SGS (tarea 5.2)",
        f"> {DISCLAIMER}.",
        "## Método\n\n"
        f"Por dominio se vuelven a simular {v.realizations} realizaciones a soporte de nodo con "
        "la misma preparación y núcleo de la 5.1 (semilla propia): el promedio a bloque reduce "
        "la varianza y no sirve para ver la reproducción. Histograma: media, varianza y P10 / "
        "P50 / P90 de los normal scores de todos los nodos frente a N(0, 1), y de las leyes "
        "frente a la distribución desagrupada de los compósitos. Variograma: en "
        f"{_n(v.sample_nodes)} nodos al azar por dominio, experimentales mayor, menor y "
        "vertical con las clases y tolerancias de la 4.1, frente al modelo de normal scores "
        "(reescalado a meseta 1, como en la simulación) y al experimental de los datos. "
        "Error = Σ N |γ_sim − γ_modelo| / (Σ N · meseta).",
        "## Resumen por dominio\n\n"
        "Normal scores: medias entre realizaciones (esperadas 0 y 1). Leyes en la unidad de la "
        "variable: simuladas (media entre realizaciones) frente a los datos desagrupados, la "
        "distribución que la SGS toma como referencia, y al vecino más cercano de cada bloque, "
        "que cubre el mismo volumen que el modelo.\n\n"
        "| Dominio | Nodos | Media ns | Varianza ns | Media sim. | Media datos | Media vecino | "
        "P90 sim. | P90 datos | Error variograma |\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n" + rows,
        "## Avisos\n\nLa página **Simulación** de la web grafica la reproducción del variograma "
        "por dirección con la banda entre realizaciones.\n\n"
        + "\n".join(review_notes(result, config))
        + "\n\nUna media de normal scores algo distinta de 0 viene de los datos que condicionan "
        "(sondajes concentrados en zonas ricas o pobres) y la asimetría de las leyes la amplifica: "
        "un corrimiento chico puede mover la ley media más que la banda entre realizaciones.",
    ]
    return "\n\n".join(sections) + "\n"


def write_sgs_validation(root: Path) -> SgsValidationResult:
    """Lee las entradas gold, valida la SGS y escribe tablas y reporte.

    Args:
        root: raíz del repositorio.

    Returns:
        Tablas de la validación.

    Raises:
        FileNotFoundError: si falta alguna tabla de entrada.
    """
    project = load_project_config(root / "configs" / "project.yaml")
    composites_config = load_composites_config(root / "configs" / "composites.yaml")
    kriging = load_kriging_config(root / "configs" / "kriging.yaml")
    variography = load_variography_config(root / "configs" / "variography.yaml")
    config = load_sgs_config(root / "configs" / "sgs.yaml")
    declustering = load_eda_config(root / "configs" / "eda.yaml").declustering
    gold = project.paths.resolve("gold", root)
    name = composites_config.table_name(composites_config.default_length_m)
    sources = {
        "blocks": (gold / "block_model.parquet", "make kriging"),
        "composites": (gold / f"{name}.parquet", "make composites"),
        "models": (gold / "variogram_models.parquet", "make variography"),
        "experimental": (gold / "variogram_experimental.parquet", "make variography"),
    }
    for path, command in sources.values():
        if not path.is_file():
            raise FileNotFoundError(f"falta {path}: corre antes `{command}`")
    frames = {key: pd.read_parquet(path) for key, (path, _) in sources.items()}
    result = build_sgs_validation(
        frames["blocks"],
        frames["composites"],
        frames["models"],
        frames["experimental"],
        kriging,
        variography,
        config,
        declustering,
        project.seed,
    )
    for table_name, frame in zip(
        TABLES, (result.histogram, result.variogram, result.summary), strict=True
    ):
        write_parquet_atomic(frame, gold / f"{table_name}.parquet")
    reports = project.paths.resolve("reports", root)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_sgs_validation_report(result, config), encoding="utf-8", newline="\n"
    )
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make sgs-validation`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una entrada.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.geostats.sgs_validation_io",
        description="Validación de la SGS → sgs_validation_* + reports/sgs_validation.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        result = write_sgs_validation(root)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"validación SGS: {len(result.summary)} dominios, reporte en reports/{REPORT_NAME}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
