"""Bronze sobre el dataset real: conteos contra la auditoría (§2.1, Q1, Q3, Q15).

`data/` no se versiona: en CI (sin datos) la prueba se omite. Escribe en un directorio temporal,
no en `data/01_bronze/`.
"""

from pathlib import Path

import pyarrow.compute as pc
import pytest

from minetwin.config import find_project_root, load_ingest_config, load_project_config
from minetwin.io.bronze import ingest_bronze, read_bronze

ROOT = find_project_root(Path(__file__).parent)
PROJECT = load_project_config(ROOT / "configs" / "project.yaml")
MANIFEST = PROJECT.paths.resolve("raw_manifest", ROOT)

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


def test_row_counts_match_audit_inventory(bronze_dir: Path) -> None:
    expected = {
        "collar": 267,
        "survey": 1238,
        "assay": 34460,
        "lithology": 9599,
        "domain_codification": 21,
    }
    for table, rows in expected.items():
        assert read_bronze(bronze_dir / f"{table}.parquet").num_rows == rows, table


def test_assay_minus_99_became_null(bronze_dir: Path) -> None:
    assay = read_bronze(bronze_dir / "assay.parquet")
    nulls = {c: assay.column(c).null_count for c in assay.column_names}
    assert nulls["Au_ppb_Lab"] == 0
    assert nulls["Ag_ppm_Lab"] == nulls["As_ppm_Lab"] == nulls["Cu_ppm_Lab"] == 436
    assert nulls["Zn_ppm_Lab"] == 1917
    assert nulls["HOLE_NUMBER"] == nulls["SAMPLE_NUMBER"] == 0


def test_hole_numbers_have_no_padding(bronze_dir: Path) -> None:
    for table in ("collar", "survey", "assay", "lithology"):
        holes = read_bronze(bronze_dir / f"{table}.parquet").column("HOLE_NUMBER")
        assert pc.all(pc.equal(holes, pc.utf8_trim_whitespace(holes))).as_py(), table


def test_lithology_keeps_empty_unnamed_columns(bronze_dir: Path) -> None:
    lith = read_bronze(bronze_dir / "lithology.parquet")
    unnamed = [c for c in lith.column_names if c.startswith("unnamed_")]
    assert unnamed == [f"unnamed_{i}" for i in range(7, 13)]
    assert all(lith.column(c).null_count == lith.num_rows for c in unnamed)
