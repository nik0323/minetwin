"""Pruebas de las tablas del visor (`minetwin.viz.viewer_data`)."""

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from minetwin.viz.viewer_data import (
    COLLARS_TABLE,
    SEGMENT_COLUMNS,
    SEGMENTS_TABLE,
    build_segments,
    main,
    write_viewer_data,
)


def _traces() -> pd.DataFrame:
    # Dos sondajes verticales de 10 m: A en (0, 0, 100) y B en (50, 0, 100).
    rows = []
    for hole, x in (("A", 0.0), ("B", 50.0)):
        for depth in (0.0, 10.0):
            rows.append(
                {
                    "hole_id": hole,
                    "depth": depth,
                    "x": x,
                    "y": 0.0,
                    "z": 100.0 - depth,
                    "azimuth": 0.0,
                    "dip": -90.0,
                }
            )
    return pd.DataFrame(rows)


def _merged() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "hole_id": ["A", "A", "A", "B"],
            "depth_from": [0.0, 2.0, 6.0, 0.0],
            "depth_to": [2.0, 6.0, 10.0, 10.0],
            "sample_id": ["s1", "s2", None, "s4"],
            "au_ppb": [2.5, 1500.0, np.nan, 300.0],
            "au_below_dl": pd.array([True, False, pd.NA, False], dtype="boolean"),
            "domain": ["Marble", "Breccia", "Breccia", "Skarn"],
        }
    )


def _summary() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "hole_id": ["A", "B"],
            "campaign": [2005, 2008],
            "x_m": [0.0, 50.0],
            "y_m": [0.0, 0.0],
            "z_msnm": [100.0, 100.0],
        }
    )


def _gold(tmp_path: Path) -> Path:
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    _merged().to_parquet(gold / "intervals_merged.parquet")
    _traces().to_parquet(gold / "drillhole_traces.parquet")
    summary = _summary().assign(max_depth_m=10.0, au_ppb_wavg=500.0, main_domain="Breccia")
    with duckdb.connect(str(gold / "gold.duckdb")) as con:
        con.register("s", summary)
        con.execute("CREATE TABLE drillhole_summary AS SELECT * FROM s")
    return gold


def test_build_segments_locates_both_ends() -> None:
    seg = build_segments(_merged(), _traces(), _summary())
    assert tuple(seg.columns) == SEGMENT_COLUMNS
    first = seg.iloc[1]  # A 2–6 m
    assert (first["z0"], first["z1"]) == pytest.approx((98.0, 94.0))
    assert first["au_gpt"] == pytest.approx(1.5)
    assert seg["campaign"].tolist() == [2005, 2005, 2005, 2008]
    assert bool(seg.iloc[0]["au_below_dl"])
    assert np.isnan(seg.iloc[2]["au_gpt"])


def test_write_viewer_data(tmp_path: Path) -> None:
    gold = _gold(tmp_path)
    segments = write_viewer_data(gold)
    assert len(segments) == 4
    pd.testing.assert_frame_equal(pd.read_parquet(gold / f"{SEGMENTS_TABLE}.parquet"), segments)
    collars = pd.read_parquet(gold / f"{COLLARS_TABLE}.parquet")
    assert collars["hole_id"].tolist() == ["A", "B"]


def test_write_viewer_data_requires_gold_tables(tmp_path: Path) -> None:
    gold = _gold(tmp_path)
    (gold / "gold.duckdb").unlink()
    with pytest.raises(FileNotFoundError, match=r"gold\.duckdb"):
        write_viewer_data(gold)


def test_main(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    configs = tmp_path / "configs"
    configs.mkdir()
    root = Path(__file__).resolve().parents[2]
    (configs / "project.yaml").write_text(
        (root / "configs" / "project.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    assert main(["--root", str(tmp_path)]) == 1
    assert "error" in capsys.readouterr().err
    _gold(tmp_path)
    assert main(["--root", str(tmp_path)]) == 0
    assert (
        pd.read_parquet(tmp_path / "data" / "03_gold" / f"{SEGMENTS_TABLE}.parquet").shape[0] == 4
    )
