"""Tests de los tres casos de ML de punta a punta, con datos sintéticos."""

import dataclasses
import functools
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.config import (
    MlConfig,
    SearchConfig,
    load_kriging_config,
    load_ml_config,
    load_project_config,
)
from minetwin.geostats.variography import Structure, VariogramModel
from minetwin.ml.domains import run_domain_case
from minetwin.ml.evaluate import regression_metrics
from minetwin.ml.grade import GradeCase, _intervals, run_grade_case
from minetwin.ml.grade_checks import bias_table, buffer_table
from minetwin.ml.ml_io import (
    TABLES,
    MlResult,
    build_ml,
    build_ml_report,
    main,
    result_frames,
    scarce_domain_note,
)
from minetwin.ml.spatial_cv import cv_folds, spatial_groups
from tests.fixtures.ml_data import ml_composites, ml_intervals

ROOT = Path(__file__).parents[2]
SEARCH: SearchConfig = load_kriging_config(ROOT / "configs" / "kriging.yaml").search


def config() -> MlConfig:
    """`configs/ml.yaml` con modelos chicos."""
    base = load_ml_config(ROOT / "configs" / "ml.yaml")
    return base.model_copy(
        update={
            "cv": base.cv.model_copy(update={"folds": 4, "repeats": 2}),
            "model": base.model.model_copy(
                update={"trees": 40, "learning_rate": 0.2, "min_leaf_samples": 10, "threads": 1}
            ),
            # Las plataformas del fixture están a 300 m: 200 no quita nada y 400 quita la vecina.
            "grade": base.grade.model_copy(
                update={"shap_samples": 50, "buffers_m": (200.0, 400.0), "bias_draws": 200}
            ),
            "anomaly": base.anomaly.model_copy(update={"trees": 20}),
        }
    )


def models() -> dict[str, VariogramModel]:
    structure = Structure(2e4, 60.0, 60.0, 60.0)
    return {d: VariogramModel(nugget=1e4, structures=(structure,)) for d in ("BX", "MB", "SK")}


def swapped() -> pd.DataFrame:
    """Un tramo de 20 m de brecha logueado como mármol."""
    data = ml_composites()
    wrong = (data["hole_id"] == "H05A") & data["depth_from"].between(20, 38)
    source = data[(data["hole_id"] == "H05B") & (data["domain"] == "SK")]
    columns = ["cu_ppm_cap", "zn_ppm_cap", "as_ppm_cap", "au_ppb_cap"]
    data.loc[wrong, columns] = source[columns].to_numpy()
    return data


@functools.cache
def result() -> MlResult:
    data = swapped()
    return build_ml(data, ml_intervals(data), models(), config(), SEARCH, 500.0, 1)


def _metric(model: str, scheme: str, column: str = "r2", domain: str = "TOTAL") -> float:
    m = result().grade_metrics
    row = m[(m["model"] == model) & (m["scheme"] == scheme) & (m["domain"] == domain)]
    assert row["repeat"].tolist() == [0, 1]
    return float(row[column].mean())


def test_gold_is_predicted_from_arsenic_far_from_the_data() -> None:
    assert _metric("geochem", "block") > 0.6
    assert _metric("geochem", "block") > _metric("domain_mean", "block") + 0.3


def test_every_model_is_compared_on_the_same_composites() -> None:
    m = result().grade_metrics
    assert (m.groupby(["repeat", "scheme", "domain"])["n"].nunique() == 1).all()
    assert set(m["model"]) == {"kriging", "domain_mean", "geochem", "geochem_position"}


def test_the_published_prediction_is_the_one_of_the_block_scheme() -> None:
    p, m = result().grade_predictions, result().grade_metrics
    row = m[(m["model"] == "geochem") & (m["domain"] == "TODOS") & (m["repeat"] == 0)]
    row = row.set_index("scheme")
    again = regression_metrics(p["true"].to_numpy(), p["estimate"].to_numpy(), 500.0)
    for name in ("r2", "bias", "auc"):
        assert again[name] == pytest.approx(float(row[name]["block"]))
    assert again["r2"] != pytest.approx(float(row["r2"]["random"]))


def _folds(seed: int) -> dict[str, np.ndarray]:
    c = config().cv
    return cv_folds(spatial_groups(swapped(), c), c, seed)


def _grade(data: pd.DataFrame, folds: dict[str, np.ndarray]) -> GradeCase:
    return run_grade_case(data, ml_intervals(swapped()), [folds], {}, config(), SEARCH, 500.0, 1)


def test_what_is_published_depends_only_on_the_block_folds() -> None:
    one, other = _folds(1), _folds(2)
    mixed = {**other, "block": one["block"]}
    p1, p2 = (_grade(swapped(), f).predictions for f in (one, mixed))
    pd.testing.assert_frame_equal(p1, p2)
    d1, d2 = (run_domain_case(swapped(), f, config(), 1) for f in (one, mixed))
    pd.testing.assert_frame_equal(d1.confusion, d2.confusion)
    pd.testing.assert_frame_equal(d1.review, d2.review)
    changed = {**one, "block": other["block"]}
    assert not _grade(swapped(), changed).predictions["p90"].equals(p1["p90"])


def test_the_geochemical_model_does_not_know_where_it_is() -> None:
    data = swapped()
    moved = data.copy()
    order = np.random.default_rng(0).permutation(len(data))
    for name in ("x_mid", "y_mid", "z_mid"):
        moved[name] = data[name].to_numpy()[order]
    one, two = (_grade(d, _folds(1)) for d in (data, moved))
    columns = ["estimate", "p10", "p50", "p90"]
    pd.testing.assert_frame_equal(one.predictions[columns], two.predictions[columns])


def test_shap_explains_the_whole_prediction() -> None:
    data = swapped()
    every = config().grade.model_copy(update={"shap_samples": len(data)})
    c = config().model_copy(update={"grade": every})
    case = run_grade_case(data, ml_intervals(data), [_folds(1)], {}, c, SEARCH, 500.0, 1)
    total = case.shap.groupby("sample")["contribution"].sum().to_numpy()
    slope = np.polyfit(total, np.log(case.predictions["estimate"].to_numpy()), 1)[0]
    assert slope == pytest.approx(1.0, abs=0.15)


def test_unclassified_and_not_estimable_composites_stay_out() -> None:
    data = swapped()
    extra = data.head(60).assign(hole_id="X1", au_ppb_cap=1e6)
    extra.loc[extra.index[:30], "domain"] = "NR"
    extra.loc[extra.index[30:], "estimable"] = False
    both = pd.concat([data, extra], ignore_index=True)
    out = build_ml(both, ml_intervals(data), models(), config(), SEARCH, 500.0, 1)
    pd.testing.assert_frame_equal(out.grade_metrics, result().grade_metrics)


def _buffer(model: str, buffer_m: float, domain: str = "TODOS") -> pd.DataFrame:
    b = result().grade_buffer
    row = b[(b["model"] == model) & (b["buffer_m"] == buffer_m) & (b["domain"] == domain)]
    assert row["repeat"].tolist() == [0, 1]
    return row.reset_index(drop=True)


def test_without_a_buffer_the_table_repeats_the_official_figure() -> None:
    m = result().grade_metrics
    official = m[(m["model"] == "geochem") & (m["scheme"] == "block") & (m["domain"] == "TODOS")]
    row = _buffer("geochem", 0.0)
    for name in ("n", "r2", "bias", "auc"):
        np.testing.assert_allclose(row[name], official[name])
    total = result().grade_intervals.set_index("domain")["coverage"].to_dict()["TOTAL"]
    assert row["coverage"][0] == pytest.approx(total)
    # Hasta 200 m no hay nada que sacar: mismo entrenamiento, misma predicción.
    np.testing.assert_allclose(_buffer("geochem", 200.0)["r2"], row["r2"])
    assert _buffer("geochem", 200.0)["coverage"][0] == pytest.approx(total)


def test_the_buffer_takes_the_near_data_away_and_the_control_does_not() -> None:
    near, wide = _buffer("geochem", 0.0), _buffer("geochem", 400.0)
    control = _buffer("geochem_thinned", 400.0)
    assert (wide["distance_m"] > 400).all()
    assert (wide["train_n"] < near["train_n"]).all()
    np.testing.assert_allclose(control["train_n"], wide["train_n"])
    assert (control["distance_m"] < wide["distance_m"]).all()
    assert (wide["n"] == near["n"]).all()  # se mide en los mismos compósitos
    assert wide["coverage"].notna().tolist() == [True, False]  # rangos: solo el primer reparto
    places = {"TODOS", "BX", "MB", "SK", "RICOS", "RESTO"}
    assert set(result().grade_buffer["domain"]) == places
    simple = _buffer("domain_mean", 400.0)
    assert (simple["r2"] != _buffer("domain_mean", 0.0)["r2"]).all()  # también pierde los cercanos


def test_the_blocks_with_most_metal_are_measured_apart() -> None:
    data = swapped()
    blocks = spatial_groups(data, config().cv)["block"]
    metal = data.groupby(blocks)["au_ppb_cap"].sum().sort_values(ascending=False)
    rich = np.isin(blocks, metal.index[: config().grade.rich_blocks])
    rows = _buffer("geochem", 0.0, "RICOS"), _buffer("geochem", 0.0, "RESTO")
    assert [int(r["n"][0]) for r in rows] == [rich.sum(), (~rich).sum()]
    p = result().grade_predictions
    true, estimate = (p[c].to_numpy()[rich] for c in ("true", "estimate"))
    assert rows[0]["r2"][0] == pytest.approx(regression_metrics(true, estimate, 500.0)["r2"])


@functools.cache
def _case() -> tuple[list[dict[str, np.ndarray]], GradeCase]:
    repeats = [_folds(1), _folds(2)]
    data = swapped()
    return repeats, run_grade_case(
        data, ml_intervals(data), repeats, {}, config(), SEARCH, 500.0, 1
    )


def _buffers(*widths: float) -> tuple[MlConfig, pd.DataFrame]:
    grade = config().grade.model_copy(update={"buffers_m": widths})
    c = config().model_copy(update={"grade": grade})
    repeats, case = _case()
    data = swapped()
    return c, buffer_table(data, ml_intervals(data), repeats, case, c, 500.0, 1)


def test_a_buffer_that_leaves_a_group_without_data_is_not_measured() -> None:
    c, some = _buffers(400.0, 5000.0)
    assert set(some["buffer_m"]) == {0.0, 400.0}  # todas las franjas, con los mismos compósitos
    assert (some.groupby(["repeat", "domain"])["n"].nunique() == 1).all()
    text = build_ml_report(dataclasses.replace(result(), grade_buffer=some), c, 500.0)
    assert "Sin medir: 5 000 m" in text
    c, none = _buffers(5000.0)
    text = build_ml_report(dataclasses.replace(result(), grade_buffer=none), c, 500.0)
    assert "nan" not in text
    assert "Con una franja" not in text


def test_the_report_shows_the_control_and_not_the_model_twice() -> None:
    buffer = result().grade_buffer.copy()
    wide = buffer["buffer_m"] == 400
    buffer.loc[wide & (buffer["model"] == "geochem"), "r2"] = 0.123
    buffer.loc[wide & (buffer["model"] == "geochem_thinned"), "r2"] = 0.456
    text = build_ml_report(dataclasses.replace(result(), grade_buffer=buffer), config(), 500.0)
    assert "bloques al azar, el R² es 0.46" in text
    assert "| 0.12 | 0.46 |" in text


def test_the_bias_row_is_the_one_calculated_by_hand() -> None:
    data = swapped()
    repeats, case = _case()
    row = bias_table(data, repeats, case, config(), 1).set_index("domain").to_dict("index")["MB"]
    y, u = (data[c].to_numpy() for c in ("au_ppb_cap", "au_ppb"))
    here = (data["domain"] == "MB").to_numpy()
    before, after, fixed = [], [], []
    for estimate, folds in zip(case.official, repeats, strict=True):
        corrected = estimate.copy()
        for fold in np.unique(folds["block"]):
            held = here & (folds["block"] == fold)
            known = here & (folds["block"] != fold)
            corrected[held] *= y[known].sum() / estimate[known].sum()
        before.append(((estimate - y)[here] ** 2).mean())
        after.append(((corrected - y)[here] ** 2).mean())
        fixed.append(corrected[here].sum())
    mean = case.official.mean(axis=0)[here].sum()
    assert row["bias"] == pytest.approx(mean / y[here].sum() - 1)
    assert row["bias_uncapped"] == pytest.approx(mean / u[here].sum() - 1)
    assert row["uncapped_low"] < row["bias_uncapped"] < row["uncapped_high"]
    assert row["corrected_bias"] == pytest.approx(np.mean(fixed) / y[here].sum() - 1)
    assert row["rmse"] == pytest.approx(np.sqrt(np.mean(before)))
    assert row["corrected_rmse"] == pytest.approx(np.sqrt(np.mean(after)))
    assert row["mse_ratio"] == pytest.approx(np.mean(after) / np.mean(before))
    blocks = spatial_groups(data, config().cv)["block"][here]
    totals = pd.DataFrame({"e": case.official.mean(axis=0)[here], "y": y[here]}).groupby(blocks)
    ratio = totals.sum().pipe(lambda t: t["e"] / t["y"])
    assert ratio.min() - 1 <= row["bias_low"] <= row["bias_high"] <= ratio.max() - 1 + 0.05


def test_the_bias_is_the_published_one_and_its_interval_contains_it() -> None:
    bias = result().grade_bias.set_index("domain")
    published = result().grade_intervals.set_index("domain")
    assert list(bias.index) == list(published.index)
    np.testing.assert_allclose(bias["bias"], published["bias"])
    assert (bias["bias_low"] < bias["bias_high"]).all()
    assert (bias["blocks"] == 12).all()
    assert (
        (bias["ratio_low"] <= bias["mse_ratio"]) & (bias["mse_ratio"] <= bias["ratio_high"])
    ).all()


def _with_bias(**values: float) -> str:
    table = result().grade_bias.assign(**values)
    changed = dataclasses.replace(result(), grade_bias=table)
    return build_ml_report(changed, config(), 500.0)


def test_a_bias_that_rounds_to_zero_has_no_sign() -> None:
    assert "| 0 % |" in _with_bias(corrected_bias=-0.001)
    assert "-0 %" not in _with_bias(corrected_bias=-0.001)


def test_the_report_separates_a_measured_bias_from_an_uncertain_one() -> None:
    noise = {"bias": -0.07, "bias_low": -0.2, "bias_high": 0.1}
    worse = _with_bias(**noise, mse_ratio=1.05, ratio_low=1.02, ratio_high=1.1)
    assert "El intervalo (-20 % a +10 %) incluye el 0" in worse
    assert "con 12 bloques" in worse
    assert "azar" not in worse.split("### Sesgo por dominio")[1].split("|")[0]
    assert "sube el error cuadrático 5 %" in worse
    assert "no se aplica" in worse
    unclear = _with_bias(**noise, mse_ratio=1.0, ratio_low=0.9, ratio_high=1.1)
    assert "no cambia el error de forma clara" in unclear
    better = _with_bias(
        bias=-0.3, bias_low=-0.4, bias_high=-0.2, mse_ratio=0.9, ratio_low=0.8, ratio_high=0.95
    )
    assert "El intervalo (-40 % a -20 %) no incluye el 0" in better
    assert "baja el error cuadrático 10 %" in better
    assert "conviene" not in better  # un solo criterio no basta para cambiar el modelo
    few = _with_bias(
        bias_low=np.nan,
        bias_high=np.nan,
        uncapped_low=np.nan,
        uncapped_high=np.nan,
        mse_ratio=0.5,
        ratio_low=np.nan,
        ratio_high=np.nan,
    )
    assert "nan" not in few
    assert "no cambia el error de forma clara" in few


def test_models_that_reach_everything_are_also_measured_everywhere() -> None:
    m = result().grade_metrics
    everywhere = m[(m["domain"] == "TODOS") & (m["scheme"] == "block")]
    assert set(everywhere["model"]) == {"domain_mean", "geochem", "geochem_position"}
    assert (everywhere["n"] == len(ml_composites())).all()


def test_the_number_of_workers_does_not_change_the_result() -> None:
    data = swapped()
    model = config().model.model_copy(update={"workers": 1})
    one = config().model_copy(update={"model": model})
    again = build_ml(data, ml_intervals(data), models(), one, SEARCH, 500.0, 1)
    pd.testing.assert_frame_equal(result().grade_metrics, again.grade_metrics)


def test_intervals_are_ordered_and_reach_the_coverage() -> None:
    p = result().grade_predictions
    assert (p["p10"] <= p["p50"]).all()
    assert (p["p50"] <= p["p90"]).all()
    assert p["true"].between(p["p10"], p["p90"]).mean() == pytest.approx(0.8, abs=0.06)
    assert (p["p10"] > 0).all()


def test_the_final_range_and_the_bias_of_each_domain_come_from_unseen_blocks() -> None:
    table = result().grade_intervals.set_index("domain")
    assert table["bias"].to_dict()["TOTAL"] == pytest.approx(
        _metric("geochem", "block", "bias", "TODOS")  # media de los repartos
    )
    case = _grade(swapped(), _folds(1))
    one, p = case.intervals.set_index("domain"), case.predictions
    for domain in ("BX", "MB", "SK"):
        here = p[p["domain"] == domain]
        bias = here["estimate"].mean() / here["true"].mean() - 1
        assert one["bias"].to_dict()[domain] == pytest.approx(bias)
    assert np.isfinite(table["widening"].astype(float)).all()
    assert table["widening"].nunique() == 4


def test_the_widening_covers_what_was_promised_and_the_bias_is_also_given_without_the_cap() -> None:
    rng = np.random.default_rng(0)
    data = pd.DataFrame({"domain": ["A"] * 400 + ["B"] * 400})
    true = rng.normal(2, 1, 800)
    raw = (true + rng.normal(-0.2, 0.5, 800), true + rng.normal(0.2, 0.5, 800))
    fixed = (raw[0] - 5, raw[1] + 5)
    estimate = 10 ** (true - 0.1)
    out = _intervals(data, raw, fixed, true, 2 * 10**true, [estimate], config().grade)
    out = out.set_index("domain")
    for name in ("A", "B"):
        here = (data["domain"] == name).to_numpy()
        extra = float(out["widening"].to_dict()[name])
        inside = (true >= raw[0] - extra) & (true <= raw[1] + extra)
        assert inside[here].mean() == pytest.approx(0.8, abs=0.01)
        assert float(out["bias"].to_dict()[name]) == pytest.approx(10**-0.1 - 1)
        assert float(out["bias_uncapped"].to_dict()[name]) == pytest.approx(10**-0.1 / 2 - 1)


def test_the_public_report_does_not_name_any_drillhole() -> None:
    full = build_ml_report(result(), config(), 500.0)
    public = build_ml_report(result(), config(), 500.0, with_holes=False)
    holes = set(ml_composites()["hole_id"])
    assert any(h in full for h in holes)
    assert not any(h in public for h in holes)
    assert "Son 1 tramos" in public
    assert "reports/ml.md" in public


def test_a_domain_with_few_composites_borrows_the_range_of_the_rest() -> None:
    grade = config().grade.model_copy(update={"min_calibration": 10_000})
    c = config().model_copy(update={"grade": grade})
    data = swapped()
    case = run_grade_case(data, ml_intervals(data), [_folds(1)], {}, c, SEARCH, 500.0, 1)
    assert case.intervals["widening"].nunique() == 1


def test_shap_ranks_arsenic_first() -> None:
    shap = result().grade_shap
    importance = shap.groupby("feature")["contribution"].apply(lambda s: s.abs().mean())
    assert importance.idxmax() == "as_ppm_cap"
    assert shap["sample"].nunique() == 50


def test_domains_are_recognised_and_the_swap_is_reported() -> None:
    m = result().domain_metrics.set_index("scheme")
    assert float(m["balanced_accuracy"]["block"]) > 0.9
    review = result().domain_review
    assert len(review) == 1
    row = review.iloc[0]
    assert (row["hole_id"], row["logged"], row["predicted"]) == ("H05A", "MB", "SK")
    assert row["depth_to"] - row["depth_from"] == 20.0


def test_holes_with_only_gold_are_not_reported_as_mislogged() -> None:
    """Sin Ag, As, Cu ni Zn no hay geoquímica que contradiga el logueo."""
    data = swapped()
    fold = cv_folds(spatial_groups(data, config().cv), config().cv, 1)
    assert "H05A" in set(run_domain_case(data, fold, config(), 1).review["hole_id"])
    data.loc[data["hole_id"] == "H05A", list(config().grade.elements)] = np.nan
    assert "H05A" not in set(run_domain_case(data, fold, config(), 1).review["hole_id"])


def test_the_scarcest_domain_is_named_with_the_average_without_it() -> None:
    confusion = pd.DataFrame(
        {
            "logged": ["A", "A", "B", "B", "C", "C"],
            "predicted": ["A", "B", "A", "B", "A", "C"],
            "n": [80, 20, 40, 60, 5, 0],
            "share": [0.8, 0.2, 0.4, 0.6, 1.0, 0.0],
        }
    )
    note = scarce_domain_note(confusion)
    assert "C es el dominio con menos datos (5 compósitos)" in note
    assert "acierta el 0 %" in note
    assert "Sin él, el promedio por dominio es 70 %" in note
    assert scarce_domain_note(confusion[confusion["logged"] == "A"]) == ""
    assert scarce_domain_note(result().domain_confusion) in build_ml_report(
        result(), config(), 500.0
    )


def test_confusion_counts_every_composite() -> None:
    assert result().domain_confusion["n"].sum() == len(ml_composites())


def test_anomalies_are_the_share_to_review() -> None:
    anomalies = result().anomalies
    assert len(anomalies) == round(0.02 * 2 * len(ml_composites()))
    assert anomalies["score"].is_monotonic_decreasing
    assert anomalies["element"].isin(config().anomaly.elements).all()


def test_the_result_is_reproducible() -> None:
    data = swapped()
    again = build_ml(data, ml_intervals(data), models(), config(), SEARCH, 500.0, 1)
    for one, two in zip(result_frames(result()), result_frames(again), strict=True):
        pd.testing.assert_frame_equal(one, two)


def test_too_few_groups_leave_empty_tables() -> None:
    data = ml_composites(pads=1)
    out = build_ml(data, ml_intervals(data), models(), config(), SEARCH, 500.0, 1)
    assert all(frame.empty and len(frame.columns) for frame in result_frames(out)[:-2])
    assert "No hay suficientes" in build_ml_report(out, config(), 500.0)


def test_report_puts_the_spatial_figure_next_to_the_random_one() -> None:
    text = build_ml_report(result(), config(), 500.0)
    assert "no es un reporte conforme" in text
    for part in ("Al azar", "Bloque", "Kriging", "As", "H05A"):
        assert part in text
    assert "nan" not in text
    assert "franja de 400 m" in text
    assert "bloques al azar" in text
    assert "Sin los 3 bloques con más metal" in text
    assert "El sesgo del ML con geoquímica es" in text


def test_report_names_the_domains_without_kriging() -> None:
    data = swapped()
    some = {d: m for d, m in models().items() if d != "SK"}
    out = build_ml(data, ml_intervals(data), some, config(), SEARCH, 500.0, 1)
    assert "Sin variograma" in build_ml_report(out, config(), 500.0)
    none = build_ml(data, ml_intervals(data), {}, config(), SEARCH, 500.0, 1)
    assert "que el kriging no alcanza" not in build_ml_report(none, config(), 500.0)
    assert "Sin variograma" not in build_ml_report(result(), config(), 500.0)


@pytest.mark.parametrize(
    ("near", "far", "gone"), [(0.1, 0.0, True), (0.1, 0.05, False), (0.01, 0.0, False)]
)
def test_report_says_when_the_gain_from_position_disappears_far_away(
    near: float, far: float, gone: bool
) -> None:
    metrics = result().grade_metrics.copy()
    metrics["r2"] = 0.5
    position = metrics["model"] == "geochem_position"
    metrics.loc[position, "r2"] = 0.5 + far
    metrics.loc[position & (metrics["scheme"] == "random"), "r2"] = 0.5 + near
    changed = dataclasses.replace(result(), grade_metrics=metrics)
    assert ("desaparece" in build_ml_report(changed, config(), 500.0)) == gone


def test_main_writes_tables_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    shutil.copytree(ROOT / "configs", tmp_path / "configs")
    (tmp_path / "pyproject.toml").touch()
    assert main(["--root", str(tmp_path)]) == 1
    assert "make composites" in capsys.readouterr().err
    text = (tmp_path / "configs" / "ml.yaml").read_text(encoding="utf-8")
    text = text.replace("trees: 300", "trees: 40").replace("folds: 10", "folds: 3")
    text = text.replace("repeats: 5", "repeats: 1").replace("rate: 0.05", "rate: 0.2")
    text = text.replace("min_leaf_samples: 50", "min_leaf_samples: 10")
    (tmp_path / "configs" / "ml.yaml").write_text(text, encoding="utf-8")
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    data = ml_composites(pads=6)
    wrong = (data["hole_id"] == "H00A") & data["depth_from"].between(20, 38)
    skarn = data[(data["hole_id"] == "H00B") & (data["domain"] == "SK")]
    columns = ["cu_ppm_cap", "zn_ppm_cap", "as_ppm_cap", "au_ppb_cap"]
    data.loc[wrong, columns] = skarn[columns].to_numpy()
    data.to_parquet(gold / "composites_2m.parquet")
    ml_intervals(data).to_parquet(gold / "intervals_merged.parquet")
    pd.DataFrame({"domain": [], "variable": [], "model_json": []}).to_parquet(
        gold / "variogram_models.parquet"
    )
    assert main(["--root", str(tmp_path)]) == 0
    assert all((gold / f"{name}.parquet").is_file() for name in TABLES)
    metrics = pd.read_parquet(gold / "ml_grade_metrics.parquet")
    assert "kriging" not in set(metrics["model"])  # sin variogramas no hay con qué comparar
    assert np.isfinite(metrics["rmse"]).all()
    here = load_ml_config(tmp_path / "configs" / "ml.yaml")
    seed = load_project_config(tmp_path / "configs" / "project.yaml").seed
    direct = build_ml(data, ml_intervals(data), {}, here, SEARCH, 500.0, seed)
    pd.testing.assert_frame_equal(metrics, direct.grade_metrics)
    review = pd.read_parquet(gold / "ml_domain_review.parquet")
    assert "H00A" in set(review["hole_id"])
    assert (tmp_path / "reports" / "ml.md").is_file()


def test_report_without_runs_to_review() -> None:
    base = result()
    clean = dataclasses.replace(base, domain_review=base.domain_review.iloc[0:0])
    text = build_ml_report(clean, config(), 500.0)
    assert "No hay tramos que cumplan" in text
