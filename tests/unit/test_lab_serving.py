"""Páginas de machine learning y planta (tarea 9.6)."""

import pandas as pd
import pytest
from api.schemas_data import MlView, PlantView

from minetwin.config import PlantConfig, load_ml_config, load_plant_config
from minetwin.ml import ml_io
from minetwin.plant import plant_io
from minetwin.serving.lab import (
    HOLES,
    ML_TABLES,
    PLANT_TABLES,
    _changed_sensors,
    build_ml_view,
    build_plant_view,
)
from minetwin.serving.web_store import TableKey
from tests.fixtures.pipeline import ROOT
from tests.unit.test_ml_io import result as ml_result
from tests.unit.test_plant_io import result as plant_result


def ml_tables() -> dict[TableKey, pd.DataFrame]:
    frames = dict(zip(ml_io.TABLES, ml_io.result_frames(ml_result()), strict=True))
    return {key: frames[key[1]] for key in ML_TABLES}


def plant_tables() -> dict[TableKey, pd.DataFrame]:
    frames = dict(zip(plant_io.TABLES, plant_io.result_frames(plant_result()), strict=True))
    return {key: frames[key[1]] for key in PLANT_TABLES}


@pytest.fixture(scope="module")
def ml() -> dict[str, object]:
    return build_ml_view(ml_tables(), load_ml_config(ROOT / "configs" / "ml.yaml"))


@pytest.fixture(scope="module")
def plant_config() -> PlantConfig:
    return load_plant_config(ROOT / "configs" / "plant.yaml")


def test_the_ml_page_has_every_model_and_the_contract_holds(ml: dict[str, object]) -> None:
    view = MlView.model_validate({"disclaimer": "x", **ml})
    assert {s.model for s in view.r2} == set(view.models)
    assert {"random", "block"} <= {s.scheme for s in view.r2}
    assert all(s.low <= s.mean <= s.high for s in view.r2)


def test_the_control_starts_where_the_model_does(ml: dict[str, object]) -> None:
    view = MlView.model_validate({"disclaimer": "x", **ml})
    assert view.far[0].buffer_m == 0
    assert view.far[0].control == view.far[0].r2


def test_holes_are_the_richest_in_order_and_in_grams(ml: dict[str, object]) -> None:
    view = MlView.model_validate({"disclaimer": "x", **ml})
    frames = ml_tables()[("ml", ml_io.PREDICTIONS_TABLE)]
    metal = frames["true"] * (frames["depth_to"] - frames["depth_from"])
    ranking = metal.groupby(frames["hole_id"]).sum().sort_values(ascending=False)
    assert view.holes[0].hole_id == ranking.index[0]
    assert len(view.holes) == min(HOLES, len(ranking))
    first = frames[frames["hole_id"] == ranking.index[0]].sort_values("depth_from")
    assert view.holes[0].rows[0][2] == pytest.approx(first["true"].iloc[0] / 1000, abs=1e-4)
    assert all(r[3] <= r[4] <= r[5] for h in view.holes for r in h.rows)


def test_the_plant_page_keeps_every_hour_and_sets_the_leaks_apart(
    plant_config: PlantConfig,
) -> None:
    tables = plant_tables()
    found = build_plant_view(tables, plant_config)
    view = PlantView.model_validate({"disclaimer": "x", **found})
    hours = tables[("plant", plant_io.HOURS_TABLE)]
    assert len(view.hours) == len(hours)
    assert pd.Timestamp(view.hours[0][0], unit="ms") == hours["hour"].iloc[0]
    assert view.tested == int((hours["status"] == plant_io.OK).sum())
    assert not {m.model for m in view.models} & {m.model for m in view.leaks}
    assert view.delays[0].delay_h == 1
    assert 0 <= view.coverage <= 1


def test_the_drift_is_told_next_to_what_was_already_normal() -> None:
    months = pd.to_datetime(["2017-04-01", "2017-05-01", "2017-06-01", "2017-07-01"])
    rows = [
        {"month": m, "control": k < 2, "sensor": sensor, "hours": 700, "psi": psi[k]}
        for sensor, psi in {"amine": (0.1, 0.1, 0.1, 0.9), "starch": (3, 3, 1, 1)}.items()
        for k, m in enumerate(months)
    ]
    found = _changed_sensors(pd.DataFrame(rows), 0.25)
    assert found == {"sensors": 2, "test": [1, 2], "control": [1, 1], "new": ["Amina"]}
