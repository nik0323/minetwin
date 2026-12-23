"""Pruebas de E/S de silver: bronze Parquet → silver Parquet (tarea 1.3)."""

from pathlib import Path

import pandas as pd
import pytest

from minetwin.config import SilverConfig, find_project_root
from minetwin.geology.domains import load_domain_mapping
from minetwin.io.bronze import to_arrow, write_bronze
from minetwin.io.readers import parse_csv_text
from minetwin.silver.build import SILVER_TABLES, build_silver_from_bronze, main, read_silver

SHA = "c" * 64
CSV = {
    "collar": (
        "HOLE_NUMBER,northsouth_decimal,eastwest_decimal,elevation\n"
        "05QD-179   ,2534802.48,6713823.27,2033.06\n"
    ),
    "survey": (
        "HOLE_NUMBER,DEPTH,azimuth_decimal,dip_decimal\n"
        "05QD-179  ,0,228,-60\n05QD-180,0,NULL,NULL\n"
    ),
    "assay": (
        "HOLE_NUMBER;depth_from;depth_to;Length;Ag_ppm_Lab;Au_ppb_Lab;As_ppm_Lab;Cu_ppm_Lab;Zn_ppm_Lab;"
        "SAMPLE_NUMBER\n05QD-179 ;0;2;2;-99;5;10;3;-99;S1\n"
    ),
    "lithology": (
        "HOLE_NUMBER,depth_from,depth_to,rock_type,short_description,Rock_Domain,Rock_Code,,,,,,\n"
        "05QD-179 ,0,2,MRWH,Marble White,Marble,4,,,,,,\n"
    ),
}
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
MAPPING = load_domain_mapping(
    find_project_root(Path(__file__).parent) / "configs" / "domain_mapping.csv"
)


def write_bronze_tables(bronze_dir: Path) -> None:
    for table, text in CSV.items():
        raw = parse_csv_text(text, missing_sentinels=frozenset({-99.0}))
        arrow = to_arrow(raw, table_name=table, source_file=f"{table}.csv", source_sha256=SHA)
        write_bronze(arrow, bronze_dir / f"{table}.parquet")


def test_build_writes_every_silver_table(tmp_path: Path) -> None:
    write_bronze_tables(tmp_path / "bronze")
    tables = build_silver_from_bronze(tmp_path / "bronze", tmp_path / "silver", CONFIG, MAPPING)
    for name in SILVER_TABLES:
        assert (tmp_path / "silver" / f"{name}.parquet").is_file(), name
    quarantine = read_silver(tmp_path / "silver", "quarantine")
    assert quarantine["rule"].tolist() == ["TYPE"]
    assert quarantine["record_key"].tolist() == ["05QD-180@0"]
    audit = tables.load_audit.set_index("table_name")
    assert audit.loc["survey", "source_sha256"] == SHA
    assert audit.loc["survey", "load_id"] == f"survey-{SHA[:12]}"


def test_silver_roundtrip_preserves_values_and_dtypes(tmp_path: Path) -> None:
    write_bronze_tables(tmp_path / "bronze")
    tables = build_silver_from_bronze(tmp_path / "bronze", tmp_path / "silver", CONFIG, MAPPING)
    for name, df in tables.as_dict().items():
        back = read_silver(tmp_path / "silver", name)
        pd.testing.assert_frame_equal(back, df, check_dtype=True, obj=name)


def test_build_is_reproducible(tmp_path: Path) -> None:
    write_bronze_tables(tmp_path / "bronze")
    build_silver_from_bronze(tmp_path / "bronze", tmp_path / "s1", CONFIG, MAPPING)
    build_silver_from_bronze(tmp_path / "bronze", tmp_path / "s2", CONFIG, MAPPING)
    for name in SILVER_TABLES:
        file = f"{name}.parquet"
        assert (tmp_path / "s1" / file).read_bytes() == (tmp_path / "s2" / file).read_bytes(), name


def test_missing_bronze_table_is_reported(tmp_path: Path) -> None:
    write_bronze_tables(tmp_path / "bronze")
    (tmp_path / "bronze" / "survey.parquet").unlink()
    with pytest.raises(FileNotFoundError, match="survey"):
        build_silver_from_bronze(tmp_path / "bronze", tmp_path / "silver", CONFIG, MAPPING)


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
        "coordinates: {x: eastwest_decimal, y: northsouth_decimal, z: elevation}\n"
        "au_detection_limit_ppb: 5.0\ninterval_tolerance_m: 0.001\nlength_tolerance_m: 0.01\n"
        "suspect_collars: {min_points: 5, tolerance_m: 0.01, exclude_from_estimation: true}\n"
        "domain_mapping_csv: configs/domain_mapping.csv\n"
        "positive_dip_is_down: false\n"
        "duplicate_samples_seed: null\n",
        encoding="utf-8",
    )
    (configs / "domain_mapping.csv").write_text(
        "description,rock_type,domain,domain_code,domain_group\n"
        "Marble White,MRWH,Marble,4,Host_Rock\n",
        encoding="utf-8",
    )


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_project(tmp_path)
    write_bronze_tables(tmp_path / "data" / "01_bronze")
    assert main(["--root", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "survey" in out
    assert "TYPE: 1" in out
    assert (tmp_path / "data" / "02_silver" / "collar.parquet").is_file()


def test_cli_without_bronze_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_project(tmp_path)
    assert main(["--root", str(tmp_path)]) == 1
    assert "make bronze" in capsys.readouterr().err
