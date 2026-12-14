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
from minetwin.io.bronze import ingest_bronze
from minetwin.silver.build import build_silver_from_bronze
from minetwin.silver.tables import SilverTables

ROOT = find_project_root(Path(__file__).parent)
PROJECT = load_project_config(ROOT / "configs" / "project.yaml")
MANIFEST = PROJECT.paths.resolve("raw_manifest", ROOT)

pytestmark = pytest.mark.skipif(
    not MANIFEST.is_file(), reason="sin data/raw_manifest.json (datos no versionados)"
)


@pytest.fixture(scope="module")
def silver(tmp_path_factory: pytest.TempPathFactory) -> SilverTables:
    bronze_dir = tmp_path_factory.mktemp("bronze")
    ingest_bronze(
        PROJECT.paths.resolve("raw", ROOT),
        MANIFEST,
        bronze_dir,
        load_ingest_config(ROOT / "configs" / "ingest.yaml"),
    )
    return build_silver_from_bronze(
        bronze_dir,
        tmp_path_factory.mktemp("silver"),
        load_silver_config(ROOT / "configs" / "silver.yaml"),
    )


def test_quarantine_by_rule(silver: SilverTables) -> None:
    counts = silver.quarantine.groupby(["table_name", "rule"]).size().to_dict()
    assert counts == {
        ("collar", "Q8"): 2,  # 07QD-463 y 07QD-466 duplicados idénticos
        ("collar", "Q9"): 1,  # 07QD-463 sin survey
        ("survey", "TYPE"): 1,  # 07QD-459 a 0 m con azimut y dip "NULL"
        ("assay", "Q5"): 1,  # 07QD-455, 50.6 → 25.3 m
        ("assay", "Q6"): 493,
        ("lithology", "Q6"): 2,
    }


def test_rows_add_up(silver: SilverTables) -> None:
    audit = silver.load_audit.set_index("table_name")
    assert audit["rows_ok"].to_dict() == {
        "collar": 264,
        "survey": 1237,
        "assay": 33966,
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
    assert int(silver.assay["au_below_dl"].sum()) == 11929
