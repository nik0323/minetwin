"""Compósitos gold, estadística por soporte, balance de metal y reporte (tarea 3.3).

Entradas (gold): `intervals_merged`, `drillhole_traces` y `grade_caps` (EDA, 2.4). Pasos: Au
censurado como `factor · DL`, topes efectivos por dominio litológico, dominio de estimación
(`configs/domains.yaml`) y compósitos de cada largo de `configs/composites.yaml`. Salidas:

- `composites_<L>m` (esquema `minetwin.schemas.gold.COMPOSITES`), con punto medio 3D.
- `composite_stats`: n, metros, media, CV y varianza ponderados por largo, por soporte (muestras
  y cada largo), dominio y columna de ley.
- `composite_metal_balance`: metal de muestras y compósitos por largo, dominio y columna de ley.
- `reports/compositos.md`.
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
    CompositesConfig,
    DomainsConfig,
    EdaConfig,
    find_project_root,
    load_composites_config,
    load_domains_config,
    load_eda_config,
    load_project_config,
    load_silver_config,
)
from minetwin.drillholes.compositing import build_composites, cap_samples, metal_balance
from minetwin.drillholes.merged import add_midpoints
from minetwin.geology.domain_validation import assign_estimation_domains
from minetwin.geostats.eda import grades
from minetwin.geostats.stats import weighted_stats
from minetwin.io.parquet import write_parquet_atomic
from minetwin.schemas.gold import COMPOSITES

STATS_TABLE: Final = "composite_stats"
BALANCE_TABLE: Final = "composite_metal_balance"
REPORT_NAME: Final = "compositos.md"
SAMPLES_SUPPORT: Final = "muestras"
MAX_RELATIVE_ERROR: Final = 1e-9
"""Error relativo de metal tolerado (redondeo de punto flotante)."""
DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"


def prepare_samples(
    merged: pd.DataFrame,
    caps: pd.DataFrame,
    eda: EdaConfig,
    domains: DomainsConfig,
    au_dl_ppb: float,
) -> pd.DataFrame:
    """Muestras listas para componer: Au imputado, topes y dominio de estimación.

    Args:
        merged: gold `intervals_merged` (`domain` litológico).
        caps: gold `grade_caps` (topes por dominio litológico).
        eda: `configs/eda.yaml` (elementos y factor de censurados).
        domains: agrupación en dominios de estimación (`configs/domains.yaml`).
        au_dl_ppb: límite de detección de Au (ppb).

    Returns:
        Copia con Au imputado, `<elemento>_cap`, `was_capped` y `domain` = dominio de estimación.

    Raises:
        ValueError: si hay dominios litológicos sin dominio de estimación.
    """
    out = merged.copy()
    for element in eda.elements:
        out[element] = grades(out, element, eda.censored.factor, au_dl_ppb)
    # Los topes son por dominio litológico: se aplican antes de agrupar en dominios de estimación.
    return assign_estimation_domains(cap_samples(out, caps, eda.elements), domains)


def _stats_rows(
    support: str, length_m: float, frame: pd.DataFrame, columns: Sequence[tuple[str, str]]
) -> list[dict[str, object]]:
    """Filas de estadística: `columns` = pares (columna de ley, columna de peso)."""
    rows: list[dict[str, object]] = []
    for domain, group in frame.groupby("domain", sort=True):
        for column, weight in columns:
            values = group[column].to_numpy(dtype=np.float64, na_value=np.nan)
            weights = group[weight].to_numpy(dtype=np.float64, na_value=0.0)
            stats = weighted_stats(values, weights)
            rows.append(
                {
                    "support": support,
                    "length_m": length_m,
                    "domain": str(domain),
                    "element": column,
                    "n": stats.n,
                    "metres": stats.total_weight,
                    "mean": stats.mean,
                    "cv": stats.cv,
                    "variance": stats.std**2,
                }
            )
    return rows


@dataclass(frozen=True)
class CompositesResult:
    """Compósitos de cada largo y sus resúmenes.

    Attributes:
        tables: largo (m) → tabla de compósitos (`COMPOSITES`).
        stats: estadística por soporte, dominio y columna de ley.
        balance: balance de metal por largo, dominio y columna de ley.
    """

    tables: dict[float, pd.DataFrame]
    stats: pd.DataFrame
    balance: pd.DataFrame


def build_all_composites(
    samples: pd.DataFrame,
    traces: pd.DataFrame,
    config: CompositesConfig,
    elements: Sequence[str],
    tol_m: float,
) -> CompositesResult:
    """Compósitos de cada largo, con punto medio 3D, estadística y balance de metal.

    Args:
        samples: salida de `prepare_samples`.
        traces: gold `drillhole_traces`.
        config: `configs/composites.yaml`.
        elements: elementos (el primero define la cobertura).
        tol_m: hueco máximo que no corta un tramo de dominio (m).

    Returns:
        Tablas, estadística y balance.
    """
    columns = [c for e in elements for c in (e, f"{e}_cap")]
    logged = samples[samples["domain"].notna()].assign(
        length=lambda f: f["depth_to"] - f["depth_from"]
    )
    sample_pairs = [(c, "length") for c in columns]
    stats = _stats_rows(SAMPLES_SUPPORT, 0.0, logged, sample_pairs)
    tables: dict[float, pd.DataFrame] = {}
    balances = []
    for length_m in config.lengths_m:
        composites = build_composites(samples, elements, length_m, config.min_coverage, tol_m)
        located = add_midpoints(composites, traces)
        ordered = [*composites.columns[:6], "x_mid", "y_mid", "z_mid", *composites.columns[6:]]
        table = COMPOSITES.validate(located[ordered].reset_index(drop=True))
        tables[length_m] = table
        usable = table[table["estimable"]]
        pairs = [(c, f"len_{c.removesuffix('_cap')}") for c in columns]
        stats += _stats_rows(f"{length_m:g} m", length_m, usable, pairs)
        balances.append(metal_balance(samples, composites, elements).assign(length_m=length_m))
    balance = pd.concat(balances, ignore_index=True)
    balance = balance[["length_m", *[c for c in balance.columns if c != "length_m"]]]
    return CompositesResult(tables, pd.DataFrame(stats), balance)


def _n(value: float, digits: int = 0) -> str:
    """Número con espacio como separador de miles."""
    return f"{value:,.{digits}f}".replace(",", " ")


def _count_rows(result: CompositesResult) -> list[str]:
    rows = []
    for length_m, table in result.tables.items():
        estimable = table["estimable"]
        rows.append(
            f"| {length_m:g} m | {_n(len(table))} | {_n(int(estimable.sum()))} | "
            f"{_n(float(table['length'].min()), 2)}–{_n(float(table['length'].max()), 2)} | "
            f"{_n(int(table['was_capped'].sum()))} |"
        )
    return rows


def _support_rows(stats: pd.DataFrame, element: str) -> list[str]:
    au = stats[stats["element"] == element]
    supports = list(dict.fromkeys(au["support"]))
    rows = []
    for domain in sorted(set(au["domain"])):
        cells = []
        for support in supports:
            row = au[(au["domain"] == domain) & (au["support"] == support)]
            if row.empty:
                cells.append("—")
                continue
            r = row.iloc[0]
            cells.append(f"{_n(float(r['mean']), 0)} / {float(r['cv']):.2f}")
        rows.append(f"| {domain} | " + " | ".join(cells) + " |")
    header = "| Dominio | " + " | ".join(supports) + " |"
    rule = "|---|" + "---:|" * len(supports)
    return [header, rule, *rows]


def build_composites_report(
    result: CompositesResult, config: CompositesConfig, elements: Sequence[str]
) -> str:
    """Reporte Markdown de los compósitos.

    Args:
        result: salida de `build_all_composites`.
        config: `configs/composites.yaml`.
        elements: elementos compuestos (el primero se detalla por soporte).

    Returns:
        Texto de `reports/compositos.md`.
    """
    first = elements[0]
    worst = float(result.balance["relative_error"].max()) if len(result.balance) else 0.0
    sections = [
        "# Compósitos por dominio (tarea 3.3)",
        f"> {DISCLAIMER}.",
        "## Método\n\n"
        "Cada sondaje se corta en tramos contiguos de un mismo dominio de estimación (un cambio "
        "de dominio, un tramo sin litología o un hueco cortan el tramo). Un tramo de largo T se "
        "divide en n = max(1, ⌊T / L + ½⌋) compósitos iguales (mejor ajuste): no quedan residuos y "
        "ningún compósito cruza un contacto. La ley es el promedio ponderado por el largo "
        "ensayado; Au censurado como fracción del límite de detección y topes por dominio "
        "litológico de la EDA aplicados a las muestras antes de componer (columnas `_cap`). "
        f"Un compósito es estimable si al menos {100 * config.min_coverage:g} % de su largo tiene "
        f"ensayo de {first}.",
        "## Compósitos por largo\n\n"
        "| Largo | Compósitos | Estimables | Largo real (m) | Con tope |\n"
        "|---|---:|---:|---|---:|\n" + "\n".join(_count_rows(result)),
        f"## Efecto de soporte ({first} con tope)\n\n"
        "Media (en la unidad de la columna) / CV, ponderados por largo, de las muestras y de los "
        "compósitos estimables. La media se mantiene (el metal se conserva; solo cambia un poco "
        "por los compósitos no estimables) y el CV baja con el soporte.\n\n"
        + "\n".join(_support_rows(result.stats, f"{first}_cap")),
        "## Conservación de metal\n\n"
        "Por largo, dominio y columna de ley: Σ ley · largo ensayado de los compósitos frente a "
        f"las muestras. Error relativo máximo: **{worst:.1e}** (tolerancia "
        f"{MAX_RELATIVE_ERROR:.0e}).",
        f"## Largo principal\n\n{config.default_length_m:g} m: `composites_"
        f"{config.default_length_m:g}m` es la entrada de la variografía (Fase 4).",
    ]
    return "\n\n".join(sections) + "\n"


def write_composites(root: Path) -> CompositesResult:
    """Lee las tablas gold, compone y escribe tablas, estadística, balance y reporte.

    Args:
        root: raíz del repositorio.

    Returns:
        Resultado de los compósitos.

    Raises:
        FileNotFoundError: si falta alguna tabla gold de entrada.
    """
    paths = load_project_config(root / "configs" / "project.yaml").paths
    config = load_composites_config(root / "configs" / "composites.yaml")
    eda = load_eda_config(root / "configs" / "eda.yaml")
    domains = load_domains_config(root / "configs" / "domains.yaml")
    silver = load_silver_config(root / "configs" / "silver.yaml")
    gold = paths.resolve("gold", root)
    inputs = {
        name: gold / f"{name}.parquet"
        for name in ("intervals_merged", "drillhole_traces", "grade_caps")
    }
    for name, path in inputs.items():
        if not path.is_file():
            raise FileNotFoundError(f"falta {path}: corre antes `make pipeline` ({name})")
    samples = prepare_samples(
        pd.read_parquet(inputs["intervals_merged"]),
        pd.read_parquet(inputs["grade_caps"]),
        eda,
        domains,
        silver.au_detection_limit_ppb,
    )
    result = build_all_composites(
        samples,
        pd.read_parquet(inputs["drillhole_traces"]),
        config,
        eda.elements,
        silver.interval_tolerance_m,
    )
    for length_m, table in result.tables.items():
        write_parquet_atomic(table, gold / f"{config.table_name(length_m)}.parquet")
    write_parquet_atomic(result.stats, gold / f"{STATS_TABLE}.parquet")
    write_parquet_atomic(result.balance, gold / f"{BALANCE_TABLE}.parquet")
    reports = paths.resolve("reports", root)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_composites_report(result, config, eda.elements), encoding="utf-8", newline="\n"
    )
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make composites`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una tabla gold.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.drillholes.compositing_io",
        description="Compósitos por dominio → composites_<L>m + reports/compositos.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        result = write_composites(root)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    counts = ", ".join(f"{len(t)} de {length:g} m" for length, t in result.tables.items())
    print(f"compósitos: {counts}; reporte en reports/{REPORT_NAME}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
