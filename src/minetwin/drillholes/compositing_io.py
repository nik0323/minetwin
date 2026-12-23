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
from minetwin.drillholes.compositing import (
    build_composites,
    cap_samples,
    cumulative_metal_error,
    metal_balance,
)
from minetwin.drillholes.merged import add_midpoints, estimation_intervals
from minetwin.geology.domain_validation import assign_estimation_domains
from minetwin.geostats.eda import grades
from minetwin.geostats.stats import weighted_stats
from minetwin.io.parquet import write_parquet_atomic
from minetwin.schemas.gold import composites_schema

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
        cumulative_error: máximo error del control por metal acumulado (adimensional,
            `minetwin.drillholes.compositing.cumulative_metal_error`), sobre todos los largos.
        excluded: columna de ley → fracción del metal de las muestras que queda fuera de los
            compósitos por estar en tramos sin litología (0–1).
    """

    tables: dict[float, pd.DataFrame]
    stats: pd.DataFrame
    balance: pd.DataFrame
    cumulative_error: float
    excluded: dict[str, float]


class MetalBalanceError(ValueError):
    """Los compósitos no conservan el metal de las muestras."""


def check_metal(result: CompositesResult) -> float:
    """Verifica la conservación de metal antes de escribir nada.

    Args:
        result: salida de `build_all_composites`.

    Returns:
        El peor error relativo (balance por dominio y control acumulado; adimensional).

    Raises:
        MetalBalanceError: si supera `MAX_RELATIVE_ERROR`.
    """
    balance = float(result.balance["relative_error"].max()) if len(result.balance) else 0.0
    worst = max(balance, result.cumulative_error)
    if worst > MAX_RELATIVE_ERROR:
        raise MetalBalanceError(
            f"los compósitos no conservan el metal: error relativo {worst:.3g} "
            f"(tolerancia {MAX_RELATIVE_ERROR:g})"
        )
    return worst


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
    schema = composites_schema(tuple(elements))
    lengths = samples["depth_to"] - samples["depth_from"]
    logged = samples[samples["domain"].notna()].assign(length=lengths)
    stats = _stats_rows(SAMPLES_SUPPORT, 0.0, logged, [(c, "length") for c in columns])
    tables: dict[float, pd.DataFrame] = {}
    balances = []
    cumulative = 0.0
    for length_m in config.lengths_m:
        composites = build_composites(
            samples, elements, length_m, config.min_coverage, tol_m, config.min_length_fraction
        )
        located = add_midpoints(composites, traces)
        ordered = [*composites.columns[:6], "x_mid", "y_mid", "z_mid", *composites.columns[6:]]
        table = schema.validate(located[ordered].reset_index(drop=True))
        tables[length_m] = table
        # Todos los compósitos, ponderados por su largo ensayado: misma población que las
        # muestras, así la media coincide y solo cambia la dispersión (efecto de soporte).
        pairs = [(c, f"len_{c.removesuffix('_cap')}") for c in columns]
        stats += _stats_rows(f"{length_m:g} m", length_m, table, pairs)
        balances.append(metal_balance(samples, composites, elements).assign(length_m=length_m))
        cumulative = max(cumulative, cumulative_metal_error(samples, composites, elements))
    balance = pd.concat(balances, ignore_index=True)
    balance = balance[["length_m", *[c for c in balance.columns if c != "length_m"]]]
    unlogged = samples["domain"].isna().to_numpy()
    excluded: dict[str, float] = {}
    for column in columns:
        metal = lengths.to_numpy(dtype=np.float64) * samples[column].to_numpy(
            dtype=np.float64, na_value=0.0
        )
        metal = np.nan_to_num(metal)
        total = float(metal.sum())
        excluded[column] = float(metal[unlogged].sum()) / total if total > 0 else 0.0
    return CompositesResult(tables, pd.DataFrame(stats), balance, cumulative, excluded)


def mixed_cap_notes(caps: pd.DataFrame, domains: DomainsConfig, element: str) -> list[str]:
    """Dominios de estimación cuyas litologías tienen topes distintos de un elemento.

    Los topes vienen de la EDA por dominio litológico; al agrupar, un dominio de estimación puede
    mezclar topes distintos. Se informa para revisarlo en la Fase 4.

    Args:
        caps: gold `grade_caps`.
        domains: agrupación de `configs/domains.yaml`.
        element: columna de ley (p. ej. `au_ppb`).

    Returns:
        Una línea Markdown por dominio de estimación con topes distintos.
    """
    effective = caps[(caps["element"] == element) & caps["cap_effective"].astype(bool)]
    limits = effective.set_index("domain")["cap_value"]
    notes = []
    for code, members in domains.estimation_domains.items():
        present = [(m, float(limits[m])) for m in members if m in limits.index]
        if len({v for _, v in present}) > 1:
            listed = ", ".join(f"{m} {_n(v)}" for m, v in present)
            notes.append(f"- {code}: {listed}.")
    return notes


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


def _coverage_lines(
    result: CompositesResult, config: CompositesConfig, elements: Sequence[str]
) -> str:
    table = result.tables[config.default_length_m]
    usable = table[table["estimable"]]
    parts = []
    for element in elements[1:]:
        low = int((usable[f"len_{element}"] < config.min_coverage * usable["length"]).sum())
        parts.append(f"{element} {_n(low)}")
    return ", ".join(parts) if parts else "—"


def build_composites_report(
    result: CompositesResult,
    config: CompositesConfig,
    elements: Sequence[str],
    cap_notes: Sequence[str] = (),
) -> str:
    """Reporte Markdown de los compósitos.

    Args:
        result: salida de `build_all_composites`.
        config: `configs/composites.yaml`.
        elements: elementos compuestos (el primero se detalla por soporte).
        cap_notes: líneas de `mixed_cap_notes` (topes distintos dentro de un dominio).

    Returns:
        Texto de `reports/compositos.md`.
    """
    first = elements[0]
    worst = float(result.balance["relative_error"].max()) if len(result.balance) else 0.0
    excluded = 100 * result.excluded.get(first, 0.0)
    caps_text = (
        f"Los topes son los de la EDA por litología. Estos dominios de estimación mezclan topes "
        f"distintos de {first} (revisar en la Fase 4):\n\n" + "\n".join(cap_notes)
        if cap_notes
        else "Ningún dominio de estimación mezcla topes distintos."
    )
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
        f"ensayo de {first} y mide al menos {100 * config.min_length_fraction:g} % del largo "
        "objetivo. `n_samples` cuenta muestras distintas (una muestra partida en un contacto "
        "litológico cuenta una vez).",
        "## Compósitos por largo\n\n"
        "| Largo | Compósitos | Estimables | Largo real (m) | Con tope |\n"
        "|---|---:|---:|---|---:|\n" + "\n".join(_count_rows(result)),
        f"## Efecto de soporte ({first} con tope)\n\n"
        "Media (en la unidad de la columna) / CV de las muestras y de todos los compósitos, "
        "ponderados por largo ensayado. La media se mantiene (el metal se conserva) y el CV baja "
        "con el soporte.\n\n" + "\n".join(_support_rows(result.stats, f"{first}_cap")),
        "## Conservación de metal\n\n"
        "Dos controles, por largo y columna de ley (si alguno supera la tolerancia "
        f"{MAX_RELATIVE_ERROR:.0e}, no se escribe nada):\n\n"
        f"- Balance por dominio, Σ ley · largo ensayado de compósitos y muestras: error relativo "
        f"máximo **{worst:.1e}**.\n"
        "- Metal acumulado a lo largo de cada sondaje: el metal de cada compósito es la diferencia "
        "del acumulado entre sus bordes; detecta metal asignado al compósito equivocado. Error "
        f"máximo **{result.cumulative_error:.1e}** (relativo al metal del sondaje).\n\n"
        f"Queda fuera de los compósitos el {excluded:.2f} % del metal de {first}, que está en "
        "tramos sin litología.",
        "## Topes y cobertura\n\n" + caps_text + "\n\n"
        f"La cobertura (`estimable`) mira solo {first}. Compósitos estimables de "
        f"{config.default_length_m:g} m con menos de {100 * config.min_coverage:g} % de su largo "
        f"ensayado en otros elementos: {_coverage_lines(result, config, elements)}. Para esos "
        "elementos conviene filtrar por `len_<elemento>`.",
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
        MetalBalanceError: si los compósitos no conservan el metal (no se escribe nada).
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
    caps = pd.read_parquet(inputs["grade_caps"])
    samples = prepare_samples(
        estimation_intervals(pd.read_parquet(inputs["intervals_merged"])),
        caps,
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
    check_metal(result)  # antes de escribir: un balance malo no deja tablas nuevas
    for length_m, table in result.tables.items():
        write_parquet_atomic(table, gold / f"{config.table_name(length_m)}.parquet")
    write_parquet_atomic(result.stats, gold / f"{STATS_TABLE}.parquet")
    write_parquet_atomic(result.balance, gold / f"{BALANCE_TABLE}.parquet")
    reports = paths.resolve("reports", root)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_composites_report(
            result, config, eda.elements, mixed_cap_notes(caps, domains, eda.elements[0])
        ),
        encoding="utf-8",
        newline="\n",
    )
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make composites`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una tabla gold, 2 si los compósitos no
        conservan el metal (no se escribe nada).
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
    except MetalBalanceError as exc:  # es un ValueError: va primero
        print(f"error: {exc}; no se escribió ninguna tabla", file=sys.stderr)
        return 2
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    counts = ", ".join(f"{len(t)} de {length:g} m" for length, t in result.tables.items())
    print(f"compósitos: {counts}; reporte en reports/{REPORT_NAME}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
