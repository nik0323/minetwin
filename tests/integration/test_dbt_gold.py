"""Modelos dbt gold sobre un fixture sintético con resultados calculados a mano (tarea 2.3).

Fixture (ver el plan de la 2.3):
- collar: H1 (2005, 5 m), H2 (2006, 3 m), H3 (2006, 10 m, sin ensayos ni segmentos).
- intervals_merged: H1 [0,1] S1 Au 100 Breccia; [1,2] S1 Au 100 Skarn; [2,4] S2 Au 5 censurado
  Skarn; [4,5] sin muestra Skarn. H2 [0,2] S3 Au 300 Ag nulo QDP; [2,3] S4 Au 50 Ag 2 sin dominio.
"""

from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import pytest

from minetwin.config import find_project_root
from minetwin.io.dbt_runner import DBT_PROJECT_DIR_NAME, GOLD_DUCKDB_NAME, run_dbt

pytestmark = pytest.mark.integration

ROOT = find_project_root(Path(__file__).parent)
DBT_DIR = ROOT / DBT_PROJECT_DIR_NAME

COLLAR = pd.DataFrame(
    {
        "hole_id": ["H1", "H2", "H3"],
        "x": [100.0, 200.0, 300.0],
        "y": [1000.0, 2000.0, 3000.0],
        "z": [2000.0, 2000.0, 2000.0],
        "campaign": [2005, 2006, 2006],
        "hole_type": ["DD", "DD", "RC"],
        "max_depth": [5.0, 3.0, 10.0],
        "coord_quality": ["ok", "ok", "ok"],
        "source_file": ["collar.csv"] * 3,
        "load_id": ["collar-x"] * 3,
        "source_row": [1, 2, 3],
    }
)

SEGMENTS: list[tuple[Any, ...]] = [
    # hole, from, to, sample, au, below_dl, ag, domain
    ("H1", 0.0, 1.0, "S1", 100.0, False, 1.0, "Breccia"),
    ("H1", 1.0, 2.0, "S1", 100.0, False, 1.0, "Skarn"),
    ("H1", 2.0, 4.0, "S2", 5.0, True, 1.0, "Skarn"),
    ("H1", 4.0, 5.0, None, None, None, None, "Skarn"),
    ("H2", 0.0, 2.0, "S3", 300.0, False, None, "QDP"),
    ("H2", 2.0, 3.0, "S4", 50.0, False, 2.0, None),
]

GROUPS = {"Breccia": "Brecha", "Skarn": "Skarn", "QDP": "Intrusivo"}


def merged_frame(segments: list[tuple[Any, ...]]) -> pd.DataFrame:
    rows = []
    for hole, d_from, d_to, sample, au, below, ag, domain in segments:
        rows.append(
            {
                "hole_id": hole,
                "depth_from": d_from,
                "depth_to": d_to,
                "length": d_to - d_from,
                "x_mid": 0.0,
                "y_mid": 0.0,
                "z_mid": 2000.0 - (d_from + d_to) / 2,
                "sample_id": sample,
                "au_ppb": au,
                "au_below_dl": below,
                "ag_ppm": ag,
                "as_ppm": None if sample is None else 10.0,
                "cu_ppm": None if sample is None else 5.0,
                "zn_ppm": None if sample is None else 20.0,
                "rock_type": None if domain is None else domain[:4].upper(),
                "rock_code": None if domain is None else 1,
                "domain": domain,
                "domain_group": None if domain is None else GROUPS[domain],
            }
        )
    frame = pd.DataFrame(rows)
    frame["au_below_dl"] = frame["au_below_dl"].astype("boolean")
    frame["rock_code"] = frame["rock_code"].astype("Int64")
    for col in ("ag_ppm", "au_ppb", "as_ppm", "cu_ppm", "zn_ppm"):
        frame[col] = frame[col].astype("float64")
    return frame


def traces_frame(collar: pd.DataFrame, z_end: dict[str, float]) -> pd.DataFrame:
    rows = []
    for hole, x, y, z, depth in collar[["hole_id", "x", "y", "z", "max_depth"]].itertuples(
        index=False
    ):
        rows.append({"hole_id": hole, "depth": 0.0, "x": x, "y": y, "z": z})
        rows.append({"hole_id": hole, "depth": depth, "x": x, "y": y, "z": z_end[hole]})
    frame = pd.DataFrame(rows)
    frame["azimuth"] = 0.0
    frame["dip"] = -90.0
    return frame


def make_layers(
    tmp_path: Path,
    *,
    segments: list[tuple[Any, ...]] = SEGMENTS,
    collar: pd.DataFrame = COLLAR,
) -> tuple[Path, Path]:
    silver, gold = tmp_path / "02_silver", tmp_path / "03_gold"
    silver.mkdir()
    gold.mkdir()
    with duckdb.connect(str(silver / "silver.duckdb")) as con:
        con.register("collar_df", collar)
        con.execute("CREATE TABLE collar AS SELECT * FROM collar_df")
    merged_frame(segments).to_parquet(gold / "intervals_merged.parquet", index=False)
    z_end = {"H1": 1995.0, "H2": 1997.0, "H3": 1990.0}
    traces_frame(collar, z_end).to_parquet(gold / "drillhole_traces.parquet", index=False)
    return silver, gold


def build(tmp_path: Path, silver: Path, gold: Path) -> bool:
    return run_dbt(
        ["build"],
        project_dir=DBT_DIR,
        silver_dir=silver,
        gold_dir=gold,
        target_path=tmp_path / "target",
    )


def rows(gold: Path, sql: str) -> list[dict[str, Any]]:
    with duckdb.connect(str(gold / GOLD_DUCKDB_NAME), read_only=True) as con:
        frame = con.execute(sql).fetchdf()
    records = frame.to_dict("records")
    return [{str(k): (None if pd.isna(v) else v) for k, v in r.items()} for r in records]


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tmp = tmp_path_factory.mktemp("dbt")
    silver, gold = make_layers(tmp)
    assert build(tmp, silver, gold)
    return gold


def test_build_succeeds(built: Path) -> None:
    assert (built / GOLD_DUCKDB_NAME).is_file()


def test_drillhole_summary_values(built: Path) -> None:
    by_hole = {r["hole_id"]: r for r in rows(built, "SELECT * FROM drillhole_summary")}
    assert set(by_hole) == {"H1", "H2", "H3"}
    h1, h2, h3 = by_hole["H1"], by_hole["H2"], by_hole["H3"]
    assert h1["assayed_m"] == pytest.approx(4.0)
    assert h1["n_samples"] == 2
    assert h1["au_ppb_wavg"] == pytest.approx(52.5)
    assert h1["au_censored_pct"] == pytest.approx(50.0)
    assert h1["au_ppb_max"] == pytest.approx(100.0)
    assert h1["main_domain"] == "Skarn"
    assert h1["z_end_msnm"] == pytest.approx(1995.0)
    assert h1["campaign"] == 2005
    assert h1["max_depth_m"] == pytest.approx(5.0)
    assert h2["au_ppb_wavg"] == pytest.approx(650 / 3)
    assert h2["ag_ppm_wavg"] == pytest.approx(2.0)
    assert h2["main_domain"] == "QDP"
    assert h3["assayed_m"] == pytest.approx(0.0)
    assert h3["n_samples"] == 0
    assert h3["au_ppb_wavg"] is None
    assert h3["main_domain"] is None


def test_domain_stats_values(built: Path) -> None:
    by_domain = {r["domain"]: r for r in rows(built, "SELECT * FROM domain_stats")}
    assert {d: r["assayed_m"] for d, r in by_domain.items()} == pytest.approx(
        {"Breccia": 1.0, "Skarn": 3.0, "QDP": 2.0}
    )
    skarn = by_domain["Skarn"]
    assert skarn["au_ppb_wavg"] == pytest.approx(110 / 3)
    assert skarn["au_censored_pct"] == pytest.approx(200 / 3)
    assert skarn["n_samples"] == 2
    assert skarn["n_holes"] == 1
    assert skarn["domain_group"] == "Skarn"
    assert by_domain["QDP"]["ag_ppm_wavg"] is None


def test_campaign_stats_values(built: Path) -> None:
    by_campaign = {r["campaign"]: r for r in rows(built, "SELECT * FROM campaign_stats")}
    c2005, c2006 = by_campaign[2005], by_campaign[2006]
    assert c2005["n_holes"] == 1
    assert c2005["assayed_m"] == pytest.approx(4.0)
    assert c2006["n_holes"] == 2
    assert c2006["n_holes_assayed"] == 1
    assert c2006["assayed_m"] == pytest.approx(3.0)
    assert c2006["n_samples"] == 2
    assert c2006["au_ppb_wavg"] == pytest.approx(650 / 3)


def test_main_domain_tie_is_alphabetical(tmp_path: Path) -> None:
    segments = [
        ("H1", 0.0, 1.0, None, None, None, None, "Skarn"),
        ("H1", 1.0, 2.0, None, None, None, None, "Breccia"),
    ]
    silver, gold = make_layers(tmp_path, segments=segments)
    assert build(tmp_path, silver, gold)
    (h1,) = rows(gold, "SELECT main_domain FROM drillhole_summary WHERE hole_id = 'H1'")
    assert h1["main_domain"] == "Breccia"


def test_rows_are_stored_in_order(built: Path) -> None:
    """Sin un orden fijo, `dvc repro` daría tablas distintas en cada corrida."""
    keys = {"drillhole_summary": "hole_id", "domain_stats": "domain", "campaign_stats": "campaign"}
    with duckdb.connect(str(built / GOLD_DUCKDB_NAME), read_only=True) as con:
        for table, key in keys.items():
            (count,) = con.execute(f"SELECT count(*) FROM {table}").fetchone() or (0,)
            plan = con.execute(f"SELECT {key} FROM {table}").df()[key]
            assert count > 1
            assert plan.is_monotonic_increasing, table


def test_build_is_idempotent(tmp_path: Path) -> None:
    silver, gold = make_layers(tmp_path)
    tables = ("drillhole_summary", "domain_stats", "campaign_stats")
    assert build(tmp_path, silver, gold)
    first = {t: rows(gold, f"SELECT * FROM {t} ORDER BY ALL") for t in tables}
    assert build(tmp_path, silver, gold)
    assert {t: rows(gold, f"SELECT * FROM {t} ORDER BY ALL") for t in tables} == first


def test_hole_length_test_fails_when_assays_exceed_depth(tmp_path: Path) -> None:
    collar = COLLAR.copy()
    collar.loc[collar["hole_id"] == "H1", "max_depth"] = 3.0
    silver, gold = make_layers(tmp_path, collar=collar)
    assert not build(tmp_path, silver, gold)


def test_null_campaign_keeps_its_meters(tmp_path: Path) -> None:
    collar = COLLAR.copy()
    collar["campaign"] = collar["campaign"].astype("Int64")
    collar.loc[collar["hole_id"] == "H2", "campaign"] = pd.NA
    silver, gold = make_layers(tmp_path, collar=collar)
    assert build(tmp_path, silver, gold)
    by_campaign = {r["campaign"]: r for r in rows(gold, "SELECT * FROM campaign_stats")}
    assert by_campaign[None]["assayed_m"] == pytest.approx(3.0)
    assert by_campaign[None]["n_holes"] == 1
