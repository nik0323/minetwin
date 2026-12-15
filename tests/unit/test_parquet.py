"""Pruebas de la escritura atómica de Parquet."""

from pathlib import Path

import pandas as pd

from minetwin.io.parquet import write_parquet_atomic


def test_write_creates_dirs_and_leaves_no_temp(tmp_path: Path) -> None:
    path = tmp_path / "a" / "b" / "t.parquet"
    df = pd.DataFrame({"x": [1.0, 2.0], "s": pd.Series(["a", None], dtype="str")})
    write_parquet_atomic(df, path)
    pd.testing.assert_frame_equal(pd.read_parquet(path), df)
    assert [p.name for p in path.parent.iterdir()] == ["t.parquet"]


def test_write_replaces_existing_file(tmp_path: Path) -> None:
    path = tmp_path / "t.parquet"
    write_parquet_atomic(pd.DataFrame({"x": [1]}), path)
    write_parquet_atomic(pd.DataFrame({"x": [2, 3]}), path)
    assert pd.read_parquet(path)["x"].tolist() == [2, 3]


def test_write_is_reproducible(tmp_path: Path) -> None:
    df = pd.DataFrame({"x": [1.5], "s": pd.Series(["z"], dtype="str")})
    write_parquet_atomic(df, tmp_path / "a.parquet")
    write_parquet_atomic(df, tmp_path / "b.parquet")
    assert (tmp_path / "a.parquet").read_bytes() == (tmp_path / "b.parquet").read_bytes()
