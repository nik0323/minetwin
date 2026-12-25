"""Tests del módulo de planta: lectura, resumen horario, sensor virtual y cambio del proceso."""

import functools
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from minetwin.config import PlantConfig, load_plant_config
from minetwin.plant.drift import drift_table, population_stability
from minetwin.plant.flotation import SENSORS, assay_age, hourly_table, read_flotation
from minetwin.plant.soft_sensor import (
    AGE,
    COMPARISONS,
    LAST,
    SoftSensor,
    _linear,
    error_metrics,
    error_range,
    lab_features,
    run_soft_sensor,
    sensor_features,
    temporal_splits,
)
from tests.fixtures.plant_data import START, hourly_truth, raw_plant, write_zip

ROOT = Path(__file__).parents[2]


def config() -> PlantConfig:
    """`configs/plant.yaml` con modelos chicos."""
    base = load_plant_config(ROOT / "configs" / "plant.yaml")
    model = base.model.model_copy(update={"trees": 60, "learning_rate": 0.1, "threads": 1})
    validation = base.validation.model_copy(update={"splits": 3, "draws": 200})
    changes = {"model": model, "validation": validation, "lab_delays_h": (1, 3)}
    return base.model_copy(update=changes)


@functools.cache
def hourly() -> pd.DataFrame:
    return hourly_table(raw_plant(hourly_truth()), START, 4)


@functools.cache
def result() -> SoftSensor:
    return run_soft_sensor(hourly(), config(), 1)


def _r2(model: str, delay_h: int = 1) -> float:
    m = result().metrics
    (value,) = m.loc[(m["model"] == model) & (m["delay_h"] == delay_h), "r2"]
    return float(value)


@pytest.mark.parametrize(
    ("old", "new", "match"),
    [
        ("lab_delays_h: [1,", "lab_delays_h: [0, 1,", "antes de que termine"),
        ("lab_delay_h: 1", "lab_delay_h: 9", "lab_delays_h"),
        ("strong: 0.25", "strong: 0", "strong"),
        ("first_train: 0.4", "first_train: 1.4", "first_train"),
    ],
)
def test_plant_yaml_is_valid_and_rejects_inconsistencies(
    tmp_path: Path, old: str, new: str, match: str
) -> None:
    source = ROOT / "configs" / "plant.yaml"
    assert load_plant_config(source).lab_delay_h == 1
    text = source.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "plant.yaml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(ValidationError, match=match):
        load_plant_config(path)


def test_the_original_file_is_read_with_its_decimal_comma(tmp_path: Path) -> None:
    raw = raw_plant(hourly_truth(5))
    write_zip(raw, tmp_path / "p.zip")
    read = read_flotation(tmp_path / "p.zip")
    np.testing.assert_allclose(read["amine"], raw["amine"])
    assert read["date"].tolist() == raw["date"].tolist()
    write_zip(raw.drop(columns="starch"), tmp_path / "q.zip")
    with pytest.raises(ValueError, match="Starch Flow"):
        read_flotation(tmp_path / "q.zip")


def test_each_hour_says_if_its_assay_can_be_trusted() -> None:
    truth = hourly_truth(12)
    truth.iloc[3:7, 0] = 2.5  # cuatro horas iguales: laboratorio parado
    truth.iloc[8:10, 0] = 3.5  # dos iguales: puede pasar
    raw = raw_plant(truth)
    raw.loc[raw["date"] == truth.index[11], "silica"] = [2.0, 2.1, 2.2]
    raw = raw[raw["date"] != truth.index[1]]  # falta una hora
    out = hourly_table(raw, START, 4)
    assert len(out) == 12
    assert out.index[out["frozen"]].tolist() == truth.index[3:7].tolist()
    assert out.index[out["interpolated"]].tolist() == [truth.index[11]]
    assert not out["usable"].iloc[[1, 3, 4, 5, 6, 11]].any()
    assert out["usable"].iloc[[0, 2, 7, 8, 9, 10]].all()
    later = hourly_table(raw, truth.index[5], 4)
    assert later.index[0] == truth.index[5]


def test_the_age_of_an_assay_only_looks_back() -> None:
    assay = pd.Series([np.nan, 2.0, 2.0, np.nan, 3.0, 3.0])
    assert assay_age(assay).tolist()[1:] == [0, 1, 2, 0, 1]
    assert assay_age(assay).isna().tolist()[0]
    pd.testing.assert_series_equal(assay_age(assay[:3]), assay_age(assay)[:3])


@pytest.mark.parametrize("delay_h", [1, 3])
def test_no_feature_knows_the_future(delay_h: int) -> None:
    """Cambiar todo lo que aún no se sabe no mueve las variables de una hora."""
    table, now = hourly(), 700
    changed = table.copy()
    late = np.arange(len(table)) > now - delay_h
    changed.loc[late, "silica"] = 99.0
    changed.loc[np.arange(len(table)) > now, [*SENSORS, *(f"{s}_sd" for s in SENSORS)]] = -1.0
    before, after = (
        lab_features(t, delay_h, 4, 24).join(sensor_features(t, (3, 8))).iloc[now]
        for t in (table, changed)
    )
    pd.testing.assert_series_equal(before, after)
    lab = lab_features(table, delay_h, 4, 24)
    assert lab[LAST].iloc[now] == pytest.approx(table["silica"].iloc[now - delay_h])
    assert lab["lab_lag_2"].iloc[now] == pytest.approx(table["silica"].iloc[now - delay_h - 2])


def test_an_interpolated_assay_counts_as_missing() -> None:
    table = hourly().iloc[:20].copy()
    table.loc[table.index[10], "interpolated"] = True
    lab = lab_features(table, 1, 4, 24)
    assert lab[LAST].iloc[11] == table["silica"].iloc[9]
    assert lab[AGE].iloc[11] == 1.0


def test_every_split_trains_before_it_predicts() -> None:
    c = config().validation
    splits = temporal_splits(1000, c)
    tested = np.sum([test for _, test in splits], axis=0)
    assert tested[:400].sum() == 0
    assert (tested[400:] == 1).all()
    for train, test in splits:
        assert np.flatnonzero(test)[0] - np.flatnonzero(train)[-1] == c.gap_h + 1


def test_sensors_help_when_the_amine_decides() -> None:
    """Control positivo: si los sensores informan, la validación lo muestra."""
    assert _r2("lab_sensors") > _r2("lab") + 0.1
    assert _r2("trees_lab_sensors") > _r2("trees_lab") + 0.1
    assert _r2("lab") > _r2("mean") + 0.2
    assert _r2("lab", 1) > _r2("lab", 3)  # un ensayo más viejo dice menos
    assert _r2("sensors", 1) == _r2("sensors", 3)
    assert _r2("iron") > _r2("trees_lab_sensors")
    assert _r2("iron_random") > _r2("trees_lab_sensors")
    m = result().metrics
    assert (m["n"] == m["n"].iloc[0]).all()


def test_the_metrics_come_from_the_published_predictions() -> None:
    p = result().predictions
    real = hourly().loc[p.index]
    here = real["usable"].to_numpy()
    again = error_metrics(real["silica"].to_numpy()[here], p["lab"].to_numpy()[here])
    assert again["r2"] == pytest.approx(_r2("lab"))
    assert p.index[0] == result().reference_end
    assert (p["p10"] < p["p90"]).all()
    silica = real["silica"][here]
    inside = (silica >= p["p10"][here]) & (silica <= p["p90"][here])
    assert inside.mean() == pytest.approx(0.8, abs=0.08)


def test_the_gain_compares_squared_errors() -> None:
    p, gain = result().predictions, result().gain
    real = hourly().loc[p.index]
    here = real["usable"]
    own, last = (((p[c] - real["silica"])[here] ** 2).sum() for c in ("lab", "last"))
    (ratio,) = gain.loc[(gain["base"] == "last") & (gain["delay_h"] == 1), "mse_ratio"]
    assert ratio == pytest.approx(own / last)
    assert list(zip(gain["model"], gain["base"], strict=True)) == [*COMPARISONS, *COMPARISONS]


def test_the_range_never_sees_the_test_hours() -> None:
    n = 200
    x, y = pd.DataFrame({"a": np.ones(n)}), np.tile([1.0, 2.0, 3.0, 4.0], n // 4)
    splits = [(np.arange(n) < 120, np.arange(n) >= 150)]

    def fit(old: pd.DataFrame, known: np.ndarray, new: pd.DataFrame) -> np.ndarray:
        return np.full(len(new), 2.0)

    before = error_range(fit, x, y, np.ones(n, dtype=bool), splits)
    y[120:] = 1000.0
    after = error_range(fit, x, y, np.ones(n, dtype=bool), splits)
    np.testing.assert_array_equal(before, after)
    assert (before[0][150], before[1][150]) == (0.5, 2.0)
    assert np.isnan(before[0][:150]).all()


def test_stability_is_zero_without_change_and_grows_with_it() -> None:
    rng = np.random.default_rng(0)
    base = rng.normal(size=4000)
    assert population_stability(base, base, 10) == 0
    small, large = (population_stability(base, base + d, 10) for d in (0.2, 1.0))
    assert 0 < small < 0.1 < 0.25 < large
    assert np.isfinite(population_stability(base, base + 50, 10))
    assert np.isnan(population_stability(base, np.array([np.nan]), 10))
    flat = np.full(100, 3.0)  # un sensor fijo no divide por cero
    assert population_stability(flat, flat, 10) == 0


def test_drift_is_measured_by_month_after_the_reference() -> None:
    table = hourly().copy()
    end = pd.Timestamp("2017-04-20")
    table.loc[table.index >= pd.Timestamp("2017-05-01"), "air_1"] += 40
    out = drift_table(table, ["air_1", "air_2"], end, 10)
    assert not out["control"].any()  # abril no está completo dentro de la referencia
    assert out["month"].unique().tolist() == [pd.Timestamp(d) for d in ("2017-04-01", "2017-05-01")]
    psi = out.set_index(["month", "sensor"])["psi"]
    assert psi[(pd.Timestamp("2017-05-01"), "air_1")] > 1
    assert psi[(pd.Timestamp("2017-05-01"), "air_2")] < 0.2
    assert out["hours"].tolist()[0] == 11 * 24


def test_the_control_compares_months_inside_the_reference() -> None:
    table = hourly().copy()
    table.loc[table.index < pd.Timestamp("2017-05-01"), "air_1"] += 40
    out = drift_table(table, ["air_1", "air_2"], pd.Timestamp("2017-05-20"), 10)
    control = out[out["control"]]
    assert control["month"].unique().tolist() == [pd.Timestamp("2017-04-01")]
    psi = dict(zip(control["sensor"], control["psi"], strict=True))
    assert psi["air_1"] > 1
    assert psi["air_2"] < 0.2
    assert out.loc[~out["control"], "month"].unique().tolist() == [pd.Timestamp("2017-05-01")]


def test_later_assays_never_reach_an_earlier_forecast() -> None:
    """De extremo a extremo: cambiar el último tramo no mueve nada de los anteriores."""
    table = hourly().copy()
    last = np.flatnonzero(temporal_splits(len(table), config().validation)[-1][1])[0]
    late = table.index[last:]
    table.loc[late, ["silica", "iron_concentrate", *SENSORS]] *= 5
    before = result().predictions
    after = run_soft_sensor(table, config(), 1).predictions
    kept = before.index < late[0]
    pd.testing.assert_frame_equal(after[kept], before[kept])
    # Los límites y el relleno del propio tramo salen solo del entrenamiento.
    for limit in ("p10", "p90"):
        own, known = ((p[limit] / p["lab"]).loc[late] for p in (after, before))
        np.testing.assert_allclose(own, known)


def test_the_gain_draws_whole_weeks() -> None:
    gain = result().gain
    tested = hourly().loc[result().predictions.index, "usable"]
    first = len(hourly()) - len(tested)
    weeks = np.unique((first + np.flatnonzero(tested)) // (24 * 7))
    assert (gain["weeks"] == len(weeks)).all()


def test_mixing_hours_uses_the_neighbours_of_each_hour() -> None:
    """Con un sensor que solo identifica la época, mezclar horas parece acertar."""
    table = hourly().copy()
    slow = table["silica"].rolling(48, min_periods=1).mean()
    table["silica"] = slow + 0.01 * np.sin(np.arange(len(table)))
    table[list(SENSORS)] = 0.0
    table["amine"] = np.arange(len(table), dtype=float)
    changes = {"lab_delays_h": (1,)}
    metrics = run_soft_sensor(table, config().model_copy(update=changes), 1).metrics
    r2 = metrics.set_index("model")["r2"]
    assert r2["sensors_random"] > 0.8
    assert r2["sensors"] < 0.3


def test_missing_values_are_filled_with_the_training_median() -> None:
    old = pd.DataFrame({"a": [1.0, 2.0, 3.0, np.nan]})
    known = np.array([1.0, 2.0, 3.0, 2.0])
    filled = _linear(old, known, pd.DataFrame({"a": [2.0]}))
    alone, beside = (_linear(old, known, pd.DataFrame({"a": v})) for v in ([np.nan], [np.nan, 900]))
    assert alone[0] == beside[0] == filled[0]
