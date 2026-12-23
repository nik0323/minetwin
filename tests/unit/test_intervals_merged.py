"""Pruebas de la tabla gold `intervals_merged`: merge + coordenadas de punto medio (tarea 2.2)."""

from pathlib import Path

import pandas as pd
import pytest
from pandera.errors import SchemaErrors

from minetwin.drillholes.desurvey import build_traces
from minetwin.drillholes.merged import (
    MERGED_TABLE,
    add_midpoints,
    build_intervals_merged,
    estimation_intervals,
    write_intervals_merged,
)
from minetwin.drillholes.traces import TRACES_TABLE, read_gold
from minetwin.io.parquet import write_parquet_atomic
from minetwin.schemas.gold import INTERVALS_MERGED

COLLAR = pd.DataFrame(
    {
        "hole_id": pd.Series(["V", "E"], dtype="str"),
        "x": [0.0, 100.0],
        "y": [0.0, 0.0],
        "z": [1000.0, 1000.0],
        "max_depth": [10.0, 10.0],
    }
)
SURVEY = pd.DataFrame(
    {
        "hole_id": pd.Series(["V", "E"], dtype="str"),
        "depth": [0.0, 0.0],
        "azimuth": [0.0, 90.0],
        "dip": [-90.0, 0.0],
    }
)


def silver_assay() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "sample_id": pd.Series(["S1", "S2", "S3"], dtype="str"),
            "hole_id": pd.Series(["V", "V", "E"], dtype="str"),
            "depth_from": [0.0, 2.0, 0.0],
            "depth_to": [2.0, 4.0, 4.0],
            "au_ppb": [5.0, 1200.0, 30.0],
            "au_below_dl": [True, False, False],
            "au_dl": [5.0, 5.0, 5.0],
            "ag_ppm": [None, 1.0, 0.5],
            "as_ppm": [10.0, 900.0, 20.0],
            "cu_ppm": [3.0, 3.0, 3.0],
            "zn_ppm": [None, None, 7.0],
            "load_id": pd.Series(["assay-x"] * 3, dtype="str"),
            "source_row": [2, 3, 4],
        }
    )


def silver_lithology() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "hole_id": pd.Series(["V", "V"], dtype="str"),
            "depth_from": [0.0, 3.0],
            "depth_to": [3.0, 6.0],
            "rock_type": pd.Series(["MRWH", "MRBX"], dtype="str"),
            "description": pd.Series(["Marble White", "Marble Breccia"], dtype="str"),
            "rock_code": [4, 13],
            "domain": pd.Series(["Marble", "Breccia"], dtype="str"),
            "domain_group": pd.Series(["Host_Rock", "Breccia"], dtype="str"),
            "load_id": pd.Series(["lithology-x"] * 2, dtype="str"),
            "source_row": [2, 3],
        }
    )


@pytest.fixture
def merged() -> pd.DataFrame:
    traces = build_traces(COLLAR, SURVEY)
    return build_intervals_merged(
        silver_assay(), silver_lithology(), traces, tol=0.001, excluded_holes={"E"}
    )


def test_columns_follow_the_schema(merged: pd.DataFrame) -> None:
    assert list(merged.columns) == list(INTERVALS_MERGED.columns)


def test_segments_and_attributes(merged: pd.DataFrame) -> None:
    v = merged[merged["hole_id"] == "V"]
    assert v[["depth_from", "depth_to"]].to_numpy().tolist() == [
        [0.0, 2.0],
        [2.0, 3.0],
        [3.0, 4.0],
        [4.0, 6.0],
    ]
    assert v["sample_id"].tolist()[:3] == ["S1", "S2", "S2"]
    assert pd.isna(v["sample_id"].tolist()[3])
    assert v["domain"].tolist() == ["Marble", "Marble", "Breccia", "Breccia"]
    assert v["au_below_dl"].tolist()[:3] == [True, False, False]
    e = merged[merged["hole_id"] == "E"]
    assert pd.isna(e["domain"].item())


def test_excluded_holes_stay_in_the_table_but_not_for_estimation(merged: pd.DataFrame) -> None:
    assert merged.groupby("hole_id")["for_estimation"].unique().map(list).to_dict() == {
        "E": [False],
        "V": [True],
    }


def test_midpoints_follow_the_trace(merged: pd.DataFrame) -> None:
    v = merged[merged["hole_id"] == "V"].iloc[0]  # 0–2 m en un sondaje vertical
    assert (v["x_mid"], v["y_mid"], v["z_mid"]) == pytest.approx((0.0, 0.0, 999.0))
    e = merged[merged["hole_id"] == "E"].iloc[0]  # 0–4 m horizontal hacia el Este
    assert (e["x_mid"], e["y_mid"], e["z_mid"]) == pytest.approx((102.0, 0.0, 1000.0))


def test_add_midpoints_requires_a_trace() -> None:
    intervals = pd.DataFrame(
        {"hole_id": ["X"], "depth_from": [0.0], "depth_to": [1.0], "length": [1.0]}
    )
    with pytest.raises(ValueError, match="X"):
        add_midpoints(intervals, build_traces(COLLAR, SURVEY))


def test_schema_rejects_overlaps_only(merged: pd.DataFrame) -> None:
    INTERVALS_MERGED.validate(merged, lazy=True)  # la tabla de partida es válida
    bad = merged.copy()
    second_v = bad.index[bad["hole_id"] == "V"][1]  # segmento 2–3 m del sondaje V
    bad.loc[second_v, "depth_from"] = 1.0  # 1–3 m se traslapa con 0–2 m
    bad.loc[second_v, "length"] = bad.loc[second_v, "depth_to"] - 1.0
    with pytest.raises(SchemaErrors) as error:
        INTERVALS_MERGED.validate(bad, lazy=True)
    assert set(error.value.failure_cases["check"]) == {"sin_traslapes"}


@pytest.mark.parametrize(("exclude", "expected"), [(True, {"V"}), (False, {"V", "E"})])
def test_write_intervals_merged(tmp_path: Path, exclude: bool, expected: set[str]) -> None:
    silver, gold = tmp_path / "silver", tmp_path / "gold"
    write_parquet_atomic(silver_assay(), silver / "assay.parquet")
    write_parquet_atomic(silver_lithology(), silver / "lithology.parquet")
    write_parquet_atomic(build_traces(COLLAR, SURVEY), gold / f"{TRACES_TABLE}.parquet")
    collar = COLLAR.assign(coord_quality=["ok", "suspect"])
    write_parquet_atomic(collar, silver / "collar.parquet")
    written = write_intervals_merged(silver, gold, tol=0.001, exclude_suspect=exclude)
    pd.testing.assert_frame_equal(read_gold(gold, MERGED_TABLE), written)
    assert len(written) == 5
    assert set(estimation_intervals(written)["hole_id"]) == expected
