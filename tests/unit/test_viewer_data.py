"""Pruebas de las tablas del visor (`minetwin.viz.viewer_data`)."""

from pathlib import Path

import duckdb
import pandas as pd
import pytest

from minetwin.viz.drillholes3d import SEGMENT_COLUMNS
from minetwin.viz.theme import DOMAIN_PALETTE
from minetwin.viz.viewer_data import (
    COLLARS_TABLE,
    SEGMENTS_TABLE,
    load_viewer_data,
    main,
    write_viewer_data,
)
from tests.unit.test_viz_drillholes3d import _merged, _summary, _traces

MAPPING = (
    "description,rock_type,domain,domain_code,domain_group\n"
    "Marble,MRBL,Marble,4,Host_Rock\n"
    "Skarn,SKRN,Skarn,5,Minz_Host\n"
    "Breccia,BX,Breccia,6,Breccia\n"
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


def test_write_and_load_viewer_data(tmp_path: Path) -> None:
    gold = _gold(tmp_path)
    mapping = tmp_path / "mapping.csv"
    mapping.write_text(MAPPING, encoding="utf-8")
    segments = write_viewer_data(gold)
    assert tuple(segments.columns) == SEGMENT_COLUMNS
    assert (gold / f"{SEGMENTS_TABLE}.parquet").is_file()
    assert (gold / f"{COLLARS_TABLE}.parquet").is_file()
    data = load_viewer_data(gold, mapping)
    assert len(data.segments) == 4
    assert list(data.collars["hole_id"]) == ["A", "B"]
    assert data.colors == {
        "Marble": DOMAIN_PALETTE[3],
        "Skarn": DOMAIN_PALETTE[4],
        "Breccia": DOMAIN_PALETTE[5],
    }
    assert data.campaigns == (2005, 2008)


def test_write_viewer_data_requires_gold_tables(tmp_path: Path) -> None:
    gold = _gold(tmp_path)
    (gold / "gold.duckdb").unlink()
    with pytest.raises(FileNotFoundError, match=r"gold\.duckdb"):
        write_viewer_data(gold)


def test_load_viewer_data_requires_tables(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make viewer"):
        load_viewer_data(tmp_path, tmp_path / "mapping.csv")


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
