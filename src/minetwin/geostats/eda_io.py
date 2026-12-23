"""E/S de la EDA: lee `intervals_merged`, escribe tablas gold y `reports/eda.md` (tarea 2.4).

- `data/03_gold/eda_stats.parquet`: estadísticas por dominio, elemento y base (raw, declustered,
  capped).
- `data/03_gold/grade_caps.parquet`: tope por dominio y elemento (lo usan los compósitos, Fase 3).
- `reports/eda.md`: reporte determinista (fuera de git, como el de calidad; PLAN §3.4).

Uso: `python -m minetwin.geostats.eda_io [--root RAIZ]` (`make eda`).
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

from minetwin.config import (
    EdaConfig,
    find_project_root,
    load_eda_config,
    load_project_config,
    load_silver_config,
)
from minetwin.drillholes.merged import estimation_intervals
from minetwin.geostats.eda import BASES, EdaResult, build_eda
from minetwin.io.parquet import write_parquet_atomic
from minetwin.silver.report import DISCLAIMER, markdown_table

STATS_TABLE: Final = "eda_stats"
CAPS_TABLE: Final = "grade_caps"
REPORT_NAME: Final = "eda.md"
MERGED_FILE: Final = "intervals_merged.parquet"

_BASIS_LABEL: Final = {"raw": "cruda", "declustered": "desagrupada", "capped": "topada"}
_STATUS_LABEL: Final = {
    "applied": "aplicado",
    "edge": "aplicado (borde del rango: ampliar)",
    "not_needed": "no aplicado (toda celda sube la media)",
}


def _num(value: object) -> str:
    """Número legible: entero si ≥ 1000, si no 4 cifras significativas; vacío si es NaN."""
    x = float(value)  # type: ignore[arg-type]
    if np.isnan(x):
        return "—"
    return f"{x:.0f}" if abs(x) >= 1000 else f"{x:.4g}"


def _stats_section(result: EdaResult) -> str:
    parts = ["## 1. Estadísticas por dominio", ""]
    parts.append(
        "Ponderadas por largo (desagrupada: largo × peso de celdas). Leyes en la unidad del "
        "nombre de la columna."
    )
    order = {b: i for i, b in enumerate(BASES)}
    for element in dict.fromkeys(result.stats["element"]):
        block = result.stats[result.stats["element"] == element].copy()
        block["_order"] = block["basis"].map(order)
        block = block.sort_values(["domain", "_order"])
        rows = [
            [
                r.domain,
                _BASIS_LABEL[r.basis],
                r.n,
                _num(r.total_weight_m),
                _num(r.mean),
                _num(r.cv),
                _num(r.p50),
                _num(r.p95),
                _num(r.max),
            ]
            for r in block.itertuples()
        ]
        headers = ["Dominio", "Base", "n", "Metros", "Media", "CV", "P50", "P95", "Máx."]
        numeric = {"n", "Metros", "Media", "CV", "P50", "P95", "Máx."}
        parts += ["", f"### {element}", "", markdown_table(headers, rows, numeric)]
    return "\n".join(parts)


def _declustering_section(result: EdaResult, config: EdaConfig) -> str:
    d = config.declustering
    parts = [
        "## 2. Desagrupamiento",
        "",
        f"Celdas de {', '.join(_num(s) for s in d.cell_sizes_m)} m en X–Y, alto = "
        f"{_num(d.anisotropy_z)} × lado, {d.n_offsets} orígenes desplazados. Se elige el tamaño "
        "que minimiza la media de Au del dominio.",
        "",
    ]
    if result.declustering.empty:
        return "\n".join([*parts, "Sin dominios con muestras suficientes."])
    raw = result.stats[(result.stats["element"] == "au_ppb") & (result.stats["basis"] == "raw")]
    raw_mean = dict(zip(raw["domain"], raw["mean"], strict=True))
    rows = []
    for domain, curve in result.declustering.groupby("domain", sort=True):
        status = str(curve["status"].iloc[0])
        naive = raw_mean[str(domain)]
        if status == "not_needed":
            rows.append([domain, _STATUS_LABEL[status], "—", _num(naive), _num(naive), _num(0.0)])
            continue
        best = curve[curve["optimal"]].iloc[0]
        change = 100.0 * (best["declustered_mean"] - naive) / naive
        rows.append(
            [
                domain,
                _STATUS_LABEL[status],
                _num(best["cell_size_m"]),
                _num(naive),
                _num(best["declustered_mean"]),
                _num(change),
            ]
        )
    headers = [
        "Dominio",
        "Estado",
        "Celda óptima (m)",
        "Au cruda (ppb)",
        "Au desagrupada (ppb)",
        "Cambio (%)",
    ]
    return "\n".join([*parts, markdown_table(headers, rows, set(headers[2:]))])


def _caps_section(result: EdaResult, config: EdaConfig) -> str:
    parts = [
        "## 3. Topes",
        "",
        "Análisis de deciles de Parrish ponderado por largo: hace falta tope si el decil superior "
        "tiene > 40 % del metal o > 2.3 × el decil 9, **y** el percentil superior tiene > 10 % "
        "del metal o > 1.75 × el percentil 99. El tope es el percentil ponderado configurado "
        '(`configs/eda.yaml`); "sí (sin efecto)" = el percentil es el máximo y no topa ninguna '
        "muestra (p. ej. valores en el límite superior del laboratorio). El análisis de metal "
        "en riesgo (Parker) queda para la Fase 6: necesita la tasa de producción anual.",
        "",
    ]
    rows = [
        [
            r.domain,
            r.element,
            ("sí" if r.cap_effective else "sí (sin efecto)") if r.cap_needed else "no",
            _num(r.percentile),
            _num(r.cap_value),
            r.n_capped,
            _num(r.metal_removed_pct),
            _num(r.mean_before),
            _num(r.mean_after),
            _num(r.cv_before),
            _num(r.cv_after),
        ]
        for r in result.caps.sort_values(["domain", "element"]).itertuples()
    ]
    headers = [
        "Dominio",
        "Elemento",
        "Tope",
        "Percentil",
        "Valor",
        "Topadas",
        "Metal removido (%)",
        "Media antes",
        "Media después",
        "CV antes",
        "CV después",
    ]
    table = markdown_table(headers, rows, set(headers[3:]))
    limit = (
        f"Valores en el límite superior del laboratorio ({_num(config.upper_limit_ppm)} ppm o más; "
        "vienen capeados, su ley real es mayor):"
    )
    limit_rows = [
        [r.domain, r.element, r.n_at_limit]
        for r in result.upper_limit.sort_values(["domain", "element"]).itertuples()
    ]
    limit_table = markdown_table(["Dominio", "Elemento", "n"], limit_rows, {"n"})
    return "\n".join([*parts, table, "", limit, "", limit_table])


def _sensitivity_section(result: EdaResult, config: EdaConfig) -> str:
    parts = [
        "## 4. Sensibilidad de los censurados",
        "",
        f"Au bajo el límite de detección se imputa como {_num(config.censored.factor)} · DL "
        "(DL/2 por defecto). Media de Au (ppb) ponderada por largo según el factor:",
        "",
    ]
    if result.censored_sensitivity.empty:
        return "\n".join([*parts, "Sin datos de Au."])
    pivot = result.censored_sensitivity.pivot(
        index="domain", columns="factor", values="mean_au_ppb"
    )
    headers = ["Dominio", *[f"factor {_num(f)}" for f in pivot.columns]]
    rows = [[d, *[_num(v) for v in pivot.loc[d]]] for d in pivot.index]
    return "\n".join([*parts, markdown_table(headers, rows, set(headers[1:]))])


def _correlation_section(result: EdaResult) -> str:
    parts = ["## 5. Correlaciones", "", "Spearman por dominio (pares completos).", ""]
    if result.correlations.empty:
        return "\n".join([*parts, "Sin pares de elementos."])
    corr = result.correlations.assign(
        pair=result.correlations["element_a"] + " – " + result.correlations["element_b"]
    )
    pivot = corr.pivot(index="domain", columns="pair", values="spearman")
    headers = ["Dominio", *pivot.columns]
    rows = [[d, *[_num(v) for v in pivot.loc[d]]] for d in pivot.index]
    return "\n".join([*parts, markdown_table(headers, rows, set(headers[1:]))])


def build_eda_report(result: EdaResult, config: EdaConfig) -> str:
    """Reporte Markdown de la EDA (determinista, sin fecha).

    Args:
        result: salida de `build_eda`.
        config: parámetros usados.

    Returns:
        Texto del reporte, terminado en salto de línea.
    """
    n_domains = result.stats["domain"].nunique() if not result.stats.empty else 0
    header = (
        "# EDA de leyes por dominio\n\n"
        f"> {DISCLAIMER}\n\n"
        "Fuente: `intervals_merged` (segmentos con ensayo y dominio, tarea 2.2). "
        f"{n_domains} dominios; elementos: {', '.join(config.elements)}. "
        f"Dominios con menos de {config.min_samples} muestras: solo estadística cruda."
    )
    sections = [
        header,
        _stats_section(result),
        _declustering_section(result, config),
        _caps_section(result, config),
        _sensitivity_section(result, config),
        _correlation_section(result),
    ]
    return "\n\n".join(sections) + "\n"


def write_eda(gold_dir: Path, reports_dir: Path, config: EdaConfig, au_dl_ppb: float) -> EdaResult:
    """Calcula la EDA desde `intervals_merged` y escribe las tablas y el reporte.

    Args:
        gold_dir: directorio `data/03_gold/` (lee `intervals_merged.parquet`).
        reports_dir: directorio `reports/`.
        config: parámetros de `configs/eda.yaml`.
        au_dl_ppb: límite de detección de Au (ppb, `configs/silver.yaml`).

    Returns:
        Resultado de la EDA.
    """
    source = gold_dir / MERGED_FILE
    if not source.is_file():
        raise FileNotFoundError(f"falta {source}: corre antes la tarea 2.2 (intervals_merged)")
    result = build_eda(estimation_intervals(pd.read_parquet(source)), config, au_dl_ppb)
    write_parquet_atomic(result.stats, gold_dir / f"{STATS_TABLE}.parquet")
    write_parquet_atomic(result.caps, gold_dir / f"{CAPS_TABLE}.parquet")
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / REPORT_NAME).write_text(
        build_eda_report(result, config), encoding="utf-8", newline="\n"
    )
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos.

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta `intervals_merged`.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.geostats.eda_io", description="EDA, topes y reports/eda.md."
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    paths = load_project_config(root / "configs" / "project.yaml").paths
    config = load_eda_config(root / "configs" / "eda.yaml")
    try:
        dl = load_silver_config(root / "configs" / "silver.yaml").au_detection_limit_ppb
        result = write_eda(paths.resolve("gold", root), paths.resolve("reports", root), config, dl)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    n_caps = int(result.caps["cap_needed"].sum()) if not result.caps.empty else 0
    print(f"EDA: {result.stats['domain'].nunique()} dominios, {n_caps} topes")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
