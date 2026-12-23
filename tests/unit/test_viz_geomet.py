"""Pruebas de las figuras de geometalurgia (`minetwin.viz.geomet`)."""

from pathlib import Path

import numpy as np
import pytest

from minetwin.block_model.resources_io import TOTAL
from minetwin.geomet.geomet_io import TABLES, result_frames
from minetwin.viz.geomet import (
    arsenic_bins_figure,
    geomet_stamp,
    load_geomet,
    recoverable_figure,
    recovery_figure,
)
from tests.unit.test_geomet_io import CUTOFF_GPT, geomet_config, run


@pytest.fixture(scope="module")
def gold(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("gold")
    for name, frame in zip(TABLES, result_frames(run()), strict=True):
        frame.to_parquet(folder / f"{name}.parquet")
    return folder


def test_load_geomet_requires_tables(gold: Path, tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make geomet"):
        load_geomet(tmp_path)
    assert geomet_stamp(tmp_path) == 0.0
    assert geomet_stamp(gold) > 0
    assert set(load_geomet(gold)) == {"summary", "bins", "sensitivity"}


def test_recovery_figure_marks_the_mean_arsenic_on_the_curve() -> None:
    config = geomet_config().recovery
    fig = recovery_figure(config, 1000.0)
    assert np.all(np.diff(np.asarray(fig.data[0].y)) <= 0)
    assert fig.data[1].y[0] == pytest.approx(config.maximum - config.slope_per_decade)
    assert "1000 ppm" in fig.data[1].text[0]
    assert len(recovery_figure(config, float("nan")).data) == 1


def test_bars_stack_to_the_contained_ounces(gold: Path) -> None:
    bins = load_geomet(gold)["bins"]
    fig = arsenic_bins_figure(bins, TOTAL)
    assert fig.layout.barmode == "stack"
    stacked = np.asarray(fig.data[0].y) + np.asarray(fig.data[1].y)
    np.testing.assert_allclose(stacked, bins[bins["domain"] == TOTAL]["ounces"] / 1e3)
    assert list(fig.data[0].x)[-1] == "≥ 2000"


def test_recoverable_ounces_stay_below_the_contained(gold: Path) -> None:
    fig = recoverable_figure(load_geomet(gold)["summary"], TOTAL, CUTOFF_GPT)
    traces = {t.name: np.asarray(t.y) for t in fig.data}
    assert (traces["Recuperables P50"] <= traces["Contenidas P50"]).all()
