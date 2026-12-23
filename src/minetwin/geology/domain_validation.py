"""Validación de dominios de estimación: leyes por dominio, contactos y reporte (tarea 3.1).

PLAN §6 M2. Diseño en `docs/superpowers/specs/2026-12-17-validacion-dominios-design.md`. Los
contactos se analizan en dos niveles:

- **litológico** (8 dominios): un contacto duro entre litologías que se estiman juntas pide revisar
  la agrupación; uno blando o sin contraste la respalda.
- **estimación** (`configs/domains.yaml`): fija el tipo de borde que usará el kriging. Duro = cada
  dominio solo con sus muestras; blando = se comparten muestras en la franja `near_m`.

Entrada: gold `intervals_merged`. Salidas: tablas gold `domain_contacts`, `contact_profiles`,
`contact_classes`, `domain_grade_stats` y `reports/dominios.md`.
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
    DomainsConfig,
    find_project_root,
    load_domains_config,
    load_eda_config,
    load_project_config,
    load_silver_config,
)
from minetwin.drillholes.merged import estimation_intervals
from minetwin.geology.contacts import classify_contacts, contact_profiles, find_contacts
from minetwin.geostats.eda import AU, grades
from minetwin.geostats.stats import weighted_stats
from minetwin.io.parquet import write_parquet_atomic

REPORT_NAME: Final = "dominios.md"
TABLES: Final = ("domain_contacts", "contact_profiles", "contact_classes", "domain_grade_stats")
DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"
LEVELS: Final = ("litológico", "estimación")
STATS_COLUMNS: Final = (
    "level",
    "domain",
    "estimation_domain",
    "n",
    "metres",
    "mean_gpt",
    "cv",
    "p10_gpt",
    "p25_gpt",
    "p50_gpt",
    "p75_gpt",
    "p90_gpt",
    "max_gpt",
)


def assign_estimation_domains(merged: pd.DataFrame, config: DomainsConfig) -> pd.DataFrame:
    """Reemplaza el dominio litológico por su dominio de estimación.

    Args:
        merged: tabla con columna `domain` (litológico; nulo = sin litología).
        config: agrupación de `configs/domains.yaml`.

    Returns:
        Copia con `domain` = código del dominio de estimación (nulo donde no había litología).

    Raises:
        ValueError: si hay dominios litológicos sin dominio de estimación.
    """
    mapping = config.estimation_domain_of()
    present = set(merged["domain"].dropna().astype(str))
    unknown = sorted(present - set(mapping))
    if unknown:
        raise ValueError(f"dominios litológicos sin dominio de estimación: {unknown}")
    out = merged.copy()
    out["domain"] = merged["domain"].map(mapping)
    return out


def domain_grade_stats(
    merged: pd.DataFrame, config: DomainsConfig, factor: float, dl_ppb: float
) -> pd.DataFrame:
    """Estadística de Au ponderada por largo, por dominio litológico y de estimación.

    Args:
        merged: gold `intervals_merged` (Au en ppb).
        config: agrupación de dominios.
        factor: fracción del límite de detección para el Au censurado (adimensional).
        dl_ppb: límite de detección de Au (ppb).

    Returns:
        `STATS_COLUMNS` (leyes en g/t, metros en m).
    """
    assayed = merged[merged["sample_id"].notna() & merged["domain"].notna()].copy()
    assayed["au_gpt"] = grades(assayed, AU, factor, dl_ppb) / 1000.0
    assayed["length"] = assayed["depth_to"] - assayed["depth_from"]
    mapping = config.estimation_domain_of()
    assayed["estimation_domain"] = assayed["domain"].map(mapping)
    rows = []
    for level, column in (("estimación", "estimation_domain"), ("litológico", "domain")):
        for domain, part in assayed.groupby(column, sort=True):
            s = weighted_stats(
                part["au_gpt"].to_numpy(dtype=float), part["length"].to_numpy(dtype=float)
            )
            rows.append(
                {
                    "level": level,
                    "domain": str(domain),
                    "estimation_domain": (
                        str(domain) if level == "estimación" else mapping[str(domain)]
                    ),
                    "n": s.n,
                    "metres": s.total_weight,
                    "mean_gpt": s.mean,
                    "cv": s.cv,
                    **{f"p{q}_gpt": s.quantiles[q] for q in (10, 25, 50, 75, 90)},
                    "max_gpt": s.maximum,
                }
            )
    return pd.DataFrame(rows, columns=list(STATS_COLUMNS))


@dataclass(frozen=True)
class DomainValidation:
    """Tablas de la validación (cada tabla de contactos lleva la columna `level`).

    Attributes:
        contacts: `domain_contacts`.
        profiles: `contact_profiles` (Au g/t por distancia al contacto, m).
        classes: `contact_classes` (tipo de contacto por par).
        stats: `domain_grade_stats`.
    """

    contacts: pd.DataFrame
    profiles: pd.DataFrame
    classes: pd.DataFrame
    stats: pd.DataFrame


def build_domain_validation(
    merged: pd.DataFrame,
    config: DomainsConfig,
    factor: float,
    dl_ppb: float,
    tolerance_m: float,
) -> DomainValidation:
    """Calcula la validación de dominios en los dos niveles (puro).

    Args:
        merged: gold `intervals_merged`.
        config: dominios de estimación y parámetros de contactos.
        factor: fracción del límite de detección para el Au censurado (adimensional).
        dl_ppb: límite de detección de Au (ppb).
        tolerance_m: separación máxima entre cuerpos contiguos (m, `configs/silver.yaml`).

    Returns:
        Tablas de contactos, perfiles, clases y estadística.
    """
    frames: dict[str, list[pd.DataFrame]] = {"contacts": [], "profiles": [], "classes": []}
    levels = (("litológico", merged), ("estimación", assign_estimation_domains(merged, config)))
    for level, data in levels:
        contacts = find_contacts(data, tolerance_m)
        profiles = contact_profiles(data, contacts, config.contacts, factor, dl_ppb)
        classes = classify_contacts(profiles, contacts, config.contacts)
        for name, table in (("contacts", contacts), ("profiles", profiles), ("classes", classes)):
            frames[name].append(table.assign(level=level))
    joined = {
        name: pd.concat(parts, ignore_index=True).pipe(
            lambda df: df[["level", *[c for c in df.columns if c != "level"]]]
        )
        for name, parts in frames.items()
    }
    return DomainValidation(
        contacts=joined["contacts"],
        profiles=joined["profiles"],
        classes=joined["classes"],
        stats=domain_grade_stats(merged, config, factor, dl_ppb),
    )


def _num(value: object, digits: int = 2) -> str:
    number = float(value)  # type: ignore[arg-type]
    if np.isnan(number):
        return "—"
    return f"{number:,.{digits}f}".replace(",", " ")


def _cell(text: str) -> str:
    """Escapa `|` dentro de una celda (los pares de dominios se escriben `A|B`)."""
    return text.replace("|", "\\|")


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = ["| " + " | ".join(map(_cell, header)) + " |", "|" + "---|" * len(header)]
    return "\n".join(lines + ["| " + " | ".join(map(_cell, r)) + " |" for r in rows])


def _stats_rows(stats: pd.DataFrame, level: str) -> list[list[str]]:
    part = stats[stats["level"] == level]
    return [
        [
            str(r["domain"]),
            *([str(r["estimation_domain"])] if level == "litológico" else []),
            str(int(r["n"])),
            _num(r["metres"], 0),
            _num(r["mean_gpt"], 3),
            _num(r["cv"]),
            _num(r["p50_gpt"], 3),
            _num(r["p90_gpt"], 3),
        ]
        for r in part.to_dict("records")
    ]


def _class_rows(classes: pd.DataFrame, level: str) -> list[list[str]]:
    part = classes[classes["level"] == level]
    return [
        [
            str(r["pair"]),
            str(int(r["n_contacts"])),
            f"{_num(r['near_a_gpt'], 3)} / {_num(r['near_b_gpt'], 3)}",
            f"{_num(r['far_a_gpt'], 3)} / {_num(r['far_b_gpt'], 3)}",
            _num(r["retention"]),
            f"**{r['kind']}**",
        ]
        for r in part.to_dict("records")
    ]


def _grouping_lines(result: DomainValidation, config: DomainsConfig) -> list[str]:
    mapping = config.estimation_domain_of()
    lines = []
    lith = result.classes[result.classes["level"] == "litológico"]
    for r in lith.to_dict("records"):
        a, b = str(r["domain_a"]), str(r["domain_b"])
        if mapping.get(a) != mapping.get(b):
            continue
        kind = str(r["kind"])
        if kind in ("blando", "sin contraste"):
            verdict = "respalda la agrupación"
        elif kind == "sin datos":
            verdict = "sin datos para juzgar"
        else:
            verdict = "revisar la agrupación"
        lines.append(f"- {a} y {b} (en {mapping[a]}): {kind}; {verdict}.")
    return lines or ["- Ningún dominio de estimación agrupa litologías con contactos entre sí."]


def _border_lines(result: DomainValidation) -> list[str]:
    est = result.classes[result.classes["level"] == "estimación"]
    rules = {
        "duro": "borde duro: cada dominio se estima solo con sus muestras",
        "blando": "borde blando: se comparten muestras cerca del contacto",
        "sin contraste": "sin contraste de ley: el borde puede tratarse como blando",
        "invertido": "la ley se invierte junto al borde: revisar antes de estimar (como duro)",
        "anomalía de contacto": "ley anómala solo junto al borde: tratar como duro y revisar",
        "sin datos": "sin datos suficientes: tratar como duro hasta tener más contactos",
    }
    return [f"- {r['pair']}: {rules[str(r['kind'])]}." for r in est.to_dict("records")]


def build_domain_report(result: DomainValidation, config: DomainsConfig) -> str:
    """Texto de `reports/dominios.md` (puro y determinista, sin fecha de ejecución).

    Args:
        result: salida de `build_domain_validation`.
        config: dominios y parámetros de contactos.

    Returns:
        Markdown del reporte.
    """
    c = config.contacts
    groups = _table(
        ["Dominio de estimación", "Litologías"],
        [[code, ", ".join(members)] for code, members in config.estimation_domains.items()],
    )
    stats_header = ["Dominio", "Tramos", "Metros", "Au medio (g/t)", "CV", "P50 (g/t)", "P90 (g/t)"]
    lith_header = [stats_header[0], "Estimación", *stats_header[1:]]
    class_header = ["Par A|B", "Contactos", "Cerca A / B (g/t)", "Lejos A / B (g/t)",
                    "Retención", "Tipo"]  # fmt: skip
    sections = [
        "# Validación de dominios (tarea 3.1)",
        f"> {DISCLAIMER}.",
        "## 1. Dominios de estimación\n\n"
        "`[SUPUESTO: agrupación inicial del PLAN M2; N.R va solo por decisión del usuario]` "
        "(`configs/domains.yaml`).\n\n" + groups,
        "## 2. Leyes de Au por dominio\n\nPonderadas por largo; Au censurado = factor · DL "
        "(`configs/eda.yaml`), sin desagrupar ni topar.\n\n### Dominios de estimación\n\n"
        + _table(stats_header, _stats_rows(result.stats, "estimación"))
        + "\n\n### Dominios litológicos\n\n"
        + _table(lith_header, _stats_rows(result.stats, "litológico")),
        "## 3. Contactos entre dominios litológicos\n\n"
        f"Distancia a lo largo del sondaje, clases de {c.bin_m:g} m hasta {c.max_distance_m:g} m; "
        f"cerca = hasta {c.near_m:g} m del contacto. Salto = ln(B / A); retención = salto cerca / "
        f"salto lejos. Duro si la retención es ≥ {c.hard_ratio:g}, blando si está entre 0 y ese "
        "valor, invertido si es negativa (cerca del borde manda el otro lado). Sin contraste si ni "
        f"lejos ni cerca la razón de medias llega a {c.min_contrast:g}; anomalía de contacto si "
        f"solo llega cerca. Sin datos con menos de {c.min_contacts} contactos o de "
        f"{c.min_metres:g} m por franja `[SUPUESTO: configs/domains.yaml]`. Los tramos de cuerpos "
        "delgados aportan a los dos contactos del cuerpo. Las medias cercanas al límite de "
        "detección dependen del factor de imputación de los censurados.\n\n"
        + _table(class_header, _class_rows(result.classes, "litológico")),
        "## 4. ¿Respaldan los contactos la agrupación?\n\n"
        + "\n".join(_grouping_lines(result, config)),
        "## 5. Bordes entre dominios de estimación\n\n"
        + _table(class_header, _class_rows(result.classes, "estimación"))
        + "\n\n"
        + "\n".join(_border_lines(result)),
    ]
    return "\n\n".join(sections) + "\n"


def write_domain_validation(root: Path) -> DomainValidation:
    """Lee `intervals_merged`, calcula la validación y escribe las tablas gold y el reporte.

    Args:
        root: raíz del repositorio.

    Returns:
        Resultado de la validación.

    Raises:
        FileNotFoundError: si falta `intervals_merged`.
    """
    paths = load_project_config(root / "configs" / "project.yaml").paths
    config = load_domains_config(root / "configs" / "domains.yaml")
    factor = load_eda_config(root / "configs" / "eda.yaml").censored.factor
    silver = load_silver_config(root / "configs" / "silver.yaml")
    gold = paths.resolve("gold", root)
    source = gold / "intervals_merged.parquet"
    if not source.is_file():
        raise FileNotFoundError(f"falta {source}: corre antes la tarea 2.2 (intervals_merged)")
    result = build_domain_validation(
        estimation_intervals(pd.read_parquet(source)),
        config,
        factor,
        silver.au_detection_limit_ppb,
        silver.interval_tolerance_m,
    )
    for name, table in zip(
        TABLES, (result.contacts, result.profiles, result.classes, result.stats), strict=True
    ):
        write_parquet_atomic(table, gold / f"{name}.parquet")
    reports = paths.resolve("reports", root)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_domain_report(result, config), encoding="utf-8", newline="\n"
    )
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make domains`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta `intervals_merged`.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.geology.domain_validation",
        description="Validación de dominios → reports/dominios.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        result = write_domain_validation(root)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    lith = result.classes[result.classes["level"] == "litológico"]
    print(f"dominios: {len(lith)} pares litológicos, reporte en reports/{REPORT_NAME}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
