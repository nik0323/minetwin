"""Reporte automático de calidad de datos: `reports/data_quality.md` (tarea 1.5).

Reproduce y amplía la tabla de problemas de la auditoría (`data/auditoria_dataset.md` §2.3) con
cantidades **calculadas** desde silver, `quarantine`, `interval_gaps` y `load_audit`; no copia
números a mano. `build_quality_report` es pura y determinista (sin fecha de generación): el mismo
silver produce el mismo reporte. Uso: `python -m minetwin.silver.report` (o `make quality`).
"""

import argparse
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from minetwin.config import SilverConfig, find_project_root, load_project_config, load_silver_config
from minetwin.io.bronze import META_COLUMNS, bronze_metadata, read_bronze
from minetwin.schemas.silver import RULE_CODES
from minetwin.silver.build import SILVER_TABLES, read_silver
from minetwin.silver.tables import TABLES, SilverTables

DISCLAIMER = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235."
REPORT_NAME = "data_quality.md"

_ELEMENTS: tuple[tuple[str, str], ...] = (
    ("au_ppb", "ppb"),
    ("ag_ppm", "ppm"),
    ("as_ppm", "ppm"),
    ("cu_ppm", "ppm"),
    ("zn_ppm", "ppm"),
)
_ELEMENT_LABELS = {"ag_ppm": "Ag", "as_ppm": "As", "cu_ppm": "Cu", "zn_ppm": "Zn"}


@dataclass(frozen=True)
class BronzeSummary:
    """Lo que el reporte necesita saber de cada archivo crudo.

    Attributes:
        table_name: nombre de la tabla bronze.
        source_file: CSV de origen (relativo a `data/00_raw/`).
        delimiter: separador detectado.
        encoding: codificación detectada.
        columns: columnas del archivo, ya normalizadas (sin las de metadata de carga).
    """

    table_name: str
    source_file: str
    delimiter: str
    encoding: str
    columns: tuple[str, ...]


# --- formato -------------------------------------------------------------------------------------


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def markdown_table(
    headers: Sequence[str], rows: Sequence[Sequence[object]], numeric: set[str] | None = None
) -> str:
    """Tabla markdown (GitHub) sin dependencias externas.

    Args:
        headers: encabezados.
        rows: filas; cada valor se convierte a texto (`|` se escapa).
        numeric: encabezados de columnas alineadas a la derecha.

    Returns:
        La tabla, sin salto de línea final.
    """
    numeric = numeric or set()
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join("---:" if h in numeric else "---" for h in headers) + "|",
    ]
    if not rows:
        lines.append("| (sin filas) |" + " |" * (len(headers) - 1))
    lines.extend("| " + " | ".join(_cell(v) for v in row) + " |" for row in rows)
    return "\n".join(lines)


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def _num(value: float) -> str:
    """Número legible: entero si ≥ 1000 (sin notación científica), si no 4 cifras significativas."""
    return f"{value:.0f}" if abs(value) >= 1000 else f"{value:.4g}"


def _rule_order(rule: str) -> int:
    return RULE_CODES.index(rule) if rule in RULE_CODES else len(RULE_CODES)


# --- consultas sobre silver ----------------------------------------------------------------------


def _quarantined(tables: SilverTables, table: str, rule: str) -> pd.DataFrame:
    q = tables.quarantine
    return q[(q["table_name"] == table) & (q["rule"] == rule)]


def _keys(frame: pd.DataFrame, limit: int = 5) -> str:
    keys = sorted(set(frame["record_key"].tolist()))
    shown = ", ".join(keys[:limit])
    return shown + (f", … (+{len(keys) - limit})" if len(keys) > limit else "")


def _q_rows(
    tables: SilverTables, bronze: Mapping[str, BronzeSummary], config: SilverConfig
) -> list[list[object]]:
    assay, collar, survey, litho = tables.assay, tables.collar, tables.survey, tables.lithology

    semicolon = sorted(s.table_name for s in bronze.values() if s.delimiter == ";")
    nulls = [
        f"{_ELEMENT_LABELS[c]} {int(assay[c].isna().sum())}"
        for c in _ELEMENT_LABELS
        if assay[c].isna().any()
    ]
    censored = int(assay["au_below_dl"].sum())
    pct = 100 * censored / len(assay) if len(assay) else 0.0

    q6_assay = _quarantined(tables, "assay", "Q6")["detail"]
    same = int(q6_assay.str.contains("mismo intervalo").sum())
    partial = int(q6_assay.str.contains("traslape parcial").sum())
    q6_litho = len(_quarantined(tables, "lithology", "Q6"))

    gaps = tables.interval_gaps
    gap_text = (
        "; ".join(
            f"{_plural(len(g), 'gap', 'gaps')} ({(g['gap_to'] - g['gap_from']).sum():.1f} m) en "
            f"{'ensayos' if name == 'assay' else 'litología'}"
            for name, g in gaps.groupby("table_name", sort=True)
        )
        or "0 gaps"
    )

    # `upward` marca el dip positivo del dato original (aunque se haya invertido, Q11).
    flags = survey.groupby("hole_id")["upward"].agg(["any", "all"])
    upward = flags[flags["any"]]
    only_up = int(upward["all"].sum())

    suspect = collar[collar["coord_quality"] == "suspect"]
    coords = config.coordinates
    ranges = (
        "; ".join(
            f"{axis.upper()} = {column} [{collar[axis].min():.2f}, {collar[axis].max():.2f}]"
            for axis, column in (("x", coords.x), ("y", coords.y), ("z", coords.z))
        )
        if len(collar)
        else "sin collars"
    )

    mapping = tables.domain_mapping
    unnamed = sum(sum(1 for c in s.columns if c.startswith("unnamed_")) for s in bronze.values())

    def count(table: str, rule: str) -> int:
        return len(_quarantined(tables, table, rule))

    def listed(table: str, rule: str) -> str:
        return f"{count(table, rule)}: {_keys(_quarantined(tables, table, rule))}"

    q2 = (
        f"{_plural(len(semicolon), 'archivo', 'archivos')} con `;` ({', '.join(semicolon)})"
        if semicolon
        else "ninguno"
    )
    q6 = (
        f"{len(q6_assay)} ensayos ({same} repiten el intervalo de otro, "
        f"{partial} con traslape parcial); {q6_litho} litologías"
    )
    q6_action = (
        "se conserva una de cada grupo con el mismo intervalo, elegida al azar (semilla "
        f"{config.duplicate_samples_seed}); el resto y los traslapes parciales a cuarentena"
        if config.duplicate_samples_seed is not None
        else "cuarentena (todas las filas involucradas)"
    )
    q11_action = (
        "dip positivo = hacia abajo (dato del usuario): se guarda −|dip|; "
        "`upward` marca el original"
        if config.positive_dip_is_down
        else "marca `upward`; convención a confirmar"
    )
    q12_action = "`coord_quality = suspect`; " + (
        "fuera de la estimación (`for_estimation = false`)"
        if config.suspect_collars.exclude_from_estimation
        else "siguen en la estimación"
    )
    code13 = int((litho["rock_code"] == 13).sum())
    q10 = _plural(code13, "intervalo", "intervalos") + " con Rock_Code 13 → Breccia"
    q11 = (
        f"{_plural(len(upward), 'sondaje', 'sondajes')} ({only_up} solo con dip positivo, "
        f"{len(upward) - only_up} con signos mezclados)"
    )
    q12 = _plural(len(suspect), "collar", "collars")
    if len(suspect):
        q12 += f": {_keys(suspect.rename(columns={'hole_id': 'record_key'}), 6)}"
    q14 = (
        f"{len(mapping)} descripciones → {mapping['domain'].nunique()} dominios; "
        f"{count('lithology', 'Q14')} en cuarentena"
    )
    q15 = (
        _plural(unnamed, "columna sin nombre descartada", "columnas sin nombre descartadas")
        + f"; {count('lithology', 'Q15')} filas con dato en ellas"
    )
    dl = f"{config.au_detection_limit_ppb:g}"

    return [
        [
            "Q1",
            "`HOLE_NUMBER` con espacios de relleno",
            f"corregido en ingesta en {len(bronze)} tablas",
            "`strip()` en bronze",
        ],
        ["Q2", "Separador distinto", q2, "detección automática en bronze"],
        [
            "Q3",
            "`-99` = sin dato",
            "nulos en silver: " + (", ".join(nulls) or "ninguno"),
            "→ `NULL` en bronze",
        ],
        [
            "Q4",
            f"Au censurado (≤ DL = {dl} ppb)",
            f"{censored} de {len(assay)} ensayos ({pct:.1f} %)",
            "`au_below_dl`, `au_dl`; se conserva el valor [SUPUESTO DL]",
        ],
        ["Q5", "Largo ≤ 0", count("assay", "Q5") + count("lithology", "Q5"), "cuarentena"],
        ["Q6", "Intervalos traslapados", q6, q6_action],
        ["Q7", "Gaps entre intervalos", gap_text, "válidos; tabla `interval_gaps`"],
        [
            "Q8",
            "Collars duplicados idénticos",
            listed("collar", "Q8"),
            "se conserva la primera copia",
        ],
        ["Q9", "Collar sin survey", listed("collar", "Q9"), "cuarentena"],
        ["Q10", "Rock_Code 13 sin dominio", q10, "dominio por descripción (`domain_mapping.csv`)"],
        ["Q11", "Dip positivo", q11, q11_action],
        ["Q12", "Coordenadas con espaciamiento constante", q12, q12_action],
        [
            "Q13",
            "Coordenadas de grilla local, con el este y el norte cruzados",
            ranges,
            "ejes corregidos (ADR-047); grilla local en m",
        ],
        ["Q14", "Codificación en formato ancho", q14, "`configs/domain_mapping.csv` + regla Q14"],
        ["Q15", "Columnas vacías sin nombre", q15, "se descartan en silver"],
    ]


def _load_section(tables: SilverTables, bronze: Mapping[str, BronzeSummary]) -> str:
    rows = []
    for audit in tables.load_audit.itertuples(index=False):
        summary = bronze[str(audit.table_name)]
        rows.append(
            [
                audit.table_name,
                summary.source_file,
                f"`{summary.delimiter}`",
                summary.encoding,
                audit.rows_in,
                audit.rows_ok,
                audit.rows_quarantined,
                f"`{audit.load_id}`",
            ]
        )
    headers = [
        "tabla",
        "archivo",
        "separador",
        "codificación",
        "bronze",
        "silver",
        "cuarentena",
        "load_id",
    ]
    return markdown_table(headers, rows, numeric={"bronze", "silver", "cuarentena"})


def _other_rules(tables: SilverTables) -> str:
    q = tables.quarantine
    other = q[~q["rule"].str.match(r"^Q\d+$")]
    counts = other.groupby(["table_name", "rule"]).size().reset_index(name="n")
    rows = [[str(t), str(r), int(n)] for t, r, n in counts.itertuples(index=False, name=None)]
    return markdown_table(["tabla", "regla", "filas"], rows, numeric={"filas"})


def _quarantine_detail(tables: SilverTables, max_examples: int) -> str:
    q = tables.quarantine
    if q.empty:
        return "Sin filas en cuarentena."
    blocks = []
    pairs = {(str(t), str(r)) for t, r in zip(q["table_name"], q["rule"], strict=True)}
    for table, rule in sorted(pairs, key=lambda pair: (pair[0], _rule_order(pair[1]))):
        group = q[(q["table_name"] == table) & (q["rule"] == rule)]
        ordered = group.sort_values("source_row")
        rows = [
            [r.record_key, r.source_row, r.detail]
            for r in ordered.head(max_examples).itertuples(index=False)
        ]
        block = f"### {table} · {rule} ({len(group)})\n\n" + markdown_table(
            ["clave", "línea", "detalle"], rows, numeric={"línea"}
        )
        if len(group) > max_examples:
            block += f"\n\n… y {len(group) - max_examples} más."
        blocks.append(block)
    return "\n\n".join(blocks)


def _silver_summary(tables: SilverTables) -> str:
    litho = tables.lithology.assign(length=lambda d: d["depth_to"] - d["depth_from"])
    domains = (
        litho.groupby(["domain_group", "domain"], sort=True)["length"]
        .agg(["size", "sum"])
        .reset_index()
    )
    domain_rows = [
        [str(g), str(d), int(n), f"{float(m):.1f}"]
        for g, d, n, m in domains.itertuples(index=False, name=None)
    ]

    assay = tables.assay
    element_rows = []
    for column, unit in _ELEMENTS:
        values = assay[column].dropna()
        element_rows.append(
            [
                column,
                unit,
                len(values),
                int(assay[column].isna().sum()),
                _num(float(values.median())) if len(values) else "—",
                _num(float(values.quantile(0.95))) if len(values) else "—",
                _num(float(values.max())) if len(values) else "—",
            ]
        )

    campaigns = tables.collar.assign(campaign=tables.collar["campaign"].astype("Int64"))
    by_campaign = assay.merge(campaigns[["hole_id", "campaign"]], on="hole_id", how="left")
    campaign_rows = []
    years: list[int] = sorted(int(y) for y in campaigns["campaign"].dropna().unique().tolist())
    for year in years:
        holes = int((campaigns["campaign"] == year).sum())
        assays = by_campaign[by_campaign["campaign"] == year]
        censored = int(assays["au_below_dl"].sum())
        pct = f"{100 * censored / len(assays):.1f}" if len(assays) else "—"
        campaign_rows.append([year, holes, len(assays), censored, pct])

    return "\n\n".join(
        [
            "### Dominios (litología)\n\n"
            + markdown_table(
                ["grupo", "dominio", "intervalos", "metros"],
                domain_rows,
                numeric={"intervalos", "metros"},
            ),
            "### Leyes (ensayos en silver)\n\n"
            + markdown_table(
                ["variable", "unidad", "n", "nulos", "P50", "P95", "máx."],
                element_rows,
                numeric={"n", "nulos", "P50", "P95", "máx."},
            ),
            "### Campañas\n\n"
            + markdown_table(
                ["campaña", "sondajes", "ensayos", "Au censurado", "% censurado"],
                campaign_rows,
                numeric={"sondajes", "ensayos", "Au censurado", "% censurado"},
            ),
        ]
    )


def build_quality_report(
    tables: SilverTables,
    bronze: Mapping[str, BronzeSummary],
    config: SilverConfig,
    *,
    max_examples: int = 10,
) -> str:
    """Arma el reporte de calidad en markdown (función pura y determinista).

    Args:
        tables: tablas silver validadas.
        bronze: resumen de cada archivo crudo por nombre de tabla.
        config: parámetros de silver (para citar los supuestos).
        max_examples: filas de ejemplo por regla en el detalle de la cuarentena.

    Returns:
        El reporte, terminado en salto de línea.
    """
    sections = [
        "# Reporte de calidad de datos",
        f"> {DISCLAIMER}\n>\n"
        "> Generado por `make quality` desde `data/02_silver/`; no editar a mano. "
        "Reproduce y amplía la tabla §2.3 de `data/auditoria_dataset.md` "
        "con cantidades calculadas.",
        "## 1. Cargas\n\n" + _load_section(tables, bronze),
        "## 2. Problemas de calidad (Q1–Q15)\n\n"
        + markdown_table(
            ["#", "problema", "cantidad", "tratamiento"], _q_rows(tables, bronze, config)
        ),
        "## 3. Otras reglas\n\nValidaciones de esquema que no están en la auditoría "
        "(TYPE, RANGE, PK, FK, LENGTH).\n\n" + _other_rules(tables),
        "## 4. Detalle de la cuarentena\n\n" + _quarantine_detail(tables, max_examples),
        "## 5. Resumen de silver\n\n" + _silver_summary(tables),
    ]
    return "\n\n".join(sections) + "\n"


# --- E/S -----------------------------------------------------------------------------------------


def read_bronze_summaries(bronze_dir: Path) -> dict[str, BronzeSummary]:
    """Resume los archivos bronze que usa silver (separador, codificación, columnas).

    Args:
        bronze_dir: directorio `data/01_bronze/`.

    Returns:
        Un resumen por tabla.
    """
    summaries = {}
    for table in TABLES:
        arrow = read_bronze(bronze_dir / f"{table}.parquet")
        meta = bronze_metadata(arrow)
        summaries[table] = BronzeSummary(
            table_name=table,
            source_file=meta["source_file"],
            delimiter=meta["delimiter"],
            encoding=meta["encoding"],
            columns=tuple(c for c in arrow.column_names if c not in META_COLUMNS),
        )
    return summaries


def read_silver_tables(silver_dir: Path) -> SilverTables:
    """Lee todas las tablas silver.

    Args:
        silver_dir: directorio `data/02_silver/`.

    Returns:
        Las tablas, con los tipos con que se escribieron.
    """
    return SilverTables(**{name: read_silver(silver_dir, name) for name in SILVER_TABLES})


def write_quality_report(
    silver_dir: Path, bronze_dir: Path, out_path: Path, config: SilverConfig
) -> str:
    """Genera el reporte desde los Parquet y lo escribe (UTF-8, fin de línea LF).

    Args:
        silver_dir: directorio `data/02_silver/`.
        bronze_dir: directorio `data/01_bronze/`.
        out_path: ruta del markdown (`reports/data_quality.md`).
        config: parámetros de silver.

    Returns:
        El texto escrito.
    """
    text = build_quality_report(
        read_silver_tables(silver_dir), read_bronze_summaries(bronze_dir), config
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8", newline="\n")
    return text


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos.

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si el reporte se escribió, 1 si faltan bronze o silver.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.silver.report", description="Escribe reports/data_quality.md."
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    project = load_project_config(root / "configs" / "project.yaml")
    config = load_silver_config(root / "configs" / "silver.yaml")
    out = project.paths.resolve("reports", root) / REPORT_NAME
    try:
        write_quality_report(
            project.paths.resolve("silver", root),
            project.paths.resolve("bronze", root),
            out,
            config,
        )
    except FileNotFoundError as exc:
        print(f"error: {exc} (corre `make bronze` y `make silver`)", file=sys.stderr)
        return 1
    print(f"reporte escrito en {out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
