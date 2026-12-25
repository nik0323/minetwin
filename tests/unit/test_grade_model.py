"""Tests del modelo de ley que se registra y sirve (tarea 7.2)."""

import dataclasses
import functools
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.ml.boosting import mean_predictor, quantile_predictor
from minetwin.ml.features import grade_features
from minetwin.ml.grade_model import ElementRange, GradeModel, _load_pyfunc, train_grade_model
from minetwin.utils.seeds import derive_seed
from tests.fixtures.ml_data import ml_intervals
from tests.unit.test_ml_io import config, result, swapped

GRADES = ["au_ppb", "p10_ppb", "p50_ppb", "p90_ppb"]
ELEMENTS = ("ag_ppm", "as_ppm", "cu_ppm", "zn_ppm")


@functools.cache
def model() -> GradeModel:
    data = swapped()
    return train_grade_model(data, ml_intervals(data), result().grade_intervals, config(), 1)


def samples(**changes: object) -> pd.DataFrame:
    base: dict[str, object] = {
        "domain": ["BX", "MB", "SK"],
        "rock_type": ["MXBX", "MRWH", "SKN"],
        "ag_ppm": [0.3, 0.3, 0.3],
        "as_ppm": [40.0, 30.0, 30.0],
        "cu_ppm": [10.0, 10.0, 100.0],
        "zn_ppm": [10.0, 100.0, 10.0],
    }
    return pd.DataFrame(base | changes)


def test_the_served_model_is_the_validated_one() -> None:
    """Mismos parámetros, semillas y escalas que el caso 1; ampliación en log10 a ambos lados."""
    data, c = swapped(), config()
    x = grade_features(data, ml_intervals(data), c.grade.elements, c.log_floor)
    y = data["au_ppb_cap"].to_numpy()
    mean = mean_predictor(c.model, derive_seed(1, "grade"))(x, y, x)
    low, middle, high = (
        quantile_predictor(q, c.model, derive_seed(1, "q", k))(x, np.log10(y), x)
        for k, q in enumerate((0.1, 0.5, 0.9))
    )
    table = result().grade_intervals.set_index("domain")["widening"]
    extra = data["domain"].map(table).to_numpy(dtype=np.float64)
    expected = np.sort(np.column_stack([low - extra, middle, high + extra]), axis=1)
    raw = data.rename(columns={f"{e}_cap": e for e in ELEMENTS}).assign(
        rock_type=x["rock_type"].astype(str)
    )
    out = model().predict(raw)
    np.testing.assert_allclose(out["au_ppb"], mean)
    np.testing.assert_allclose(out[["p10_ppb", "p50_ppb", "p90_ppb"]], 10**expected)
    assert out["warnings"].map(len).sum() == 0  # nada del entrenamiento está fuera de rango


def test_crossed_quantiles_are_put_in_order() -> None:
    narrow = {
        name: dataclasses.replace(info, widening=-3.0) for name, info in model().domains.items()
    }
    out = dataclasses.replace(model(), domains=narrow).predict(samples())
    assert (out["p10_ppb"] <= out["p50_ppb"]).all()
    assert (out["p50_ppb"] <= out["p90_ppb"]).all()


def test_more_arsenic_means_more_gold() -> None:
    low = model().predict(samples(as_ppm=[15.0] * 3))
    high = model().predict(samples(as_ppm=[150.0] * 3))
    assert (high["au_ppb"] > 3 * low["au_ppb"]).all()


def test_a_sample_gets_the_same_answer_alone_or_in_a_batch() -> None:
    batch = model().predict(samples())
    for k in range(3):
        alone = model().predict(samples().iloc[[k]])
        np.testing.assert_allclose(alone[GRADES].iloc[0], batch[GRADES].iloc[k])


def test_each_domain_reports_its_quality_and_what_it_was_trained_with() -> None:
    table = result().grade_intervals.set_index("domain")
    out = model().predict(samples())
    names = ["BX", "MB", "SK"]
    assert out["domain_composites"].tolist() == [int(table["n"].to_dict()[d]) for d in names]
    for column, source in (("domain_bias", "bias"), ("domain_bias_uncapped", "bias_uncapped")):
        np.testing.assert_allclose(out[column], [float(table[source].to_dict()[d]) for d in names])
    data = swapped()
    here = data.loc[data["domain"] == "MB", "as_ppm_cap"]
    info = model().domains["MB"]
    assert info.ranges["as_ppm"] == ElementRange(here.min(), here.median(), here.max())
    assert info.rocks == ("MRWH",)


def test_a_model_saved_before_the_factor_still_loads(tmp_path: Path) -> None:
    model().save(tmp_path / "m")
    path = tmp_path / "m" / "model.json"
    meta = json.loads(path.read_text(encoding="utf-8"))
    factor = meta.pop("factor")
    path.write_text(json.dumps(meta), encoding="utf-8")
    old = GradeModel.load(tmp_path / "m").predict(samples())
    np.testing.assert_allclose(factor * old["au_ppb"], model().predict(samples())["au_ppb"])


def test_saved_and_loaded_the_model_answers_the_same(tmp_path: Path) -> None:
    model().save(tmp_path / "m")
    again = _load_pyfunc(str(tmp_path / "m"))
    odd = samples(as_ppm=[30.0, 1e6, 0.0])
    pd.testing.assert_frame_equal(again.predict(odd), model().predict(odd))
    assert again.get_raw_model() is again
    assert again.domains == model().domains
    assert not list((tmp_path / "m").glob("*.pkl"))
    json.loads((tmp_path / "m" / "model.json").read_text(encoding="utf-8"))


def test_a_model_registered_on_windows_loads_on_linux(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model().save(tmp_path / "data" / "grade_model")
    asked: list[str] = []

    def recorded(path: str) -> Path:
        asked.append(path)
        return Path(path)

    # En Windows las dos barras sirven: se mira el texto de la ruta, no solo si abre.
    monkeypatch.setattr("minetwin.ml.grade_model.Path", recorded)
    again = _load_pyfunc(f"{tmp_path.as_posix()}/data\\grade_model")
    assert again.domains == model().domains
    assert asked == [f"{tmp_path.as_posix()}/data/grade_model"]


def test_out_of_the_range_of_its_domain_the_limit_is_used_and_said() -> None:
    ranges = {name: info.ranges["cu_ppm"].high for name, info in model().domains.items()}
    # Normal en SK, imposible en BX: el límite es el del dominio.
    copper = model().domains["SK"].ranges["cu_ppm"].median
    assert copper > ranges["BX"]
    out = model().predict(samples(cu_ppm=[copper, 10.0, copper]))
    first, second, third = out["warnings"]
    assert len(first) == 1
    assert "Cu" in first[0]
    assert "BX" in first[0]
    assert (second, third) == ([], [])
    at_limit = model().predict(samples(cu_ppm=[ranges["BX"], 10.0, copper]))
    np.testing.assert_allclose(out[GRADES], at_limit[GRADES])
    below = model().predict(samples(cu_ppm=[0.0, 10.0, copper]))
    assert "Cu" in below["warnings"][0][0]


def test_the_limit_itself_is_not_out_of_range() -> None:
    top = model().domains["BX"].ranges["cu_ppm"].high
    out = model().predict(samples(cu_ppm=[top * (1 + 1e-12), 10.0, 100.0]))
    assert out["warnings"][0] == []


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"domain": ["BX", "MB", "ZZ"]}, "ZZ.*BX, MB, SK"),
        ({"rock_type": ["MXBX", "MRWH", "NUEVA"]}, "NUEVA.*SK.*SKN"),
        ({"rock_type": ["MRWH", "MRWH", "SKN"]}, "MRWH.*BX.*MXBX"),
        ({"rock_type": ["MXBX", None, "SKN"]}, "rock_type"),
        ({"zn_ppm": [10.0, np.nan, 10.0]}, "zn_ppm"),
    ],
)
def test_what_was_never_validated_is_an_error(changes: dict[str, object], message: str) -> None:
    """En el entrenamiento no hay muestras incompletas: su rango y su sesgo no valdrían."""
    with pytest.raises(ValueError, match=message):
        model().predict(samples(**changes))


def test_an_absent_column_is_a_missing_value() -> None:
    with pytest.raises(ValueError, match="zn_ppm"):
        model().predict(samples().drop(columns="zn_ppm"))
