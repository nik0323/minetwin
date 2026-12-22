"""Kriging de indicadores de la mediana por dominio: tablas gold y reporte (tarea 4.4).

Entradas (gold): `block_model` (bloques y dominios con OK, 4.2), `composites_<L>m` del largo
principal y `variogram_models` (4.1, para la dirección mayor de los normal scores). Por dominio
con bloques estimados:

1. cortes en cuantiles desagrupados (`minetwin.geostats.indicator.ik_cutoffs`);
2. variograma del indicador del corte más cercano a la mediana, con la maquinaria de la 4.1;
3. OK de bloque de todos los indicadores con los mismos pesos (`krige_columns`);
4. relaciones de orden, E-type y probabilidad de superar la ley de corte del proyecto.

Salidas: gold `ik_cutoffs`, `ik_variograms`, `block_model_ik`, `ik_summary` y `reports/ik.md`.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

from minetwin.config import (
    DeclusteringConfig,
    IkConfig,
    KrigingConfig,
    VariographyConfig,
    find_project_root,
    load_composites_config,
    load_contrast_config,
    load_eda_config,
    load_ik_config,
    load_kriging_config,
    load_project_config,
    load_variography_config,
)
from minetwin.geostats.declustering import cell_declustering_weights
from minetwin.geostats.indicator import (
    class_means,
    correct_order,
    declustered_cdf,
    etype,
    ik_cutoffs,
    indicators,
    median_cutoff_index,
    prob_above,
)
from minetwin.geostats.kriging import discretization_offsets, krige_columns
from minetwin.geostats.kriging_io import COORDS, declustered_mean, domain_models, grade_prefix
from minetwin.geostats.variography_io import model_domain
from minetwin.io.parquet import write_parquet_atomic

CUTOFFS_TABLE: Final = "ik_cutoffs"
VARIOGRAMS_TABLE: Final = "ik_variograms"
BLOCK_TABLE: Final = "block_model_ik"
SUMMARY_TABLE: Final = "ik_summary"
TABLES: Final = (CUTOFFS_TABLE, VARIOGRAMS_TABLE, BLOCK_TABLE, SUMMARY_TABLE)
REPORT_NAME: Final = "ik.md"
DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"
CUTOFF_COLUMNS: Final = ("domain", "k", "cutoff", "cdf", "class_mean", "median")
"""Cortes por dominio: índice (1…K), corte y media de la clase bajo él (unidad de la ley),
probabilidad desagrupada y si es el corte de la mediana; la media de la cola va en `k = K + 1`
con corte NaN."""
VARIOGRAM_COLUMNS: Final = ("domain", "cutoff", "cdf", "variance", "nugget", "model_json")
SUMMARY_COLUMNS: Final = (
    "domain",
    "cutoffs",
    "blocks",
    "ok_mean",
    "etype_mean",
    "order_corrected",
    "mean_correction",
    "mean_prob_above",
    "volume_above_ok_m3",
    "volume_above_ik_m3",
)
"""Resumen por dominio: cortes distintos, bloques estimados, medias OK y E-type (unidad de la
ley), fracción de bloques con relaciones de orden corregidas y corrección media (probabilidad),
probabilidad media de superar la ley de corte y volumen sobre la ley de corte (m³): bloques con
OK sobre el corte y Σ P(Z > corte) · volumen del bloque."""
ORDER_WARNING: Final = 0.25
"""Fracción de bloques con relaciones de orden corregidas sobre la que se avisa."""


@dataclass(frozen=True)
class IkResult:
    """Tablas del kriging de indicadores.

    Attributes:
        cutoffs: `CUTOFF_COLUMNS`.
        variograms: `VARIOGRAM_COLUMNS`, uno por dominio.
        blocks: un bloque por fila (`i`, `j`, `k`, `x`, `y`, `z`, `domain`, `cdf_1…cdf_K`,
            E-type, probabilidad sobre el corte y si se corrigió el orden).
        summary: `SUMMARY_COLUMNS`.
    """

    cutoffs: pd.DataFrame
    variograms: pd.DataFrame
    blocks: pd.DataFrame
    summary: pd.DataFrame


def build_ik(
    blocks: pd.DataFrame,
    composites: pd.DataFrame,
    models: pd.DataFrame,
    kriging: KrigingConfig,
    variography: VariographyConfig,
    config: IkConfig,
    declustering: DeclusteringConfig,
    cutoff_ppb: float,
) -> IkResult:
    """Kriging de indicadores de la mediana de los bloques estimados por OK.

    Args:
        blocks: gold `block_model`.
        composites: compósitos del largo principal (se usan los estimables con ley).
        models: gold `variogram_models` (dirección mayor de los normal scores).
        kriging: `configs/kriging.yaml` (variable, vecindario y discretización).
        variography: `configs/variography.yaml` (ajuste del variograma del indicador).
        config: `configs/ik.yaml`.
        declustering: desagrupamiento de `configs/eda.yaml`.
        cutoff_ppb: ley de corte del proyecto (unidad de la ley).

    Returns:
        Tablas del IK; bloques sin IK con NaN.
    """
    variable = kriging.variable
    prefix = grade_prefix(variable)
    ok_column = f"{prefix}_ok"
    etype_column = f"{prefix}_ik_etype"
    usable = composites[composites["estimable"] & composites[variable].notna()]
    grade_models = domain_models(models, variable)
    ns_models = domain_models(models, variography.normal_score_variable)
    offsets = discretization_offsets(kriging.block_size_m, kriging.discretization)
    block_volume = float(np.prod(kriging.block_size_m))
    k_max = len(config.probabilities)
    cdf_columns = [f"cdf_{k}" for k in range(1, k_max + 1)]
    out = blocks[["i", "j", "k", "x", "y", "z", "domain"]].copy()
    for column in [*cdf_columns, etype_column, "prob_above_cutoff"]:
        out[column] = np.nan
    out["order_corrected"] = False
    cut_rows, variogram_rows, summary_rows = [], [], []
    estimated = blocks[blocks[ok_column].notna()]
    for domain, mine in estimated.groupby("domain", sort=True):
        name = str(domain)
        data = usable[usable["domain"] == name]
        if name not in grade_models or data.empty:
            continue
        xyz = data[list(COORDS)].to_numpy(dtype=np.float64)
        values = data[variable].to_numpy(dtype=np.float64)
        _, cell = declustered_mean(data, variable, declustering)
        weights = cell_declustering_weights(
            xyz,
            (data["depth_to"] - data["depth_from"]).to_numpy(dtype=np.float64),
            cell,
            n_offsets=declustering.n_offsets,
            anisotropy_z=declustering.anisotropy_z,
        )
        cutoffs = ik_cutoffs(
            values, weights, config.probabilities, config.tie_fraction, config.min_gap
        )
        ind = indicators(values, cutoffs)
        cdf_data = declustered_cdf(values, weights, cutoffs)
        median = median_cutoff_index(cdf_data)
        means = class_means(values, weights, cutoffs)
        azimuth = ns_models[name].azimuth_deg if name in ns_models else None
        fitted = model_domain(
            data.assign(_ind=ind[:, median]),
            name,
            f"ind_{cutoffs[median]:g}",
            "_ind",
            variography,
            major_azimuth_deg=azimuth,
        )
        variogram_rows.append(
            {
                "domain": name,
                "cutoff": float(cutoffs[median]),
                "cdf": float(cdf_data[median]),
                "variance": fitted.variance,
                "nugget": fitted.model.nugget,
                "model_json": json.dumps(fitted.model.to_dict()),
            }
        )
        for k, cutoff in enumerate(cutoffs):
            cut_rows.append(
                {
                    "domain": name,
                    "k": k + 1,
                    "cutoff": float(cutoff),
                    "cdf": float(cdf_data[k]),
                    "class_mean": float(means[k]),
                    "median": k == median,
                }
            )
        cut_rows.append(
            {
                "domain": name,
                "k": len(cutoffs) + 1,
                "cutoff": np.nan,
                "cdf": 1.0,
                "class_mean": float(means[-1]),
                "median": False,
            }
        )
        holes = pd.factorize(data["hole_id"])[0].astype(np.int64)
        centres = mine[["x", "y", "z"]].to_numpy(dtype=np.float64)
        _, raw = krige_columns(
            xyz, ind, holes, centres, fitted.model, offsets, kriging.search, kriging.batch_blocks
        )
        done = np.isfinite(raw).all(axis=1)
        cdf, changed = correct_order(raw)
        expected = etype(cdf, means)
        above = prob_above(cdf, cutoffs, cutoff_ppb, values, weights)
        rows = mine.index
        out.loc[rows, cdf_columns[: len(cutoffs)]] = cdf
        out.loc[rows, etype_column] = np.where(done, expected, np.nan)
        out.loc[rows, "prob_above_cutoff"] = np.where(done, above, np.nan)
        out.loc[rows, "order_corrected"] = changed & done
        correction = np.nan_to_num(np.abs(cdf - raw), nan=0.0).max(axis=1)
        ok = mine[ok_column].to_numpy(dtype=np.float64)[done]  # los mismos bloques que el IK
        summary_rows.append(
            {
                "domain": name,
                "cutoffs": len(cutoffs),
                "blocks": int(done.sum()),
                "ok_mean": float(ok.mean()) if done.any() else np.nan,
                "etype_mean": float(np.nanmean(np.where(done, expected, np.nan))),
                "order_corrected": float((changed & done).sum() / max(int(done.sum()), 1)),
                "mean_correction": float(correction[done].mean()) if done.any() else np.nan,
                "mean_prob_above": float(np.nanmean(np.where(done, above, np.nan))),
                "volume_above_ok_m3": float((ok > cutoff_ppb).sum()) * block_volume,
                "volume_above_ik_m3": float(above[done].sum()) * block_volume,
            }
        )
    return IkResult(
        pd.DataFrame(cut_rows, columns=list(CUTOFF_COLUMNS)),
        pd.DataFrame(variogram_rows, columns=list(VARIOGRAM_COLUMNS)),
        out.reset_index(drop=True),
        pd.DataFrame(summary_rows, columns=list(SUMMARY_COLUMNS)),
    )


def _n(value: float, digits: int = 0) -> str:
    """Número con espacio como separador de miles (— si es NaN)."""
    if not np.isfinite(value):
        return "—"
    return f"{value:,.{digits}f}".replace(",", " ")


def _cut(value: float) -> str:
    """Corte con decimales en las leyes bajas (bajo 10, cerca del límite de detección)."""
    return _n(value, 2) if value < 10 else _n(value)


def review_notes(result: IkResult, config: IkConfig) -> list[str]:
    """Avisos del IK por dominio.

    Args:
        result: salida de `build_ik`.
        config: `configs/ik.yaml`.

    Returns:
        Líneas Markdown (una por aviso, o una que dice que no hay avisos).
    """
    notes = []
    for r in result.summary.to_dict("records"):
        domain = str(r["domain"])
        cutoffs = int(r["cutoffs"])
        if cutoffs < config.min_cutoffs:
            notes.append(
                f"- {domain}: {cutoffs} cortes distintos (el PLAN pide al menos "
                f"{config.min_cutoffs}); la distribución tiene muchos empates."
            )
        corrected = float(r["order_corrected"])
        if corrected > ORDER_WARNING:
            notes.append(
                f"- {domain}: {100 * corrected:.0f} % de los bloques con relaciones de orden "
                f"corregidas (corrección media {float(r['mean_correction']):.3f})."
            )
    return notes or ["- Sin avisos."]


def build_ik_report(result: IkResult, config: IkConfig, cutoff_ppb: float) -> str:
    """Reporte Markdown del IK.

    Args:
        result: salida de `build_ik`.
        config: `configs/ik.yaml`.
        cutoff_ppb: ley de corte del proyecto (unidad de la ley).

    Returns:
        Texto de `reports/ik.md`.
    """
    cut_lines = []
    for domain, rows in result.cutoffs.groupby("domain", sort=True):
        inner = rows[rows["cutoff"].notna()]
        values = ", ".join(
            (f"**{_cut(float(c))}**" if bool(m) else _cut(float(c)))
            for c, m in zip(inner["cutoff"], inner["median"], strict=True)
        )
        cut_lines.append(f"- {domain}: {values}")
    summary_rows = "\n".join(
        f"| {r['domain']} | {int(r['cutoffs'])} | {_n(float(r['blocks']))} | "
        f"{_n(float(r['ok_mean']))} | {_n(float(r['etype_mean']))} | "
        f"{100 * float(r['order_corrected']):.0f} % | {float(r['mean_prob_above']):.2f} | "
        f"{_n(float(r['volume_above_ok_m3']) / 1e6, 1)} | "
        f"{_n(float(r['volume_above_ik_m3']) / 1e6, 1)} |"
        for r in result.summary.to_dict("records")
    )
    probs = ", ".join(f"{p:g}" for p in config.probabilities)
    sections = [
        "# Kriging de indicadores (tarea 4.4)",
        f"> {DISCLAIMER}.",
        "## Método\n\n"
        "IK de la mediana con código propio: por dominio, cortes en los cuantiles desagrupados "
        f"({probs}); si más de {100 * config.tie_fraction:.0f} % de los datos comparte el "
        "mínimo (límite de detección), ese valor es el primer corte y los demás se reparten "
        "sobre el resto; los cortes son valores de los datos separados al menos "
        f"{100 * config.min_gap:.0f} %. Un solo variograma, el del indicador del corte más "
        "cercano a la mediana (ajuste de la 4.1, dirección mayor de los normal scores); con "
        "él, OK de bloque de todos los indicadores con los mismos pesos y el vecindario de la "
        "4.2. Relaciones de orden corregidas como en GSLIB (recorte a [0, 1] y promedio de las "
        "correcciones hacia arriba y hacia abajo); con pesos comunes solo las rompen los pesos "
        "negativos. E-type con las medias desagrupadas de cada clase. Probabilidad de superar "
        f"la ley de corte del proyecto ({_n(cutoff_ppb)} en la unidad de la ley): dentro "
        "de la clase del corte se reparte como los datos desagrupados.",
        "## Cortes\n\nEn negrita, el corte de la mediana (el del variograma).\n\n"
        + ("\n".join(cut_lines) or "- Sin dominios."),
        "## Resumen por dominio\n\n"
        "OK e IK comparados en los mismos bloques. Volumen sobre la ley de corte: bloques con "
        "OK sobre el corte frente a "
        "Σ P(Z > corte) · volumen (el IK reparte la incertidumbre; el OK suavizado la "
        "esconde). Sin densidad hasta la Fase 6.\n\n"
        "| Dominio | Cortes | Bloques | Media OK | Media E-type | Orden corregido | "
        "P(Z > corte) media | Volumen OK > corte (Mm³) | Volumen IK > corte (Mm³) |\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|\n" + summary_rows,
        "## Avisos\n\n" + "\n".join(review_notes(result, config)),
    ]
    return "\n\n".join(sections) + "\n"


def write_ik(root: Path) -> IkResult:
    """Lee las entradas gold, corre el IK y escribe tablas y reporte.

    Args:
        root: raíz del repositorio.

    Returns:
        Tablas del IK.

    Raises:
        FileNotFoundError: si falta alguna tabla de entrada.
    """
    project = load_project_config(root / "configs" / "project.yaml")
    composites_config = load_composites_config(root / "configs" / "composites.yaml")
    kriging = load_kriging_config(root / "configs" / "kriging.yaml")
    variography = load_variography_config(root / "configs" / "variography.yaml")
    config = load_ik_config(root / "configs" / "ik.yaml")
    declustering = load_eda_config(root / "configs" / "eda.yaml").declustering
    cutoff_ppb = load_contrast_config(root / "configs" / "contrast.yaml").cutoff_gpt * 1000.0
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
    result = build_ik(
        frames["blocks"],
        frames["composites"],
        frames["models"],
        kriging,
        variography,
        config,
        declustering,
        cutoff_ppb,
    )
    tables = (result.cutoffs, result.variograms, result.blocks, result.summary)
    for table_name, frame in zip(TABLES, tables, strict=True):
        write_parquet_atomic(frame, gold / f"{table_name}.parquet")
    reports = project.paths.resolve("reports", root)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_ik_report(result, config, cutoff_ppb), encoding="utf-8", newline="\n"
    )
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make ik`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una entrada.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.geostats.ik_io",
        description="Kriging de indicadores → block_model_ik + reports/ik.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        result = write_ik(root)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(
        f"IK: {len(result.summary)} dominios, {_n(float(result.summary['blocks'].sum()))} "
        f"bloques, reporte en reports/{REPORT_NAME}"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
