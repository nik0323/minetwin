"""Tests del modelo de ley que se registra y sirve (tarea 7.2)."""

import functools
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.ml.grade_model import GradeModel, _load_pyfunc, train_grade_model
from tests.fixtures.ml_data import ml_intervals
from tests.unit.test_ml_io import config, result, swapped

GRADES = ["au_ppb", "p10_ppb", "p50_ppb", "p90_ppb"]


@functools.cache
def model() -> GradeModel:
    data = swapped()
    return train_grade_model(data, ml_intervals(data), result().grade_intervals, config(), 1)


def samples(**changes: object) -> pd.DataFrame:
    base: dict[str, object] = {
        "domain": ["BX", "MB", "SK"],
        "rock_type": ["MXBX", "MRWH", "SKN"],
        "ag_ppm": [0.3, 0.3, 0.3],
        "as_ppm": [30.0, 30.0, 30.0],
        "cu_ppm": [10.0, 10.0, 100.0],
        "zn_ppm": [10.0, 100.0, 10.0],
    }
    return pd.DataFrame(base | changes)


def test_more_arsenic_means_more_gold() -> None:
    low = model().predict(samples(as_ppm=[10.0] * 3))
    high = model().predict(samples(as_ppm=[200.0] * 3))
    assert (high["au_ppb"] > 3 * low["au_ppb"]).all()


def test_the_range_is_ordered_and_positive() -> None:
    out = model().predict(samples())
    assert (out["p10_ppb"] > 0).all()
    assert (out["p10_ppb"] <= out["p50_ppb"]).all()
    assert (out["p50_ppb"] <= out["p90_ppb"]).all()


def test_the_range_uses_the_widening_of_its_own_domain() -> None:
    data, table = swapped(), result().grade_intervals.copy()
    table.loc[table["domain"] == "BX", "widening"] += 1.0
    wider = train_grade_model(data, ml_intervals(data), table, config(), 1).predict(samples())
    base = model().predict(samples())
    ratio = (wider["p90_ppb"] / base["p90_ppb"]).to_numpy()
    np.testing.assert_allclose(ratio, [10.0, 1.0, 1.0])
    np.testing.assert_allclose(wider["au_ppb"], base["au_ppb"])


def test_a_sample_gets_the_same_answer_alone_or_in_a_batch() -> None:
    batch = model().predict(samples())
    for k in range(3):
        alone = model().predict(samples().iloc[[k]])
        np.testing.assert_allclose(alone[GRADES].iloc[0], batch[GRADES].iloc[k])


def test_the_domain_reports_its_bias_and_its_composites() -> None:
    table = result().grade_intervals.set_index("domain")
    out = model().predict(samples())
    assert out["domain_composites"].tolist() == [
        int(table["n"].to_dict()[d]) for d in ["BX", "MB", "SK"]
    ]
    assert out["domain_bias"].iloc[0] == pytest.approx(float(table["bias"].to_dict()["BX"]))


def test_saved_and_loaded_the_model_answers_the_same(tmp_path: Path) -> None:
    model().save(tmp_path / "m")
    again = _load_pyfunc(str(tmp_path / "m"))
    odd = samples(rock_type=["MXBX", None, "NUEVA"], as_ppm=[30.0, np.nan, 1e6])
    pd.testing.assert_frame_equal(again.predict(odd), model().predict(odd))
    assert again.get_raw_model() is again
    assert again.domains == model().domains
    assert not list((tmp_path / "m").glob("*.pkl"))
    json.loads((tmp_path / "m" / "model.json").read_text(encoding="utf-8"))


def test_what_the_model_does_not_know_is_said() -> None:
    out = model().predict(
        samples(
            rock_type=["MXBX", None, "NUEVA"],
            as_ppm=[1e6, 30.0, 30.0],
            zn_ppm=[10.0, np.nan, 10.0],
        )
    )
    first, second, third = out["warnings"]
    assert len(first) == 1
    assert "As" in first[0]
    assert "rango de entrenamiento" in first[0]
    assert any("sin Zn" in w for w in second)
    assert any("sin roca" in w for w in second)
    assert len(third) == 1
    assert "NUEVA" in third[0]
    assert model().predict(samples())["warnings"].tolist() == [[], [], []]


def test_absent_columns_count_as_missing_values() -> None:
    short = samples().drop(columns=["rock_type", "zn_ppm"])
    full = samples(rock_type=[None] * 3, zn_ppm=[np.nan] * 3)
    pd.testing.assert_frame_equal(model().predict(short), model().predict(full))


def test_a_domain_out_of_the_training_data_is_an_error() -> None:
    with pytest.raises(ValueError, match="BX, MB, SK"):
        model().predict(samples(domain=["BX", "MB", "ZZ"]))


def test_a_sample_without_any_element_is_an_error() -> None:
    nothing = samples(**dict.fromkeys(("ag_ppm", "as_ppm", "cu_ppm", "zn_ppm"), [np.nan] * 3))
    with pytest.raises(ValueError, match="al menos un elemento"):
        model().predict(nothing)
