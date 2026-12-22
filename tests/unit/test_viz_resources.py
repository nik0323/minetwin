"""Pruebas de las figuras de recursos (`minetwin.viz.resources`)."""

from pathlib import Path

import numpy as np
import pytest

from minetwin.block_model.resources_io import TOTAL
from minetwin.viz.resources import (
    PANELS,
    grade_tonnage_figure,
    load_resources,
    probability_figure,
    resources_stamp,
)
from tests.unit.test_resources_io import run


@pytest.fixture(scope="module")
def gold(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("gold")
    out = run()
    out.summary.to_parquet(folder / "grade_tonnage_summary.parquet")
    out.probability.to_parquet(folder / "probability_tonnage.parquet")
    return folder


def test_load_resources_requires_tables(gold: Path, tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make resources"):
        load_resources(tmp_path)
    assert resources_stamp(tmp_path) == 0.0
    assert resources_stamp(gold) > 0


@pytest.mark.parametrize("metric", list(PANELS))
def test_grade_tonnage_figure_has_band_median_and_kriging(gold: Path, metric: str) -> None:
    summary = load_resources(gold)["summary"]
    fig = grade_tonnage_figure(summary, TOTAL, "Clasificado", metric, 0.3)
    assert [t.name for t in fig.data] == ["SGS P10–P90", "SGS P50", "Kriging OK"]
    assert fig.layout.title.text == PANELS[metric][0]
    if metric == "tonnes":
        assert fig.layout.yaxis.type == "log"
        assert fig.data[1].y[0] == pytest.approx(0.064)  # 64 bloques × 1 000 t
    if metric != "ounces":
        assert len(fig.data[1].x) == 2  # sin material sobre 5 g/t, la curva termina antes


def test_probability_figure_is_decreasing(gold: Path) -> None:
    fig = probability_figure(load_resources(gold)["probability"], TOTAL, "Clasificado")
    assert np.all(np.diff(np.asarray(fig.data[0].y)) <= 0)
    assert fig.layout.showlegend is False
