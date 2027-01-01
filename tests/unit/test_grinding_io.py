"""Tests de las tablas, los textos y la línea de comandos de la molienda (tarea 10.2)."""

import functools
import shutil
from pathlib import Path

import pandas as pd
import pytest

from minetwin.grinding.effect import MAIN
from minetwin.grinding.grinding_io import (
    GROUPS,
    TABLES,
    GrindingResult,
    build_grinding,
    build_grinding_report,
    effect_note,
    main,
    tradeoff_note,
)
from tests.fixtures.grinding_data import circuit_hours, raw_csv
from tests.unit.test_grinding import ROOT, config


@functools.cache
def result() -> GrindingResult:
    return build_grinding(circuit_hours(), config(), 1)


def _effects(raw: tuple[float, float, float], main_row: tuple[float, float, float]) -> pd.DataFrame:
    rows = [("raw", 0, 9, 3, *raw), (MAIN, 0, 9, 3, *main_row)]
    return pd.DataFrame(rows, columns=["spec", "lag_h", "n", "weeks", "effect", "low", "high"])


def test_bins_show_the_misleading_trend() -> None:
    bins = result().bins
    assert list(bins["group"]) == list(range(1, GROUPS + 1))
    assert bins["size"].is_monotonic_increasing
    assert bins["recovery"].iloc[-1] > bins["recovery"].iloc[0]
    assert bins["n"].sum() == len(circuit_hours())


def test_tradeoff_adds_recovery_and_lost_throughput() -> None:
    row = result().tradeoff.iloc[0]
    assert row["new_size"] == pytest.approx(0.9 * row["size"])
    expected = (1 + row["throughput_change"]) * (1 + row["recovery_gain"] / row["recovery"]) - 1
    assert row["gold_change"] == pytest.approx(expected)
    assert row["throughput_change"] < 0 < row["recovery_gain"]


def test_effect_note_says_when_the_sign_flips_and_when_it_is_unclear() -> None:
    flipped = effect_note(_effects((-0.6, -0.9, -0.3), (0.2, 0.1, 0.3)), 0.1)
    assert "signo se da vuelta" in flipped
    assert "se distingue de cero" in flipped
    assert "no se distingue" not in flipped
    table = _effects((-0.6, -0.9, -0.3), (0.2, 0.1, 0.3))
    later = table.iloc[[1]].assign(lag_h=1, low=-0.1)
    assert "al límite" in effect_note(pd.concat([table, later]), 0.1)
    same = effect_note(_effects((0.3, 0.1, 0.5), (0.1, -0.1, 0.3)), 0.1)
    assert "signo se mantiene" in same
    assert "no se distingue de cero" in same


def test_tradeoff_note_depends_on_the_result() -> None:
    row = result().tradeoff.iloc[0]
    assert "no conviene" in tradeoff_note(row)
    better = row.copy()
    better["gold_change"], better["breakeven_au"] = 0.02, float("inf")
    text = tradeoff_note(better)
    assert "conviene moler más fino" in text
    assert "no hay oro adicional" in text


def test_report_states_origin_and_limits() -> None:
    text = build_grinding_report(result(), config())
    assert "no es un reporte conforme a JORC" in text
    assert "No es la del proyecto" in text
    assert "no un experimento" in text
    assert text == build_grinding_report(result(), config())


def test_command_line_downloads_builds_and_reports_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "configs").mkdir()
    for name in ("project.yaml", "grinding.yaml"):
        shutil.copy(ROOT / "configs" / name, tmp_path / "configs" / name)
    args = ["--root", str(tmp_path)]
    assert main(["build", *args]) == 1
    assert "make grinding" in capsys.readouterr().err

    def offline(url: str) -> bytes:
        raise OSError(f"sin red: {url}")

    assert main(["download", *args], fetch=offline) == 1
    assert main(["download", *args], fetch=lambda _: raw_csv(circuit_hours(4))) == 0
    assert main(["build", *args]) == 0
    assert all((tmp_path / "data" / "03_gold" / f"{t}.parquet").is_file() for t in TABLES)
    assert (tmp_path / "reports" / "molienda.md").is_file()
