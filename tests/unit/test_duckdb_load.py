"""Pruebas de la carga de silver a DuckDB (tarea 1.6; DoD de la Fase 1)."""

from pathlib import Path

import duckdb
import pandas as pd
import pytest

from minetwin.silver.duckdb_load import load_silver_duckdb


def write_parquet(silver_dir: Path) -> None:
    silver_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(
        {
            "hole_id": pd.Series(["A", "B"], dtype="str"),
            "x": [1.5, 2.5],
            "campaign": pd.array([2005, None], dtype="Int64"),
        }
    ).to_parquet(silver_dir / "collar.parquet", index=False)
    pd.DataFrame({"sample_id": pd.Series(["S1"], dtype="str"), "au_below_dl": [True]}).to_parquet(
        silver_dir / "assay.parquet", index=False
    )


def test_load_creates_one_table_per_parquet(tmp_path: Path) -> None:
    write_parquet(tmp_path)
    db = tmp_path / "silver.duckdb"
    counts = load_silver_duckdb(tmp_path, db, ["collar", "assay"])
    assert counts == {"collar": 2, "assay": 1}
    with duckdb.connect(str(db), read_only=True) as con:
        types = dict(
            con.execute(
                "SELECT column_name, data_type FROM duckdb_columns() WHERE table_name = 'collar'"
            ).fetchall()
        )
        assert types == {"hole_id": "VARCHAR", "x": "DOUBLE", "campaign": "BIGINT"}
        assert con.execute("SELECT au_below_dl FROM assay").fetchall() == [(True,)]
        assert con.execute("SELECT count(*) FROM collar WHERE campaign IS NULL").fetchone() == (1,)


def test_load_replaces_existing_database(tmp_path: Path) -> None:
    write_parquet(tmp_path)
    db = tmp_path / "silver.duckdb"
    load_silver_duckdb(tmp_path, db, ["collar", "assay"])
    load_silver_duckdb(tmp_path, db, ["collar"])
    with duckdb.connect(str(db), read_only=True) as con:
        tables = {
            row[0] for row in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()
        }
    assert tables == {"collar"}
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "assay.parquet",
        "collar.parquet",
        "silver.duckdb",
    ]


def test_missing_parquet_is_an_error_and_keeps_previous_database(tmp_path: Path) -> None:
    write_parquet(tmp_path)
    db = tmp_path / "silver.duckdb"
    load_silver_duckdb(tmp_path, db, ["collar"])
    with pytest.raises(FileNotFoundError, match="lithology"):
        load_silver_duckdb(tmp_path, db, ["collar", "lithology"])
    with duckdb.connect(str(db), read_only=True) as con:
        assert con.execute("SELECT count(*) FROM collar").fetchone() == (2,)


def test_rejects_unsafe_table_names(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="nombre de tabla"):
        load_silver_duckdb(tmp_path, tmp_path / "x.duckdb", ["collar; DROP TABLE x"])
