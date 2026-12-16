"""Silver sobre el dataset real: regresión de cuarentena y marcas (tarea 1.3).

`data/` no se versiona: en CI (sin datos) la prueba se omite. Escribe en directorios temporales.
Los conteos reproducen la auditoría (`data/auditoria_dataset.md` §2.3) con dos diferencias
documentadas en `docs/estado.md`: Q12 encuentra 17 collars (no 11) y los gaps son 178 (no 179).
"""

from pathlib import Path

import pytest

from minetwin.config import (
    find_project_root,
    load_ingest_config,
    load_project_config,
    load_silver_config,
)
from minetwin.geology.domains import (
    compare_with_codification,
    load_domain_mapping,
    parse_codification_table,
)
from minetwin.io.bronze import ingest_bronze, read_bronze
from minetwin.silver.build import build_silver_from_bronze
from minetwin.silver.report import build_quality_report, read_bronze_summaries
from minetwin.silver.tables import SilverTables

ROOT = find_project_root(Path(__file__).parent)
PROJECT = load_project_config(ROOT / "configs" / "project.yaml")
MANIFEST = PROJECT.paths.resolve("raw_manifest", ROOT)
CONFIG = load_silver_config(ROOT / "configs" / "silver.yaml")

pytestmark = pytest.mark.skipif(
    not MANIFEST.is_file(), reason="sin data/raw_manifest.json (datos no versionados)"
)


@pytest.fixture(scope="module")
def bronze_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("bronze")
    ingest_bronze(
        PROJECT.paths.resolve("raw", ROOT),
        MANIFEST,
        out,
        load_ingest_config(ROOT / "configs" / "ingest.yaml"),
    )
    return out


@pytest.fixture(scope="module")
def silver(bronze_dir: Path, tmp_path_factory: pytest.TempPathFactory) -> SilverTables:
    return build_silver_from_bronze(
        bronze_dir,
        tmp_path_factory.mktemp("silver"),
        CONFIG,
        load_domain_mapping(CONFIG.domain_mapping_path(ROOT)),
    )


def test_quarantine_by_rule(silver: SilverTables) -> None:
    counts = silver.quarantine.groupby(["table_name", "rule"]).size().to_dict()
    assert counts == {
        ("collar", "Q8"): 2,  # 07QD-463 y 07QD-466 duplicados idénticos
        ("collar", "Q9"): 1,  # 07QD-463 sin survey
        ("survey", "TYPE"): 1,  # 07QD-459 a 0 m con azimut y dip "NULL"
        ("assay", "Q5"): 1,  # 07QD-455, 50.6 → 25.3 m
        # 479 repiten el intervalo de otro: de cada grupo se conserva una al azar (decisión del
        # usuario, 2026-12-16); 241 a cuarentena + 16 con traslape parcial − 2 en ambos grupos.
        ("assay", "Q6"): 255,
        ("lithology", "Q6"): 2,
        # Q14: 08QD-565 54.44 m queda como brecha de mármol (description_overrides).
    }


def test_rows_add_up(silver: SilverTables) -> None:
    audit = silver.load_audit.set_index("table_name")
    assert audit["rows_ok"].to_dict() == {
        "collar": 264,
        "survey": 1237,
        "assay": 34204,
        "lithology": 9597,
    }


def test_suspect_collars_q12(silver: SilverTables) -> None:
    suspect = silver.collar.loc[silver.collar["coord_quality"] == "suspect", "hole_id"]
    expected = {f"08QD-{n}" for n in range(570, 577)} | {"08QDR-564", "08QDR-566"}
    expected |= {f"08QPD-0{n}" for n in range(10, 18)}
    assert set(suspect) == expected


def test_upward_surveys_q11(silver: SilverTables) -> None:
    assert silver.survey.loc[silver.survey["upward"], "hole_id"].nunique() == 39


def test_gaps_q7(silver: SilverTables) -> None:
    assert silver.interval_gaps.groupby("table_name").size().to_dict() == {"assay": 178}


def test_censored_gold_q4(silver: SilverTables) -> None:
    assert int(silver.assay["au_below_dl"].sum()) == 12047


def test_domains_q10(silver: SilverTables) -> None:
    litho = silver.lithology
    assert litho["domain"].notna().all()
    assert (litho.loc[litho["rock_code"] == 13, "domain"] == "Breccia").all()
    assert int((litho["rock_code"] == 13).sum()) == 887


def test_hand_written_mapping_matches_original_codification_q14(bronze_dir: Path) -> None:
    wide = read_bronze(bronze_dir / "domain_codification.parquet").to_pandas()
    mapping = load_domain_mapping(CONFIG.domain_mapping_path(ROOT))
    assert compare_with_codification(mapping, parse_codification_table(wide)) == []


def test_quality_report_on_real_data(silver: SilverTables, bronze_dir: Path) -> None:
    report = build_quality_report(silver, read_bronze_summaries(bronze_dir), CONFIG)
    rows = {
        line.split(" | ")[0][2:]: line for line in report.splitlines() if line.startswith("| Q")
    }
    assert "1 archivo con `;` (assay)" in rows["Q2"]
    assert "12047 de 34204 ensayos" in rows["Q4"]
    assert "241 repiten el intervalo de otro, 16 con traslape parcial" in rows["Q6"]
    assert "178 gaps" in rows["Q7"]
    assert "07QD-463, 07QD-466" in rows["Q8"]
    assert "887 intervalos con Rock_Code 13 → Breccia" in rows["Q10"]
    assert "39 sondajes (34 solo con dip positivo, 5 con signos mezclados)" in rows["Q11"]
    assert "17 collars" in rows["Q12"]
    assert "6 columnas sin nombre descartadas" in rows["Q15"]
