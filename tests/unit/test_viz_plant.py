"""Pruebas de las figuras de la planta (`minetwin.viz.plant`)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.plant.plant_io import FROZEN, TABLES, result_frames
from minetwin.plant.soft_sensor import LEAKS, MODELS
from minetwin.viz.plant import (
    delay_figure,
    drift_figure,
    forecast_figure,
    load_plant,
    models_figure,
)
from tests.unit.test_plant_io import result


def test_load_plant_requires_tables(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make plant"):
        load_plant(tmp_path)
    for name, frame in zip(TABLES, result_frames(result()), strict=True):
        frame.to_parquet(tmp_path / f"{name}.parquet")
    assert set(load_plant(tmp_path)) == set(TABLES)


def test_forecast_figure_hides_what_has_not_arrived() -> None:
    hours = result().hours.iloc[:48]
    fig = forecast_figure(hours, hours["hour"].iloc[40])
    traces = {t.name: t for t in fig.data}
    assay = np.asarray(traces["Ensayo"].y, dtype=float)
    assert np.isfinite(assay[40])
    assert np.isnan(assay[41:]).all()
    np.testing.assert_allclose(np.asarray(traces["Predicción"].y, dtype=float), hours["lab"])
    assert "Ensayo no utilizable" not in traces


def test_forecast_figure_separates_unusable_assays() -> None:
    hours = result().hours
    bad = np.flatnonzero(hours["status"] == FROZEN)
    part = hours.iloc[bad[0] - 5 : bad[-1] + 5]
    traces = {t.name: t for t in forecast_figure(part).data}
    frozen = (part["status"] == FROZEN).to_numpy()
    assert np.isnan(np.asarray(traces["Ensayo"].y, dtype=float)[frozen]).all()
    assert np.isfinite(np.asarray(traces["Ensayo no utilizable"].y, dtype=float)[frozen]).all()


def test_models_figure_sets_the_leaks_apart() -> None:
    fig = models_figure(result().metrics, 1)
    traces = {t.name: t for t in fig.data}
    assert list(traces["Con trampa"].y) == list(LEAKS.values())
    drawn = [y for t in fig.data for y in t.y]
    assert sorted(drawn) == sorted([*MODELS.values(), *LEAKS.values()])
    assert len({t.marker.color for t in fig.data}) == 3
    low, high = fig.layout.xaxis.range
    assert low < min(0, result().metrics["r2"].min())
    assert high > max(max(t.x) for t in fig.data)


def test_delay_figure_draws_one_point_per_delay() -> None:
    fig = delay_figure(result().metrics)
    assert [list(t.x) for t in fig.data] == [[1, 3], [1, 3]]


def test_drift_figure_writes_the_real_index_in_each_cell() -> None:
    drift = pd.DataFrame(
        {
            "month": pd.to_datetime(["2017-06-01", "2017-07-01"] * 2),
            "control": [True, False] * 2,
            "sensor": ["amine", "amine", "starch", "starch"],
            "hours": 700,
            "psi": [9.0, 0.2, 0.1, 4.5],
        }
    )
    (heat,) = drift_figure(drift).data
    assert list(heat.y) == ["Amina", "Almidón"]  # el que más cambió queda arriba
    assert heat.text[1][1] == "4.50"
    assert list(heat.x) == ["06-2017<br>(control)", "07-2017"]
    assert heat.zmax < 4.5
