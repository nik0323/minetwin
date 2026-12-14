"""Pruebas de la capa bronze: CSV crudo → Parquet con metadata de carga (tarea 1.2, PLAN §3.1)."""

import os
import stat
from pathlib import Path

import pyarrow as pa
import pytest

from minetwin.config import IngestConfig
from minetwin.io.bronze import (
    META_COLUMNS,
    bronze_metadata,
    ingest_bronze,
    main,
    make_load_id,
    read_bronze,
    to_arrow,
    write_bronze,
)
from minetwin.io.manifest import RawDataIntegrityError, build_manifest, write_manifest
from minetwin.io.readers import parse_csv_text

SHA = "ab" * 32
COLLARS = (
    "HOLE_NUMBER,northsouth_decimal,eastwest_decimal,elevation\r\n"
    "05QD-179   ,2534802.48,6713823.27,2033.06\r\n"
)
ASSAYS = (
    "HOLE_NUMBER;depth_from;depth_to;Ag_ppm_Lab\r\n05QD-179  ;0;2;-99\r\n05QD-179  ;2;4;3.1\r\n"
)


# --- funciones puras -----------------------------------------------------------------------------


def test_make_load_id_is_deterministic_and_short() -> None:
    assert make_load_id("assay", SHA) == "assay-abababababab"


def test_make_load_id_rejects_bad_hash() -> None:
    with pytest.raises(ValueError, match="SHA-256"):
        make_load_id("assay", "xyz")


def test_to_arrow_keeps_text_columns_and_adds_load_metadata() -> None:
    table = to_arrow(
        parse_csv_text(ASSAYS, missing_sentinels=frozenset({-99.0})),
        table_name="assay",
        source_file="ASSAYS_V00.csv",
        source_sha256=SHA,
    )
    assert table.column_names == [
        "HOLE_NUMBER",
        "depth_from",
        "depth_to",
        "Ag_ppm_Lab",
        *META_COLUMNS,
    ]
    for name in ("HOLE_NUMBER", "depth_from", "Ag_ppm_Lab", "_load_id", "_source_file"):
        assert table.schema.field(name).type == pa.string()
    assert table.schema.field("_source_row").type == pa.int64()
    assert table.column("HOLE_NUMBER").to_pylist() == ["05QD-179", "05QD-179"]
    assert table.column("Ag_ppm_Lab").to_pylist() == [None, "3.1"]
    assert table.column("_load_id").to_pylist() == ["assay-abababababab"] * 2
    assert table.column("_source_file").to_pylist() == ["ASSAYS_V00.csv"] * 2
    assert table.column("_source_row").to_pylist() == [2, 3]
    meta = bronze_metadata(table)
    assert meta["table"] == "assay"
    assert meta["load_id"] == "assay-abababababab"
    assert meta["source_sha256"] == SHA
    assert meta["delimiter"] == ";"
    assert meta["encoding"] == "utf-8"
    assert meta["rows"] == "2"


def test_to_arrow_rejects_column_colliding_with_metadata() -> None:
    raw = parse_csv_text("A,_load_id\n1,2\n", missing_sentinels=frozenset())
    with pytest.raises(ValueError, match="_load_id"):
        to_arrow(raw, table_name="t", source_file="t.csv", source_sha256=SHA)


def test_to_arrow_with_zero_rows_keeps_schema() -> None:
    raw = parse_csv_text("A,B\n", missing_sentinels=frozenset())
    table = to_arrow(raw, table_name="t", source_file="t.csv", source_sha256=SHA)
    assert table.num_rows == 0
    assert table.column_names == ["A", "B", *META_COLUMNS]


# --- escritura / lectura -------------------------------------------------------------------------


def test_write_then_read_preserves_data_and_metadata(tmp_path: Path) -> None:
    table = to_arrow(
        parse_csv_text(ASSAYS, missing_sentinels=frozenset({-99.0})),
        table_name="assay",
        source_file="ASSAYS_V00.csv",
        source_sha256=SHA,
    )
    path = tmp_path / "bronze" / "assay.parquet"
    write_bronze(table, path)
    back = read_bronze(path)
    assert back.equals(table)
    assert bronze_metadata(back) == bronze_metadata(table)


def test_bronze_metadata_requires_minetwin_keys() -> None:
    with pytest.raises(ValueError, match="metadata"):
        bronze_metadata(pa.table({"a": ["1"]}))


# --- ingest_bronze -------------------------------------------------------------------------------


def make_raw(root: Path) -> tuple[Path, Path]:
    raw = root / "00_raw"
    raw.mkdir(parents=True)
    (raw / "Collars.csv").write_text(COLLARS, encoding="utf-8", newline="")
    (raw / "Assays.csv").write_text(ASSAYS, encoding="utf-8", newline="")
    manifest = root / "raw_manifest.json"
    write_manifest(build_manifest(raw), manifest)
    return raw, manifest


INGEST = IngestConfig(
    missing_sentinels=(-99.0,), tables={"collar": "Collars.csv", "assay": "Assays.csv"}
)


def test_ingest_bronze_writes_one_parquet_per_table(tmp_path: Path) -> None:
    raw, manifest = make_raw(tmp_path)
    results = ingest_bronze(raw, manifest, tmp_path / "01_bronze", INGEST)
    assert [r.table_name for r in results] == ["assay", "collar"]
    assay = read_bronze(tmp_path / "01_bronze" / "assay.parquet")
    assert assay.column("Ag_ppm_Lab").to_pylist() == [None, "3.1"]
    collar = results[1]
    assert collar.rows == 1
    assert collar.path == tmp_path / "01_bronze" / "collar.parquet"
    assert collar.load_id.startswith("collar-")


def test_ingest_bronze_is_reproducible(tmp_path: Path) -> None:
    raw, manifest = make_raw(tmp_path)
    ingest_bronze(raw, manifest, tmp_path / "b1", INGEST)
    ingest_bronze(raw, manifest, tmp_path / "b2", INGEST)
    for name in ("assay.parquet", "collar.parquet"):
        assert (tmp_path / "b1" / name).read_bytes() == (tmp_path / "b2" / name).read_bytes()


def test_ingest_bronze_refuses_modified_raw(tmp_path: Path) -> None:
    raw, manifest = make_raw(tmp_path)
    (raw / "Assays.csv").write_text(ASSAYS + "05QD-179;4;6;1\r\n", encoding="utf-8")
    with pytest.raises(RawDataIntegrityError):
        ingest_bronze(raw, manifest, tmp_path / "01_bronze", INGEST)
    assert not (tmp_path / "01_bronze").exists()


def test_ingest_bronze_rejects_file_missing_from_manifest(tmp_path: Path) -> None:
    raw, manifest = make_raw(tmp_path)
    config = IngestConfig(missing_sentinels=(), tables={"survey": "Survey.csv"})
    with pytest.raises(ValueError, match=r"Survey\.csv"):
        ingest_bronze(raw, manifest, tmp_path / "01_bronze", config)


# --- CLI -----------------------------------------------------------------------------------------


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
    (configs / "ingest.yaml").write_text(
        "missing_sentinels: [-99]\ntables:\n  collar: Collars.csv\n  assay: Assays.csv\n",
        encoding="utf-8",
    )


def test_cli_bronze(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_project(tmp_path)
    data = tmp_path / "data"
    make_raw(data)
    assert main(["--root", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "assay" in out
    assert "collar" in out
    assert (data / "01_bronze" / "collar.parquet").is_file()


def test_cli_bronze_fails_on_integrity_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_project(tmp_path)
    raw, _ = make_raw(tmp_path / "data")
    target = raw / "Assays.csv"
    os.chmod(target, stat.S_IREAD | stat.S_IWRITE)
    target.write_text("otro\n", encoding="utf-8")
    assert main(["--root", str(tmp_path)]) == 1
    assert "Assays.csv" in capsys.readouterr().err
