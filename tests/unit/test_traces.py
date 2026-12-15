"""Pruebas de la tabla gold `drillhole_traces` (E/S y esquema; tarea 2.1)."""

from pathlib import Path

import pandas as pd
import pytest
from pandera.errors import SchemaErrors

from minetwin.drillholes.traces import (
    TRACES_TABLE,
    holes_above_collar,
    read_gold,
    write_traces,
)
from minetwin.schemas.gold import DRILLHOLE_TRACES


def write_silver(silver_dir: Path) -> None:
    silver_dir.mkdir(parents=True)
    pd.DataFrame(
        {
            "hole_id": pd.Series(["UP", "DOWN"], dtype="str"),
            "x": [0.0, 100.0],
            "y": [0.0, 100.0],
            "z": [1000.0, 1000.0],
            "max_depth": [50.0, 40.0],
        }
    ).to_parquet(silver_dir / "collar.parquet", index=False)
    pd.DataFrame(
        {
            "hole_id": pd.Series(["UP", "UP", "DOWN"], dtype="str"),
            "depth": [0.0, 50.0, 0.0],
            "azimuth": [0.0, 0.0, 90.0],
            "dip": [10.0, 12.0, -90.0],
        }
    ).to_parquet(silver_dir / "survey.parquet", index=False)


def test_write_traces_from_silver(tmp_path: Path) -> None:
    write_silver(tmp_path / "silver")
    traces = write_traces(tmp_path / "silver", tmp_path / "gold")
    assert (tmp_path / "gold" / f"{TRACES_TABLE}.parquet").is_file()
    pd.testing.assert_frame_equal(read_gold(tmp_path / "gold", TRACES_TABLE), traces)
    assert traces["hole_id"].tolist() == ["DOWN", "DOWN", "UP", "UP"]
    assert traces.loc[traces["hole_id"] == "DOWN", "z"].tolist() == [1000.0, 960.0]


def test_holes_above_collar_q11(tmp_path: Path) -> None:
    write_silver(tmp_path / "silver")
    traces = write_traces(tmp_path / "silver", tmp_path / "gold")
    assert holes_above_collar(traces, tol_m=1.0) == ["UP"]
    assert holes_above_collar(traces, tol_m=100.0) == []


def test_schema_rejects_duplicate_stations_and_bad_angles() -> None:
    bad = pd.DataFrame(
        {
            "hole_id": pd.Series(["A", "A"], dtype="str"),
            "depth": [0.0, 0.0],
            "x": [0.0, 0.0],
            "y": [0.0, 0.0],
            "z": [0.0, 0.0],
            "azimuth": [0.0, 400.0],
            "dip": [-90.0, -90.0],
        }
    )
    with pytest.raises(SchemaErrors):
        DRILLHOLE_TRACES.validate(bad, lazy=True)
