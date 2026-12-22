"""Pruebas de las figuras de la validación de la SGS (`minetwin.viz.simulation`)."""

from pathlib import Path

import pytest

from minetwin.geostats.sgs_validation_io import TABLES
from minetwin.viz.simulation import (
    histogram_figure,
    load_simulation,
    simulation_stamp,
    variogram_figure,
)
from tests.unit.test_sgs_validation_io import run


@pytest.fixture(scope="module")
def gold(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("gold")
    out = run()
    for name, frame in zip(TABLES, (out.histogram, out.variogram, out.summary), strict=True):
        frame.to_parquet(folder / f"{name}.parquet")
    return folder


def test_load_simulation_requires_tables(gold: Path, tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make sgs-validation"):
        load_simulation(tmp_path)
    assert simulation_stamp(tmp_path) == 0.0
    assert simulation_stamp(gold) > 0
    assert set(load_simulation(gold)) == {"histogram", "variogram", "summary"}


def test_variogram_figure_has_band_simulation_model_and_data(gold: Path) -> None:
    fig = variogram_figure(load_simulation(gold)["variogram"], "A")
    assert len(fig.data) == 12  # 4 trazas por dirección
    names = [t.name for t in fig.data[:4]]
    assert names == ["P10–P90 realizaciones", "Realizaciones", "Modelo", "Datos"]
    assert fig.data[0].fill == "toself"
    assert sum(t.showlegend is not False for t in fig.data) == 4


@pytest.mark.parametrize("space", ["ns", "grade"])
def test_histogram_figure_has_realizations_and_reference(gold: Path, space: str) -> None:
    fig = histogram_figure(load_simulation(gold)["histogram"], "A", space)  # type: ignore[arg-type]
    assert len(fig.data[0].x) == 4 * 4  # 4 realizaciones × 4 estadísticos
    assert len(fig.data[1].x) == 4
    assert fig.data[1].marker.symbol == "diamond"
    title = fig.layout.yaxis.title.text
    assert title == ("Normal score" if space == "ns" else "Au (g/t)")
