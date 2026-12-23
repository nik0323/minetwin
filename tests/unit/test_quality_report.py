"""Pruebas del reporte automático de calidad de datos (tarea 1.5)."""

import dataclasses
from pathlib import Path

import pandas as pd
import pytest

from minetwin.config import SilverConfig, find_project_root
from minetwin.geology.domains import load_domain_mapping
from minetwin.io.bronze import to_arrow, write_bronze
from minetwin.io.readers import parse_csv_text
from minetwin.silver.build import build_silver_from_bronze
from minetwin.silver.report import (
    DISCLAIMER,
    BronzeSummary,
    build_quality_report,
    main,
    markdown_table,
    read_bronze_summaries,
    write_quality_report,
)
from minetwin.silver.tables import SilverTables, build_silver

ROOT = find_project_root(Path(__file__).parent)
MAPPING = load_domain_mapping(ROOT / "configs" / "domain_mapping.csv")
CONFIG = SilverConfig.model_validate(
    {
        "coordinates": {"x": "eastwest_decimal", "y": "northsouth_decimal", "z": "elevation"},
        "au_detection_limit_ppb": 5.0,
        "interval_tolerance_m": 0.001,
        "length_tolerance_m": 0.01,
        "suspect_collars": {
            "min_points": 5,
            "tolerance_m": 0.01,
            "exclude_from_estimation": True,
        },
        "domain_mapping_csv": "configs/domain_mapping.csv",
        "positive_dip_is_down": False,
        "duplicate_samples_seed": None,
    }
)
SHA = "d" * 64

CSV = {
    "collar": (
        "HOLE_NUMBER,northsouth_decimal,eastwest_decimal,elevation\n"
        "05QD-179  ,2534802.48,6713823.27,2033.06\n"
        "08QD-200,2534900,6713900,2040\n"
        "07QD-463,2535128.01,6713367,2060\n"
        "07QD-463,2535128.01,6713367,2060\n"
    ),
    "survey": (
        "HOLE_NUMBER,DEPTH,azimuth_decimal,dip_decimal\n"
        "05QD-179,0,228,-60\n05QD-179,50,229,-61\n08QD-200,0,90,12\n08QD-200,30,90,-2\n"
        "07QD-459,0,NULL,NULL\n"
    ),
    "assay": (
        "HOLE_NUMBER;depth_from;depth_to;Length;Ag_ppm_Lab;Au_ppb_Lab;As_ppm_Lab;Cu_ppm_Lab;"
        "Zn_ppm_Lab;SAMPLE_NUMBER\n"
        "05QD-179;0;2;2;-99;5;10;3;-99;S1\n"
        "05QD-179;2;4;2;1.5;2500;800;12;40;S2\n"
        "05QD-179;6;8;2;0.4;2.5;30;5;-99;S3\n"
        "05QD-179;6;8;2;0.5;3;31;5;-99;S4\n"
        "05QD-179;50.6;25.3;-25.3;1;1;1;1;1;S5\n"
        "08QD-200;0;2;2;2;120;55;8;9;S6\n"
    ),
    "lithology": (
        "HOLE_NUMBER,depth_from,depth_to,rock_type,short_description,Rock_Domain,Rock_Code,,\n"
        "05QD-179,0,5,MRWH,Marble White,Marble,4,,\n"
        "05QD-179,5,9,MRBX,Marble Breccia,,13,,\n"
        "05QD-179,9,12,MRBA,Marble Breccia,,2,,\n"
        "08QD-200,0,3,QDP,Quartz diorte porphy,QDP,7,,\n"
        "08QD-200,2,4,QDP,Quartz diorte porphy,QDP,7,,\n"
    ),
}


def bronze_frames() -> tuple[dict[str, pd.DataFrame], dict[str, BronzeSummary]]:
    frames: dict[str, pd.DataFrame] = {}
    summaries: dict[str, BronzeSummary] = {}
    for table, text in CSV.items():
        raw = parse_csv_text(text, missing_sentinels=frozenset({-99.0}))
        frames[table] = to_arrow(
            raw, table_name=table, source_file=f"{table}.csv", source_sha256=SHA
        ).to_pandas()
        summaries[table] = BronzeSummary(
            table_name=table,
            source_file=f"{table}.csv",
            delimiter=raw.delimiter,
            encoding=raw.encoding,
            columns=raw.columns,
        )
    return frames, summaries


@pytest.fixture(scope="module")
def silver() -> SilverTables:
    frames, _ = bronze_frames()
    return build_silver(frames, dict.fromkeys(frames, SHA), CONFIG, MAPPING)


@pytest.fixture(scope="module")
def report(silver: SilverTables) -> str:
    return build_quality_report(silver, bronze_frames()[1], CONFIG)


def row_of(report: str, rule: str) -> str:
    """Fila de la tabla Q1–Q15 para una regla."""
    return next(line for line in report.splitlines() if line.startswith(f"| {rule} |"))


# --- tabla markdown ------------------------------------------------------------------------------


def test_markdown_table_escapes_pipes_and_aligns_numbers() -> None:
    table = markdown_table(["a", "n"], [["x|y", 3], ["z", 10]], numeric={"n"})
    assert table.splitlines() == ["| a | n |", "|---|---:|", "| x\\|y | 3 |", "| z | 10 |"]


def test_markdown_table_without_rows() -> None:
    assert markdown_table(["a"], []) == "| a |\n|---|\n| (sin filas) |"


# --- contenido -----------------------------------------------------------------------------------


def test_report_has_disclaimer_and_sections(report: str) -> None:
    assert report.startswith("# Reporte de calidad de datos\n")
    assert DISCLAIMER in report
    for heading in (
        "## 1. Cargas",
        "## 2. Problemas de calidad (Q1–Q15)",
        "## 3. Otras reglas",
        "## 4. Detalle de la cuarentena",
        "## 5. Resumen de silver",
    ):
        assert heading in report


def test_load_section_lists_each_file(report: str) -> None:
    assert "| assay | assay.csv | `;` | utf-8 | 6 | 3 | 3 |" in report
    assert "| collar | collar.csv | `,` | utf-8 | 4 | 2 | 2 |" in report


def test_q_rows_are_computed(report: str) -> None:
    assert "1 archivo con `;` (assay)" in row_of(report, "Q2")
    assert "Ag 1, Zn 1" in row_of(report, "Q3")  # nulos en silver (S1; S3 y S4 están en Q6)
    assert "1 de 3 ensayos (33.3 %)" in row_of(report, "Q4")
    assert "| 1 |" in row_of(report, "Q5")
    assert "2 ensayos (2 repiten el intervalo de otro, 0 con traslape parcial)" in row_of(
        report, "Q6"
    )
    assert "1 gap (2.0 m) en ensayos" in row_of(report, "Q7")
    assert "07QD-463" in row_of(report, "Q8")
    assert "07QD-463" in row_of(report, "Q9")
    assert "1 intervalo con Rock_Code 13 → Breccia" in row_of(report, "Q10")
    assert "1 sondaje (0 solo con dip positivo, 1 con signos mezclados)" in row_of(report, "Q11")
    assert "0 collars" in row_of(report, "Q12")
    assert "fuera de la estimación" in row_of(report, "Q12")
    assert "X = eastwest_decimal" in row_of(report, "Q13")
    assert "26 descripciones → 8 dominios; 1 en cuarentena" in row_of(report, "Q14")
    assert "2 columnas sin nombre descartadas" in row_of(report, "Q15")


def test_other_rules_and_detail(report: str) -> None:
    assert "| survey | TYPE | 1 |" in report
    assert "azimuth_decimal: valor no numérico 'NULL'" in report
    assert "mismo intervalo que S4" in report


def test_detail_follows_rule_order(report: str) -> None:
    # Dentro de una tabla, las reglas siguen RULE_CODES (Q5 antes que Q6 antes que Q14).
    assert report.index("### assay · Q5") < report.index("### assay · Q6")
    assert report.index("### collar · Q8") < report.index("### collar · Q9")
    assert report.index("### lithology · Q6") < report.index("### lithology · Q14")


def test_large_values_are_not_in_scientific_notation(report: str) -> None:
    assert "e+0" not in report
    assert "| 2500 |" in report  # máximo de Au del fixture


def test_empty_quarantine(silver: SilverTables) -> None:
    clean = dataclasses.replace(silver, quarantine=silver.quarantine.head(0))
    text = build_quality_report(clean, bronze_frames()[1], CONFIG)
    assert "Sin filas en cuarentena." in text
    assert "| (sin filas) |" in text  # sección 3 sin otras reglas


def test_detail_is_truncated(silver: SilverTables) -> None:
    text = build_quality_report(silver, bronze_frames()[1], CONFIG, max_examples=1)
    assert "… y 1 más" in text


def test_silver_summary(report: str) -> None:
    assert "| Breccia | Breccia | 1 | 4.0 |" in report
    assert "| au_ppb | ppb | 3 | 0 |" in report
    assert "| 2005 | 1 |" in report


def test_report_is_deterministic(silver: SilverTables) -> None:
    summaries = bronze_frames()[1]
    assert build_quality_report(silver, summaries, CONFIG) == build_quality_report(
        silver, summaries, CONFIG
    )


# --- E/S -----------------------------------------------------------------------------------------


def write_bronze_dir(bronze_dir: Path) -> None:
    for table, text in CSV.items():
        raw = parse_csv_text(text, missing_sentinels=frozenset({-99.0}))
        write_bronze(
            to_arrow(raw, table_name=table, source_file=f"{table}.csv", source_sha256=SHA),
            bronze_dir / f"{table}.parquet",
        )


def test_read_bronze_summaries(tmp_path: Path) -> None:
    write_bronze_dir(tmp_path)
    summaries = read_bronze_summaries(tmp_path)
    assert summaries["assay"].delimiter == ";"
    assert summaries["lithology"].columns[-2:] == ("unnamed_7", "unnamed_8")
    assert "_load_id" not in summaries["collar"].columns


def test_write_quality_report_from_files(tmp_path: Path) -> None:
    write_bronze_dir(tmp_path / "bronze")
    build_silver_from_bronze(tmp_path / "bronze", tmp_path / "silver", CONFIG, MAPPING)
    out = tmp_path / "reports" / "data_quality.md"
    write_quality_report(tmp_path / "silver", tmp_path / "bronze", out, CONFIG)
    text = out.read_text(encoding="utf-8")
    assert text.endswith("\n")
    assert "| Q5 |" in text


def write_project(root: Path) -> None:
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    configs = root / "configs"
    configs.mkdir()
    (configs / "project.yaml").write_text(
        "name: t\nseed: 1\ncrs: null\npaths:\n"
        "  raw: data/00_raw\n  bronze: data/01_bronze\n  silver: data/02_silver\n"
        "  gold: data/03_gold\n  models: data/04_models\n  quarantine: data/quarantine\n"
        "  public: data/public\n  reports: reports\n  raw_manifest: data/raw_manifest.json\n"
        "logging:\n  level: INFO\n  format: console\n",
        encoding="utf-8",
    )
    (configs / "silver.yaml").write_text(
        (ROOT / "configs" / "silver.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_project(tmp_path)
    write_bronze_dir(tmp_path / "data" / "01_bronze")
    build_silver_from_bronze(
        tmp_path / "data" / "01_bronze", tmp_path / "data" / "02_silver", CONFIG, MAPPING
    )
    assert main(["--root", str(tmp_path)]) == 0
    assert (tmp_path / "reports" / "data_quality.md").is_file()
    assert "data_quality.md" in capsys.readouterr().out


def test_cli_without_silver_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_project(tmp_path)
    assert main(["--root", str(tmp_path)]) == 1
    assert "make silver" in capsys.readouterr().err


def test_q6_and_q11_rows_follow_user_decisions() -> None:
    config = SilverConfig.model_validate(
        {**CONFIG.model_dump(), "positive_dip_is_down": True, "duplicate_samples_seed": 5}
    )
    frames = bronze_frames()
    tables = build_silver(frames[0], dict.fromkeys(frames[0], SHA), config, MAPPING)
    text = build_quality_report(tables, frames[1], config)
    q6 = row_of(text, "Q6")
    assert "1 ensayo" in q6
    assert "se conserva una de cada grupo con el mismo intervalo, elegida al azar (semilla 5)" in q6
    q11 = row_of(text, "Q11")
    assert "1 sondaje (0 solo con dip positivo, 1 con signos mezclados)" in q11
    assert "dip positivo = hacia abajo" in q11
