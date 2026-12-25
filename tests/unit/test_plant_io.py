"""Tests de las tablas gold, los textos y la línea de comandos de la planta."""

import functools
import shutil
from pathlib import Path

import pandas as pd
import pytest

from minetwin.plant.plant_io import (
    FROZEN,
    MISSING,
    OK,
    TABLES,
    PlantResult,
    build_plant,
    build_plant_report,
    drift_note,
    lab_note,
    main,
    metric,
    number,
    sensors_note,
)
from minetwin.plant.soft_sensor import GAIN_COLUMNS
from tests.fixtures.plant_data import hourly_truth, raw_plant, write_zip
from tests.unit.test_plant import ROOT, config


@functools.cache
def raw() -> pd.DataFrame:
    truth = hourly_truth()
    truth.iloc[900:910, 0] = 2.5
    table = raw_plant(truth)
    kept: pd.DataFrame = table[table["date"] != truth.index[1000]]
    return kept


@functools.cache
def result() -> PlantResult:
    changes = {"start": hourly_truth(1).index[0].to_pydatetime()}
    return build_plant(raw(), config().model_copy(update=changes), 1)


def _gain(*ranges: tuple[float, float]) -> pd.DataFrame:
    names = (("lab", "last"), ("lab_sensors", "lab"), ("trees_lab_sensors", "trees_lab"))
    rows = [
        (1, *pair, 100, 12, (low + high) / 2, low, high)
        for pair, (low, high) in zip(names, ranges, strict=True)
    ]
    return pd.DataFrame(rows, columns=list(GAIN_COLUMNS))


def test_each_hour_keeps_its_state_and_forecasts() -> None:
    hours = result().hours.set_index("hour")
    index = hourly_truth(1400).index
    assert hours.loc[index[905], "status"] == FROZEN
    assert hours.loc[index[1000], "status"] == MISSING
    assert hours["status"].value_counts()[OK] == metric(result().metrics, 1, "lab", "n")
    assert {"lab", "last", "p10", "p90", "amine", "level_7"} <= set(hours.columns)
    assert hours.index.is_monotonic_increasing


def test_the_months_add_up_to_the_total_error() -> None:
    months = result().monthly
    total = metric(result().metrics, 1, "lab", "rmse")
    pooled = ((months["rmse"] ** 2 * months["n"]).sum() / months["n"].sum()) ** 0.5
    assert pooled == pytest.approx(total)
    assert months["n"].sum() == metric(result().metrics, 1, "lab", "n")


def test_the_words_follow_the_intervals() -> None:
    better, unsure, worse = (0.8, 0.9), (0.9, 1.1), (1.05, 1.2)
    assert lab_note(_gain(better, unsure, unsure), 1).startswith("Sí le gana")
    assert "−15 % (P5–P95: −20 a −10 %)" in lab_note(_gain(better, unsure, unsure), 1)
    assert lab_note(_gain(unsure, unsure, unsure), 1).startswith("No se distingue")
    text = sensors_note(_gain(better, worse, unsure), 1)
    assert "no mejoran" in text
    assert "+5 a +20 %" in text
    assert "solo uno" in sensors_note(_gain(better, better, unsure), 1)
    assert sensors_note(_gain(better, better, better), 1).startswith("Los sensores mejoran la")


@pytest.mark.parametrize(
    ("value", "digits", "text"),
    [(-0.004, 2, "0.00"), (-1.5, 1, "−1.5"), (12345.0, 0, "12 345"), (float("nan"), 2, "—")],
)
def test_numbers_read_well(value: float, digits: int, text: str) -> None:
    assert number(value, digits) == text


def test_the_drift_note_counts_months_without_change() -> None:
    month = pd.to_datetime(["2017-06-01", "2017-06-01", "2017-07-01", "2017-07-01"])
    drift = pd.DataFrame(
        {"month": month, "sensor": ["a", "b"] * 2, "hours": 1, "psi": [0.1, 0.0, 0.3, 0.5]}
    )
    monthly = pd.DataFrame({"rmse": [0.5, 0.7]})
    text = drift_note(drift, monthly, 0.25)
    assert text.startswith("Entre 0 y 2 de los 2 sensores")
    assert "0.50 a 0.70" in text


def test_the_report_says_what_it_is_and_is_repeatable() -> None:
    text = build_plant_report(result(), config())
    assert "no es un reporte conforme a JORC" in text
    assert "No tienen relación con el proyecto aurífero" in text
    assert "[SUPUESTO" in text
    assert "nan" not in text
    assert text == build_plant_report(result(), config())


def test_the_command_downloads_once_and_builds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.copytree(ROOT / "configs", tmp_path / "configs")
    plant = tmp_path / "configs" / "plant.yaml"
    text = plant.read_text(encoding="utf-8")
    text = text.replace("2017-03-29T12:00:00", "2017-04-01T00:00:00")
    text = text.replace("trees: 250", "trees: 5").replace("draws: 2000", "draws: 50")
    plant.write_text(text, encoding="utf-8")
    root = ["--root", str(tmp_path)]
    assert main(["build", *root]) == 1
    assert "make plant" in capsys.readouterr().err

    write_zip(raw(), tmp_path / "source.zip")
    calls: list[str] = []

    def fetch(url: str) -> bytes:
        calls.append(url)
        return (tmp_path / "source.zip").read_bytes()

    def offline(url: str) -> bytes:
        raise TimeoutError("sin red")

    assert main(["download", *root], offline) == 1
    assert main(["download", *root], fetch) == 0
    assert main(["download", *root], fetch) == 0
    assert len(calls) == 1
    assert main(["build", *root]) == 0
    gold = tmp_path / "data" / "03_gold"
    assert all((gold / f"{name}.parquet").is_file() for name in TABLES)
    assert (tmp_path / "reports" / "planta.md").is_file()
