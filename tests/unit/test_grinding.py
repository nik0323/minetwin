"""Tests de la molienda: energía de Bond, horas válidas y efecto del tamaño (tarea 10.2)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from minetwin.config import GrindingConfig, find_project_root, load_grinding_config
from minetwin.grinding.bond import breakeven_grade, specific_energy, throughput_ratio
from minetwin.grinding.circuit import balance_recovery, read_circuit, valid_hours
from minetwin.grinding.effect import (
    ALL,
    EFFECT_COLUMNS,
    MAIN,
    SPECS,
    WEEK,
    lagged,
    same_conditions,
    size_by_throughput,
    size_effects,
    with_logs,
    within_slope,
)
from tests.fixtures.grinding_data import ELASTICITY, TRUE_SLOPE, circuit_hours, raw_csv

ROOT = find_project_root(Path(__file__).parent)


def config(draws: int = 200) -> GrindingConfig:
    base = load_grinding_config(ROOT / "configs" / "grinding.yaml")
    return base.model_copy(update={"effect": base.effect.model_copy(update={"draws": draws})})


def test_bond_matches_a_hand_calculation() -> None:
    # 10 · 12 · (1/√100 − 1/√10 000) = 120 · (0.1 − 0.01)
    assert specific_energy(100, 10_000, 12) == pytest.approx(10.8)


@given(st.floats(20, 500), st.floats(0.5, 0.99))
def test_grinding_finer_always_costs_energy_and_throughput(size: float, factor: float) -> None:
    assert specific_energy(size * factor, 2000, 14) > specific_energy(size, 2000, 14)
    ratio = throughput_ratio(size, size * factor, 2000)
    assert 0 < ratio < 1
    # A potencia fija, tonelaje × energía no cambia.
    power = ratio * specific_energy(size * factor, 2000, 14)
    assert power == pytest.approx(specific_energy(size, 2000, 14))


@pytest.mark.parametrize("product", [0.0, 2000.0, 3000.0])
def test_bond_rejects_a_product_that_is_not_finer(product: float) -> None:
    with pytest.raises(ValueError, match="P80"):
        specific_energy(product, 2000, 14)


def test_breakeven_grade_pays_exactly_for_the_energy() -> None:
    grade = breakeven_grade(2.0, 0.5, 0.1, 31.1034768 * 80)
    assert grade * 0.005 * 80 == pytest.approx(2.0 * 0.1)
    assert breakeven_grade(2.0, 0.0, 0.1, 2750) == float("inf")


def test_reader_keeps_the_useful_columns_in_order(tmp_path: Path) -> None:
    hours = circuit_hours(2)
    path = tmp_path / "plant.csv"
    path.write_bytes(raw_csv(hours.iloc[::-1]))
    pd.testing.assert_frame_equal(read_circuit(path), hours, check_freq=False)


def test_reader_rejects_missing_columns_and_repeated_hours(tmp_path: Path) -> None:
    path = tmp_path / "plant.csv"
    path.write_text("date,rougher.input.feed_size\n2016-01-01,50\n", encoding="utf-8")
    with pytest.raises(ValueError, match="faltan columnas"):
        read_circuit(path)
    hours = circuit_hours(1)
    path.write_bytes(raw_csv(pd.concat([hours, hours.iloc[:1]])))
    with pytest.raises(ValueError, match="horas repetidas"):
        read_circuit(path)


def test_recovery_closes_the_metal_balance() -> None:
    hours = circuit_hours(1)
    np.testing.assert_allclose(balance_recovery(hours), hours["recovery"])


def test_valid_hours_drop_stops_gaps_and_impossible_values() -> None:
    hours = circuit_hours(1)
    bad = {"size": 400.0, "throughput": 0.0, "recovery": 100.0, "feed_au": 0.0, "tail_au": 0.0}
    for row, (column, value) in enumerate(bad.items()):
        hours.iloc[row, hours.columns.get_loc(column)] = value  # type: ignore[index]
    hours.iloc[len(bad), 0] = np.nan
    kept = valid_hours(hours, config().limits)
    pd.testing.assert_frame_equal(kept, hours.iloc[len(bad) + 1 :], check_freq=False)


def test_raw_reading_is_fooled_and_the_main_one_recovers_the_truth() -> None:
    effects = size_effects(circuit_hours(), config().effect, 1)
    now = effects[effects["lag_h"] == 0]
    truth = TRUE_SLOPE * np.log(0.9)
    raw, main = (now[now["spec"] == name].iloc[0] for name in ("raw", MAIN))
    assert raw["high"] < 0 < truth
    assert main["low"] < truth < main["high"]
    assert main["effect"] == pytest.approx(truth, abs=0.05)


def test_effects_cover_every_reading_and_lag() -> None:
    effects = size_effects(circuit_hours(4), config(20).effect, 1)
    assert list(effects.columns) == list(EFFECT_COLUMNS)
    assert list(effects["spec"]) == [*SPECS, MAIN, MAIN, MAIN]
    assert list(effects["lag_h"]) == [0] * len(SPECS) + [1, 2, 3]
    assert (effects["low"] <= effects["high"]).all()


def test_throughput_elasticity_is_recovered() -> None:
    value, low, high = size_by_throughput(circuit_hours(), config().effect, 1)
    assert value == pytest.approx(ELASTICITY, abs=0.03)
    assert low < value < high


def test_lag_joins_each_hour_with_a_later_recovery() -> None:
    hours = circuit_hours(1)
    moved = lagged(hours, 3)
    assert len(moved) == len(hours) - 3
    assert moved["recovery"].iloc[0] == hours["recovery"].iloc[3]
    assert moved["size"].iloc[0] == hours["size"].iloc[0]


def test_slope_matches_least_squares_and_needs_two_weeks() -> None:
    table = with_logs(circuit_hours(3))
    slope, *_ = within_slope(table, "recovery", ("log_size",), ALL, 10, 0.9, 1)
    assert slope == pytest.approx(np.polyfit(table["log_size"], table["recovery"], 1)[0])
    with pytest.raises(ValueError, match="dos semanas"):
        within_slope(table.iloc[:168], "recovery", ("log_size",), WEEK, 10, 0.9, 1)


def test_same_conditions_keep_only_the_effect_of_the_size() -> None:
    hours = circuit_hours()
    table = same_conditions(hours)
    slope, _ = np.polyfit(np.log(table["size"]), table["recovery"], 1)
    want, *_ = within_slope(
        with_logs(hours), "recovery", ("log_size", *SPECS[MAIN][1]), WEEK, 2, 0.9, 1
    )
    assert slope == pytest.approx(want)
    assert table["size"].median() == pytest.approx(hours["size"].median(), rel=0.02)
    assert table["recovery"].median() == pytest.approx(hours["recovery"].median(), abs=0.2)


def test_config_rejects_impossible_ranges() -> None:
    data = config().model_dump()
    for section, key, value in (
        ("limits", "size_um", (150.0, 20.0)),
        ("bond", "feed_um", 100.0),
    ):
        broken = {**data, section: {**data[section], key: value}}
        with pytest.raises(ValidationError):
            GrindingConfig.model_validate(broken)
