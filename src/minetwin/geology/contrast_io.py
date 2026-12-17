"""Contraste del proyecto con datos públicos: cálculo, tablas gold y `reports/contraste_publico.md`.

Tarea 2.5 (diseño: `docs/superpowers/specs/2026-12-17-contraste-publico-design.md`). Entradas:
gold `intervals_merged` (2.2) y `grade_caps` (2.4); fuentes de `data/external/`
verificadas contra su SHA-256 (`minetwin.io.external`, ADR-025) y la tabla Au-skarn transcrita
en `configs/external/`. Salidas: `data/03_gold/public_contrast.parquet`,
`data/03_gold/gold_price_monthly.parquet` y el reporte.

- **Ley A (principal):** ley "tipo depósito" = media de Au topada y desagrupada (todo el
  proyecto) de los segmentos con Au ≥ corte `[SUPUESTO]`.
- **Ley B (referencia):** media de Au por dominio, topada y desagrupada dentro del dominio
  (mismo criterio de celdas que la EDA), sin corte.
"""

import argparse
import json
import math
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from minetwin.config import (
    ContrastConfig,
    EdaConfig,
    find_project_root,
    load_contrast_config,
    load_eda_config,
    load_project_config,
    load_silver_config,
)
from minetwin.economics.prices import price_summary, read_pink_sheet
from minetwin.geology.benchmark import (
    MODELS,
    au_ag_ratio,
    capped_segments,
    deposit_type_grade,
    domain_reference_grades,
    global_declustering_weights,
    model_positions,
    read_au_skarn,
    read_sediment_hosted,
)
from minetwin.geostats.eda import AU, assayed_segments, grades
from minetwin.io.external import MANIFEST_NAME, require_external
from minetwin.io.parquet import write_parquet_atomic
from minetwin.schemas.gold import GOLD_PRICE_MONTHLY

REPORT_NAME: Final = "contraste_publico.md"
POSITIONS_TABLE: Final = "public_contrast"
PRICES_TABLE: Final = "gold_price_monthly"
SOURCE_NAMES: Final = ("usgs_sediment_hosted_au", "usgs_au_skarn", "worldbank_pink_sheet")
DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"
REPORT_SECTIONS: Final = (
    "1. Fuentes",
    "2. Qué se compara y qué no",
    "3. Ley tipo depósito (A) por ley de corte",
    "4. Posición percentil en los modelos del USGS",
    "5. Firma geoquímica: Au/Ag y As",
    "6. Precio del oro y la plata",
    "7. Conclusiones",
)
MODEL_NAMES: Final = {
    "au_skarn": "Au-skarn (Bulletin 1930)",
    "sediment_hosted": "Oro en sedimentos, general (OFR 2014-1074)",
    "sediment_hosted_carlin": "Oro en sedimentos, subtipo Carlin",
    "sediment_hosted_chinese": "Oro en sedimentos, subtipo chino",
}
_GOLD_INPUTS: Final = ("intervals_merged", "grade_caps")
_NO_SEGMENTS: Final = "sin segmentos sobre el corte"


@dataclass(frozen=True)
class ContrastResult:
    """Resultado del contraste.

    Attributes:
        positions: `public_contrast` (`minetwin.geology.benchmark.POSITION_COLUMNS`).
        cutoff_grades: ley A por corte: `cutoff_gpt, mean_au_gpt, mean_ag_gpt` (g/t), `metres`
            (m), `fraction_metres`.
        declustering_cell_m: lado de celda del desagrupamiento global (m; `None` = largos).
        signature: `statistic` (`au_ag_ratio`, `as_indicator_pct`), `model`, `project`, `usgs`,
            `n` (depósitos con dato).
        spearman_au_as: correlación de Spearman Au-As de los segmentos ensayados (adimensional).
        prices: `gold_price_monthly` (USD/oz troy nominal).
        price_summary: `minetwin.economics.prices.PRICE_SUMMARY_COLUMNS`.
        sources: registro de `data/external/` (`{nombre: {url, filename, sha256, downloaded}}`).
        citations: cita de cada fuente.
    """

    positions: pd.DataFrame
    cutoff_grades: pd.DataFrame
    declustering_cell_m: float | None
    signature: pd.DataFrame
    spearman_au_as: float
    prices: pd.DataFrame
    price_summary: pd.DataFrame
    sources: dict[str, dict[str, str]]
    citations: dict[str, str]


def _spearman_au_as(merged: pd.DataFrame, factor: float, au_dl_ppb: float) -> float:
    frame = assayed_segments(merged)
    pair = pd.DataFrame(
        {"au": grades(frame, AU, factor, au_dl_ppb), "as": frame["as_ppm"].astype(float)}
    ).dropna()
    if len(pair) < 3:
        return float("nan")
    return float(pair["au"].rank().corr(pair["as"].rank()))


def _signature(deposits: pd.DataFrame, project_ratio: float) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for model, group in deposits.groupby("model", sort=True):
        with_ag = group["ag_gpt"].notna() & (group["ag_gpt"] > 0)
        rows.append(
            {
                "statistic": "au_ag_ratio",
                "model": model,
                "project": project_ratio,
                "usgs": au_ag_ratio(group["au_gpt"], group["ag_gpt"]),
                "n": int(with_ag.sum()),
            }
        )
        known = group["lists_as"].dropna()
        if len(known):
            rows.append(
                {
                    "statistic": "as_indicator_pct",
                    "model": model,
                    "project": float("nan"),
                    "usgs": float(100.0 * known.astype(bool).mean()),
                    "n": len(known),
                }
            )
    return pd.DataFrame(rows, columns=["statistic", "model", "project", "usgs", "n"])


def build_contrast(
    merged: pd.DataFrame,
    caps: pd.DataFrame,
    deposits: pd.DataFrame,
    prices: pd.DataFrame,
    contrast: ContrastConfig,
    eda: EdaConfig,
    au_dl_ppb: float,
    manifest: dict[str, dict[str, str]],
) -> ContrastResult:
    """Calcula el contraste (puro).

    Args:
        merged: gold `intervals_merged` (Au ppb, Ag y As ppm).
        caps: gold `grade_caps`.
        deposits: tablas del USGS normalizadas (`DEPOSIT_COLUMNS`).
        prices: serie `gold_price_monthly` (USD/oz troy).
        contrast: parámetros de `configs/contrast.yaml`.
        eda: parámetros de `configs/eda.yaml` (censurados y desagrupamiento).
        au_dl_ppb: límite de detección de Au (ppb).
        manifest: registro de las fuentes externas.

    Returns:
        Resultado del contraste.
    """
    factor = eda.censored.factor
    segments = capped_segments(merged, caps, factor, au_dl_ppb)
    weights, cell = global_declustering_weights(segments, eda)
    by_cutoff = {
        c: deposit_type_grade(segments, weights, c) for c in sorted(contrast.cutoff_sensitivity_gpt)
    }
    cutoff_grades = pd.DataFrame([vars(g) for g in by_cutoff.values()])
    main = by_cutoff[contrast.cutoff_gpt]
    project_ratio = main.mean_au_gpt / main.mean_ag_gpt if main.mean_ag_gpt > 0 else float("nan")
    return ContrastResult(
        positions=model_positions(by_cutoff, domain_reference_grades(segments, eda), deposits),
        cutoff_grades=cutoff_grades,
        declustering_cell_m=cell,
        signature=_signature(deposits, project_ratio),
        spearman_au_as=_spearman_au_as(merged, factor, au_dl_ppb),
        prices=prices,
        price_summary=price_summary(prices, contrast.price_windows_years),
        sources=manifest,
        citations={s.name: s.citation for s in contrast.sources},
    )


def _num(value: float, digits: int = 2) -> str:
    """Número con espacio como separador de miles; "—" si es NaN."""
    number = float(value)
    if math.isnan(number):
        return "—"
    return f"{number:,.{digits}f}".replace(",", " ")


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def _sources_section(result: ContrastResult) -> str:
    rows = [
        [
            name,
            result.citations.get(name, "—"),
            entry["url"],
            entry["downloaded"],
            f"`{entry['sha256'][:12]}`",
        ]
        for name, entry in sorted(result.sources.items())
    ]
    return f"## {REPORT_SECTIONS[0]}\n\n" + _table(
        ["Fuente", "Cita", "URL", "Descarga", "SHA-256"], rows
    )


def _scope_section(contrast: ContrastConfig) -> str:
    return f"""## {REPORT_SECTIONS[1]}

- Los modelos del USGS dan la **ley media de cada depósito** (producción + reservas/recursos a la
  ley de corte que informó cada depósito) y su tonelaje. El proyecto solo tiene **leyes de
  muestras**: la media de las muestras no es la ley de un depósito.
- **Ley A (principal):** media de Au, topada por dominio y desagrupada en todo el proyecto, de los
  segmentos con Au ≥ {contrast.cutoff_gpt:g} g/t
  `[SUPUESTO: corte típico de rajo para oro diseminado, configs/contrast.yaml]`; sensibilidad a
  {", ".join(f"{c:g}" for c in contrast.cutoff_sensitivity_gpt)} g/t.
- **Ley B (referencia):** media de Au por dominio, topada y desagrupada dentro del dominio (mismo
  criterio de celdas que la EDA, tarea 2.4), **sin corte**. Diluye la ley con el estéril del
  dominio.
- Au y Ag se topan con los topes efectivos de `grade_caps` (EDA) antes de promediar.
- **No se contrasta:** el tonelaje (no hay modelo de bloques hasta la Fase 6) ni la ubicación (los
  sondajes son sintéticos y no tienen CRS).
- Au-skarn: la tabla 2 del Bulletin 1930 (transcrita a mano) reproduce n = 40, la mediana de Au
  (8.6 g/t) y las 29 leyes de Ag; la mediana de tonelaje de la tabla es 0.163 Mt, frente a
  "about 213,000 t" que el boletín lee de su gráfico."""


def _records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    return [{str(k): v for k, v in row.items()} for row in frame.to_dict("records")]


def _cutoff_section(result: ContrastResult, eda: EdaConfig) -> str:
    rows = [
        [
            f"{row['cutoff_gpt']:g}",
            _num(row["metres"], 1),
            _num(100.0 * row["fraction_metres"], 1),
            _num(row["mean_au_gpt"]) if row["metres"] > 0 else _NO_SEGMENTS,
            _num(row["mean_ag_gpt"]),
        ]
        for row in _records(result.cutoff_grades)
    ]
    size = result.declustering_cell_m
    if size is None:
        cell = "sin desagrupar (ninguna celda bajaba la media)"
    elif size == max(eda.declustering.cell_sizes_m):
        cell = f"celdas de {size:g} m (borde del rango probado en configs/eda.yaml)"
    else:
        cell = f"celdas de {size:g} m"
    return f"## {REPORT_SECTIONS[2]}\n\nPesos: {cell}.\n\n" + _table(
        ["Corte (g/t)", "Metros", "% metros", "Au (g/t)", "Ag (g/t)"], rows
    )


def _positions_section(result: ContrastResult) -> str:
    parts = [
        f"## {REPORT_SECTIONS[3]}",
        "Percentil = % de depósitos del modelo con ley ≤ la del proyecto.",
    ]
    for model in MODELS:
        block = result.positions[result.positions["model"] == model]
        if block.empty:
            continue
        first = block.iloc[0]
        rows = [
            [
                "A" if r["kind"] == "A" else "B",
                f"corte {r['label']} g/t" if r["kind"] == "A" else str(r["label"]),
                _num(r["au_gpt"]),
                _num(r["percentile"], 0) if not np.isnan(r["percentile"]) else _NO_SEGMENTS,
            ]
            for r in _records(block)
        ]
        parts.append(
            f"### {MODEL_NAMES[model]}\n\nn = {first['n_deposits']} depósitos; mediana "
            f"{_num(first['model_median_au_gpt'])} g/t Au.\n\n"
            + _table(["Ley", "Etiqueta", "Au (g/t)", "Percentil"], rows)
        )
    return "\n\n".join(parts)


def _signature_section(result: ContrastResult) -> str:
    sig = result.signature
    ratio = sig[sig["statistic"] == "au_ag_ratio"]
    ratio_rows = [
        [MODEL_NAMES[r["model"]], _num(r["project"]), _num(r["usgs"]), str(r["n"])]
        for r in _records(ratio)
    ]
    as_rows = [
        [MODEL_NAMES[r["model"]], _num(r["usgs"], 0), str(r["n"])]
        for r in _records(sig[sig["statistic"] == "as_indicator_pct"])
    ]
    return (
        f"## {REPORT_SECTIONS[4]}\n\n"
        "Razón Au/Ag: proyecto = ley A al corte principal; USGS = mediana de Au/Ag de los "
        "depósitos que reportan Ag.\n\n"
        + _table(["Modelo", "Au/Ag proyecto", "Au/Ag USGS (mediana)", "n con Ag"], ratio_rows)
        + f"\n\nSpearman Au-As del proyecto (segmentos ensayados): "
        f"**{_num(result.spearman_au_as)}**. Depósitos que listan As como indicador "
        "geoquímico:\n\n" + _table(["Modelo", "% que lista As", "n con dato"], as_rows)
    )


def _prices_section(result: ContrastResult) -> str:
    rows = [
        [
            r["metal"],
            r["statistic"],
            _num(r["value_usd_oz"]),
            f"{pd.Timestamp(r['start']):%Y-%m} a {pd.Timestamp(r['end']):%Y-%m}",
        ]
        for r in _records(result.price_summary)
    ]
    return (
        f"## {REPORT_SECTIONS[5]}\n\nUSD/oz troy nominales (Pink Sheet). La serie completa "
        f"queda en `data/03_gold/{PRICES_TABLE}.parquet` para los escenarios de la Fase 6.\n\n"
        + _table(["Metal", "Estadístico", "USD/oz", "Período"], rows)
    )


def _position_word(percentile: float) -> str:
    if np.isnan(percentile):
        return _NO_SEGMENTS
    if percentile < 25:
        return "bajo el rango intercuartil"
    if percentile > 75:
        return "sobre el rango intercuartil"
    return "dentro del rango intercuartil"


def _conclusions_section(result: ContrastResult, contrast: ContrastConfig) -> str:
    label = f"{contrast.cutoff_gpt:g}"
    main = result.positions[
        (result.positions["kind"] == "A") & (result.positions["label"] == label)
    ]
    lines = [
        f"- {MODEL_NAMES[r['model']]}: la ley A ({_num(r['au_gpt'])} g/t, corte {label} g/t) queda "
        f"{_position_word(r['percentile'])} (percentil {_num(r['percentile'], 0)})."
        for r in _records(main)
    ]
    lines.append(
        f"- Firma Au-As: Spearman {_num(result.spearman_au_as)} en el proyecto; el As es "
        "indicador habitual en los depósitos de oro en sedimentos (sección 5)."
    )
    return f"## {REPORT_SECTIONS[6]}\n\n" + "\n".join(lines)


def build_contrast_report(result: ContrastResult, contrast: ContrastConfig, eda: EdaConfig) -> str:
    """Texto de `reports/contraste_publico.md` (puro y determinista, sin fecha de ejecución).

    Args:
        result: salida de `build_contrast`.
        contrast: parámetros de `configs/contrast.yaml`.
        eda: parámetros de `configs/eda.yaml` (rango de celdas de desagrupamiento).

    Returns:
        Markdown del reporte.
    """
    header = f"# Contraste con datos públicos (tarea 2.5)\n\n> {DISCLAIMER}."
    sections = [
        header,
        _sources_section(result),
        _scope_section(contrast),
        _cutoff_section(result, eda),
        _positions_section(result),
        _signature_section(result),
        _prices_section(result),
        _conclusions_section(result, contrast),
    ]
    return "\n\n".join(sections) + "\n"


def write_contrast(root: Path) -> ContrastResult:
    """Lee las entradas, calcula el contraste y escribe las tablas gold y el reporte.

    Args:
        root: raíz del repositorio.

    Returns:
        Resultado del contraste.

    Raises:
        FileNotFoundError: si falta una tabla gold, la tabla Au-skarn o una fuente externa.
        ValueError: si una fuente externa no calza con su SHA-256 registrado.
    """
    paths = load_project_config(root / "configs" / "project.yaml").paths
    contrast = load_contrast_config(root / "configs" / "contrast.yaml")
    eda = load_eda_config(root / "configs" / "eda.yaml")
    au_dl = load_silver_config(root / "configs" / "silver.yaml").au_detection_limit_ppb
    gold_dir, external = paths.resolve("gold", root), paths.resolve("external", root)
    tables: dict[str, pd.DataFrame] = {}
    for name in _GOLD_INPUTS:
        path = gold_dir / f"{name}.parquet"
        if not path.is_file():
            raise FileNotFoundError(f"falta {path}: corre antes las tareas 2.2 y 2.4 ({name})")
        tables[name] = pd.read_parquet(path)
    files = require_external(external, SOURCE_NAMES)
    manifest = json.loads((external / MANIFEST_NAME).read_text(encoding="utf-8"))
    deposits = pd.concat(
        [read_au_skarn(root / contrast.au_skarn_csv), read_sediment_hosted(files[SOURCE_NAMES[0]])],
        ignore_index=True,
    )
    prices = GOLD_PRICE_MONTHLY.validate(read_pink_sheet(files[SOURCE_NAMES[2]]))
    result = build_contrast(
        tables["intervals_merged"],
        tables["grade_caps"],
        deposits,
        prices,
        contrast,
        eda,
        au_dl,
        {name: manifest[name] for name in SOURCE_NAMES},
    )
    write_parquet_atomic(result.positions, gold_dir / f"{POSITIONS_TABLE}.parquet")
    write_parquet_atomic(result.prices, gold_dir / f"{PRICES_TABLE}.parquet")
    reports = paths.resolve("reports", root)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_contrast_report(result, contrast, eda), encoding="utf-8", newline="\n"
    )
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make contrast`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió; 1 si falta una entrada o una fuente no calza.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.geology.contrast_io",
        description="Contraste con datos públicos → reports/contraste_publico.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        result = write_contrast(root)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"contraste: {len(result.positions)} posiciones, reporte en reports/{REPORT_NAME}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
