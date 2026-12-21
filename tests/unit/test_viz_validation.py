"""Pruebas de las figuras de validación (`minetwin.viz.validation`)."""

from pathlib import Path

import pytest

from minetwin.geostats.validation_io import TABLES, ValidationResult
from minetwin.viz.validation import (
    SERIES,
    crossval_figure,
    load_validation,
    qkna_figure,
    swath_figure,
    validation_stamp,
)
from tests.unit.test_validation_io import result


@pytest.fixture(scope="module")
def tables() -> ValidationResult:
    return result()


@pytest.fixture(scope="module")
def gold(tmp_path_factory: pytest.TempPathFactory, tables: ValidationResult) -> Path:
    folder = tmp_path_factory.mktemp("gold")
    frames = (
        tables.global_check,
        tables.swaths,
        tables.crossval,
        tables.crossval_summary,
        tables.qkna,
    )
    for name, frame in zip(TABLES, frames, strict=True):
        frame.to_parquet(folder / f"{name}.parquet")
    return folder


def test_load_validation_requires_tables(gold: Path, tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make validation"):
        load_validation(tmp_path)
    assert validation_stamp(tmp_path) == 0.0
    assert validation_stamp(gold) > 0
    assert set(load_validation(gold)) == {"global", "swaths", "crossval", "summary", "qkna"}


def test_swath_figure_has_ok_nn_and_composites(gold: Path) -> None:
    data = load_validation(gold)
    fig = swath_figure(data["swaths"], "A", "x")
    assert [t.name for t in fig.data] == [label for label, _ in SERIES.values()]
    assert fig.layout.xaxis.title.text == "Este (m)"
    assert len(fig.data[0].x) == len(fig.data[2].x) > 0


def test_crossval_figure_is_log_log_with_identity(gold: Path) -> None:
    data = load_validation(gold)
    fig = crossval_figure(data["crossval"], "A", "hole")
    assert fig.layout.xaxis.type == "log"
    assert len(fig.data[0].x) == 500
    assert fig.data[1].name == "1:1"
    empty = crossval_figure(data["crossval"], "Z", "hole")
    assert len(empty.data[0].x) == 0


def test_qkna_figure_has_two_panels(gold: Path) -> None:
    data = load_validation(gold)
    fig = qkna_figure(data["qkna"], "A", 24)
    assert len(fig.data) == 2
    assert list(fig.data[0].x) == [8, 24]
    assert fig.layout.yaxis.range[1] == 1.0  # eficiencia en escala fija
    assert fig.layout.yaxis2.range[0] == 0.0
