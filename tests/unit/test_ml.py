"""Tests de las piezas de ML: variables, grupos espaciales, métricas y detección de anomalías."""

import numpy as np
import pandas as pd
import pytest

from minetwin.config import AnomalyConfig, BoostingConfig, CrossValidationConfig, DomainModelConfig
from minetwin.ml.anomalies import (
    ERROR_KINDS,
    combined_score,
    detection_table,
    find_anomalies,
    inject_errors,
    isolation_scores,
    largest_deviation,
    local_deviation,
    unique_assays,
)
from minetwin.ml.boosting import (
    balance_factor,
    class_predictor,
    contributions,
    fit_mean,
    mean_predictor,
)
from minetwin.ml.domains import review_runs
from minetwin.ml.evaluate import (
    classification_metrics,
    conformal_widening,
    ratio_interval,
    regression_metrics,
    stratum_factors,
)
from minetwin.ml.features import grade_features, log_elements, rock_at_midpoint
from minetwin.ml.spatial_cv import (
    SCHEMES,
    buffered_training,
    cv_folds,
    distance_to_training,
    out_of_fold,
    spatial_groups,
    thinned_training,
)
from tests.fixtures.ml_data import ml_composites, ml_intervals

CV = CrossValidationConfig(folds=5, repeats=2, pad_m=15.0, block_m=700.0)
FLOOR = 1e-3
BOOSTING = BoostingConfig(
    trees=40,
    learning_rate=0.2,
    leaves=15,
    min_leaf_samples=10,
    row_fraction=0.8,
    column_fraction=1.0,
    threads=1,
    workers=2,
)


def test_log_elements_handles_zero_and_missing() -> None:
    table = log_elements(pd.DataFrame({"a": [100.0, 0.0, np.nan]}), ["a"], FLOOR)
    assert table["a"].iloc[0] == 2.0
    assert np.isfinite(table["a"].iloc[1])
    assert np.isnan(table["a"].iloc[2])


def test_rock_at_midpoint_uses_the_interval_that_contains_it() -> None:
    composites = pd.DataFrame(
        {"hole_id": ["A", "A", "A", "B"], "depth_from": [0, 2, 8, 0], "depth_to": [2, 4, 10, 2]}
    )
    intervals = pd.DataFrame(
        {
            "hole_id": ["A", "A"],
            "depth_from": [0.0, 2.5],
            "depth_to": [2.5, 5.0],
            "rock_type": ["MRWH", "SKN"],
        }
    )
    rock = rock_at_midpoint(composites, intervals)
    assert rock.tolist()[:2] == ["MRWH", "SKN"]
    assert rock.isna().tolist() == [False, False, True, True]  # sin intervalo, y otro sondaje


def test_grade_features_never_include_gold_or_position() -> None:
    data = ml_composites(pads=2)
    features = grade_features(data, ml_intervals(data), ["as_ppm_cap", "cu_ppm_cap"], FLOOR)
    assert list(features.columns) == ["as_ppm_cap", "cu_ppm_cap", "rock_type", "domain"]
    assert features["rock_type"].dtype == "category"
    assert features.index.equals(data.index)


def test_spatial_groups_are_nested_and_keep_holes_whole() -> None:
    data = ml_composites()
    groups = pd.DataFrame(spatial_groups(data, CV))
    assert groups.nunique().to_dict() == {"hole": 24, "pad": 12, "block": 5}
    for inner, outer in (("hole", "pad"), ("pad", "block")):
        assert (groups.groupby(inner)[outer].nunique() == 1).all()


def test_folds_never_split_a_group_except_the_random_one() -> None:
    data = ml_composites()
    groups = spatial_groups(data, CV)
    folds = cv_folds(groups, CV, seed=1)
    assert tuple(folds) == SCHEMES
    for scheme, names in groups.items():
        assert (pd.Series(folds[scheme]).groupby(names).nunique() == 1).all()
    assert (pd.Series(folds["random"]).groupby(groups["hole"]).nunique() > 1).any()
    assert all(set(f) == set(range(5)) for f in folds.values())


def test_folds_shrink_to_the_available_groups_and_need_two() -> None:
    few = spatial_groups(ml_composites(pads=4), CV)
    assert set(cv_folds(few, CV, seed=1)["block"]) == {0, 1}
    with pytest.raises(ValueError, match="bloque"):
        cv_folds(spatial_groups(ml_composites(pads=2), CV), CV, seed=1)


def test_out_of_fold_predicts_without_seeing_the_group() -> None:
    x = pd.DataFrame({"a": np.arange(6.0)})
    y = np.array([0.0, 0.0, 10.0, 10.0, 20.0, 20.0])
    folds = np.array([0, 0, 1, 1, 2, 2])
    seen = out_of_fold(lambda _, t, new: np.full(len(new), t.mean()), x, y, folds)
    assert seen.tolist() == [15.0, 15.0, 10.0, 10.0, 5.0, 5.0]


def _line() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cuatro sondajes de dos muestras; el segundo empieza a 30 m de la prueba y se aleja."""
    x = np.array([0.0, 0.0, 30.0, 90.0, 80.0, 80.0, 500.0, 500.0])
    points = np.column_stack([x, np.zeros(8), np.zeros(8)])
    holes = np.repeat(np.array(["A", "B", "C", "D"]), 2)
    return points, holes, np.array([0, 0, 1, 1, 1, 1, 1, 1])


def test_the_buffer_drops_whole_holes_near_the_test() -> None:
    points, holes, folds = _line()
    none = buffered_training(points, holes, folds, 0.0)
    assert np.array_equal(none[0], folds != 0)
    near = buffered_training(points, holes, folds, 50.0)
    assert np.unique(holes[near[0]]).tolist() == ["C", "D"]  # B sale entero
    assert not near[1].any()  # el único dato para predecir B, C y D queda en la franja
    wide = buffered_training(points, holes, folds, 100.0)
    assert distance_to_training(points, folds, wide)[0] == 500.0
    assert np.isinf(distance_to_training(points, folds, wide)[2:]).all()


def test_the_control_drops_as_much_data_wherever_it_is() -> None:
    data = ml_composites()
    points = data[["x_mid", "y_mid", "z_mid"]].to_numpy()
    holes = data["hole_id"].to_numpy(dtype=str)
    folds = cv_folds(spatial_groups(data, CV), CV, seed=1)["block"]
    kept = buffered_training(points, holes, folds, 350.0)
    control = thinned_training(holes, folds, kept, np.random.default_rng(0))
    assert set(control) == set(kept)
    for fold, rows in control.items():
        assert not (rows & (folds == fold)).any()
        assert rows.sum() == kept[fold].sum()  # sondajes del mismo largo
        assert (pd.Series(rows).groupby(holes).nunique() == 1).all()
    assert any((control[f] != kept[f]).any() for f in kept)


def test_the_control_keeps_something_when_no_group_fits() -> None:
    groups = np.array(["A"] * 5 + ["B"] * 3 + ["C"] * 2)
    folds = np.array([0] * 5 + [1] * 5)
    one = {0: np.arange(10) == 9}
    kept = thinned_training(groups, folds, one, np.random.default_rng(0))[0]
    assert np.unique(groups[kept]).tolist() == ["C"]  # el más chico, aunque se pase


def test_out_of_fold_uses_only_the_training_it_is_given() -> None:
    x = pd.DataFrame({"a": np.arange(6.0)})
    y = np.array([0.0, 0.0, 10.0, 10.0, 20.0, 20.0])
    folds = np.array([0, 0, 1, 1, 2, 2])
    training = {0: y == 20, 1: y == 0, 2: np.zeros(6, dtype=bool)}
    seen = out_of_fold(
        lambda _, t, new: np.full(len(new), t.mean()), x, y, folds, training=training
    )
    assert seen[:4].tolist() == [20.0, 20.0, 0.0, 0.0]
    assert np.isnan(seen[4:]).all()  # sin datos no hay predicción


def test_ratio_interval_is_reflected_and_widens_with_uneven_groups() -> None:
    groups = np.repeat(np.arange(20), 10)
    below = np.ones(200)
    even = ratio_interval(np.full(200, 0.9), below, groups, 300, 8, 0)
    assert even == pytest.approx((0.9, 0.9))
    uneven = np.where(groups == 0, 11.0, 1.0)  # un grupo rico: la razón sube mucho si se repite
    low, high = ratio_interval(uneven, below, groups, 2000, 8, 0)
    seen = uneven.mean()
    draws = np.random.default_rng(1).integers(0, 20, (4000, 20))
    direct = 1 + 10 * (draws == 0).mean(axis=1)
    assert low == pytest.approx(seen**2 / np.quantile(direct, 0.95), rel=0.05)
    assert high == pytest.approx(seen**2 / np.quantile(direct, 0.05), rel=0.05)
    assert np.isnan(ratio_interval(uneven, below, groups % 7, 300, 8, 0)).all()


def test_stratum_factors_remove_the_bias_without_looking_at_the_own_fold() -> None:
    folds, strata = np.repeat(np.arange(4), 100), np.array(["A", "B"] * 200)
    true = np.random.default_rng(0).gamma(2.0, size=400)
    estimate = true * np.where(strata == "A", 0.5, 2.0)
    factor = stratum_factors(true, estimate, folds, strata, 30)
    np.testing.assert_allclose(factor * estimate, true)
    changed = np.where(folds == 0, 1000.0, true)
    again = stratum_factors(changed, estimate, folds, strata, 30)
    assert np.array_equal(factor[folds == 0], again[folds == 0])
    rare = np.where(np.arange(400) < 10, "C", strata)
    general = true[folds != 0].sum() / estimate[folds != 0].sum()
    assert stratum_factors(true, estimate, folds, rare, 30)[0] == pytest.approx(general)


def test_regression_metrics() -> None:
    true = np.array([1.0, 2.0, 3.0, 4.0])
    perfect = regression_metrics(true, true, cutoff=2.5)
    assert perfect == {"n": 4, "bias": 0, "rmse": 0, "r2": 1, "spearman": 1, "auc": 1}
    mean = regression_metrics(true, np.full(4, 2.5), cutoff=9.0)
    assert mean["r2"] == 0
    assert np.isnan(mean["auc"])  # ninguna muestra sobre el corte
    assert np.isnan(mean["spearman"])
    assert np.isnan(regression_metrics(true[:1], true[:1], 2.5)["r2"])


def test_classification_metrics_weigh_every_class_the_same() -> None:
    true = np.array(["A"] * 8 + ["B"] * 2)
    always_a = classification_metrics(true, np.array(["A"] * 10))
    assert always_a["accuracy"] == 0.8
    assert always_a["balanced_accuracy"] == 0.5
    assert always_a["macro_f1"] == pytest.approx((8 / 9) / 2)


def test_conformal_widening_reaches_the_coverage_in_every_stratum() -> None:
    rng = np.random.default_rng(0)
    strata = np.array(["A", "B"] * 2500)
    true = rng.normal(size=5000) * np.where(strata == "A", 1.0, 3.0)
    low, high = np.full(5000, -0.5), np.full(5000, 0.5)
    folds = np.arange(5000) // 1000
    extra = conformal_widening(true, low, high, folds, strata, 0.8, 30)
    inside = (true >= low - extra) & (true <= high + extra)
    for name in ("A", "B"):
        assert inside[strata == name].mean() == pytest.approx(0.8, abs=0.03)


def test_conformal_widening_never_uses_its_own_fold() -> None:
    true = np.random.default_rng(0).normal(size=500)
    low, high = np.full(500, -0.5), np.full(500, 0.5)
    folds, strata = np.arange(500) % 5, np.array(["A"] * 500)
    one = conformal_widening(true, low, high, folds, strata, 0.8, 30)
    changed = np.where(folds == 0, 1000.0, true)
    two = conformal_widening(changed, low, high, folds, strata, 0.8, 30)
    assert np.array_equal(one[folds == 0], two[folds == 0])


def test_conformal_widening_of_a_rare_stratum_uses_all_the_others() -> None:
    true = np.random.default_rng(0).normal(size=500)
    low, high = np.full(500, -0.5), np.full(500, 0.5)
    folds, strata = np.arange(500) % 5, np.array(["A"] * 499 + ["B"])
    extra = conformal_widening(true, low, high, folds, strata, 0.8, 30)
    assert np.isfinite(extra).all()


def _assays() -> pd.DataFrame:
    return ml_intervals(ml_composites())


ELEMENTS = ("au_ppb", "ag_ppm", "as_ppm", "cu_ppm", "zn_ppm")
ANOMALY = AnomalyConfig(
    elements=ELEMENTS,
    neighbors=2,
    trees=50,
    samples_per_tree=256,
    review_share=0.02,
    injected_share=0.01,
    repeats=2,
    min_scale=0.15,
)


def test_local_deviation_compares_with_neighbours_of_the_same_hole() -> None:
    logs = pd.DataFrame({"a": [1.0, 1.0, 1.0, 4.0, 1.0, 1.0, 1.0, 9.0, 9.0]})
    holes = pd.Series(["A"] * 7 + ["B", "B"])
    out = local_deviation(logs, holes, neighbors=2)["a"].tolist()
    assert out == [0.0, 0.0, 0.0, 3.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def test_local_deviation_is_zero_without_data_to_compare() -> None:
    logs = pd.DataFrame({"a": [1.0, np.nan, 5.0]})
    holes = pd.Series(["A", "B", "B"])
    assert local_deviation(logs, holes, neighbors=1)["a"].tolist() == [0.0, 0.0, 0.0]


@pytest.mark.parametrize("kind", ERROR_KINDS)
def test_injected_errors_change_only_the_chosen_rows(kind: str) -> None:
    logs = log_elements(_assays(), ELEMENTS, FLOOR)
    rows = np.array([3, 100, 700])
    out = inject_errors(logs, kind, rows, np.random.default_rng(0))
    changed = (out != logs).any(axis=1).to_numpy()
    assert set(np.flatnonzero(changed)) == set(rows)


def test_detection_finds_a_unit_error() -> None:
    table = detection_table(_assays(), ANOMALY, FLOOR, seed=1)
    assert set(table["error"]) == set(ERROR_KINDS)
    unit = table[table["error"] == "gold_units"].set_index("method")
    assert float(unit["recall"]["largest_deviation"]) > 0.9
    assert float(unit["auc"]["isolation_forest"]) > 0.9
    assert float(unit["recall"]["combined"]) > 0.6
    assert table["recall"].between(0, 1).all()


def test_largest_deviation_names_the_element() -> None:
    deviation = pd.DataFrame({"au_ppb": [0.1, 0.0, -2.0], "as_ppm": [0.2, -0.1, 0.1]})
    size, element = largest_deviation(deviation, 0.15)
    assert element.tolist()[2] == "au_ppb"
    assert int(np.argmax(size)) == 2


def test_a_change_without_effect_is_not_an_error_to_find() -> None:
    assays = _assays().assign(as_ppm=1.0, cu_ppm=1.0)  # intercambiar As y Cu no cambia nada
    table = detection_table(assays, ANOMALY, FLOOR, seed=1).set_index("error")
    assert table["recall"].loc["arsenic_copper"].isna().all()
    assert table["recall"].loc["gold_units"].notna().all()


def test_combined_score_puts_first_the_top_of_each_list() -> None:
    one, two = np.array([9.0, 5.0, 1.0, 0.0]), np.array([0.0, 1.0, 2.0, 8.0])
    score = combined_score(one, two)
    assert set(np.argsort(-score, kind="stable")[:2]) == {0, 3}
    assert ((score > 0) & (score <= 1)).all()


def test_find_anomalies_starts_with_the_odd_sample_and_its_ratio() -> None:
    assays = _assays()
    around = assays["au_ppb"].iloc[[98, 99, 101, 102]].median()
    assays.loc[100, "au_ppb"] = 5000.0 * around
    table = find_anomalies(assays, ANOMALY, FLOOR, seed=1)
    first = table.iloc[0]
    assert first["sample_id"] == assays["sample_id"].iloc[100]
    assert first["element"] == "au_ppb"
    assert first["times_neighbors"] == pytest.approx(5000.0, rel=0.05)
    assert table["score"].is_monotonic_decreasing


def test_the_review_list_has_the_top_of_both_methods() -> None:
    assays = _assays()
    deviation = local_deviation(log_elements(assays, ELEMENTS, FLOOR), assays["hole_id"], 2)
    forest = isolation_scores(deviation, ANOMALY, 1)
    largest = largest_deviation(deviation, ANOMALY.min_scale)[0]
    listed = set(find_anomalies(assays, ANOMALY, FLOOR, seed=1)["sample_id"])
    for score in (forest, largest):
        assert set(assays["sample_id"].iloc[np.argsort(-score)[:10]]) <= listed


def test_an_assay_split_by_a_contact_counts_once_with_its_whole_length() -> None:
    pieces = pd.DataFrame(
        {
            "hole_id": ["A", "A", "A", "A"],
            "sample_id": ["M1", "M1", "M2", None],
            "depth_from": [0.0, 0.5, 2.0, 4.0],
            "depth_to": [0.5, 2.0, 4.0, 5.0],
            "domain": ["Marble", "Skarn", "Skarn", "Skarn"],
        }
    )
    assays = unique_assays(pieces)
    assert assays["sample_id"].tolist() == ["M1", "M2"]
    assert (assays["depth_from"].iloc[0], assays["depth_to"].iloc[0]) == (0.0, 2.0)
    assert assays["domain"].iloc[0] == "Skarn"  # el trozo más largo


def test_distance_to_training_ignores_the_own_fold() -> None:
    points = np.array([[0.0, 0, 0], [1.0, 0, 0], [10.0, 0, 0]])
    assert distance_to_training(points, np.array([0, 0, 1])).tolist() == [10.0, 9.0, 9.0]


def test_contributions_add_up_to_the_logarithm_of_the_prediction() -> None:
    rng = np.random.default_rng(0)
    x = pd.DataFrame({"a": rng.normal(size=400), "b": rng.normal(size=400)})
    model = fit_mean(x, np.exp(x["a"].to_numpy()) + 0.1, BOOSTING, seed=1)
    rest = np.log(np.asarray(model.predict(x), dtype=np.float64)) - contributions(model, x).sum(
        axis=1
    )
    np.testing.assert_allclose(rest, rest.iloc[0], atol=1e-6)
    assert contributions(model, x)["a"].min() < 0 < contributions(model, x)["a"].max()


def test_the_mean_model_keeps_the_mean_of_its_training() -> None:
    data = ml_composites()
    x = grade_features(data, ml_intervals(data), ["as_ppm_cap"], FLOOR)
    # Ruido asimétrico: con objetivo gamma, la suma de lo predicho no iguala a la de lo real.
    y = data["au_ppb_cap"].to_numpy() * np.random.default_rng(0).lognormal(0, 1.5, len(data))
    model = fit_mean(x, y, BOOSTING, 1)
    raw = np.asarray(model.predict(x))
    factor = balance_factor(model, x, y)
    assert abs(raw.sum() / y.sum() - 1) > 0.005
    assert factor == pytest.approx(y.sum() / raw.sum())
    np.testing.assert_allclose(mean_predictor(BOOSTING, 1)(x, y, x), factor * raw)


def test_a_rare_class_weighs_as_much_as_the_common_one() -> None:
    rng = np.random.default_rng(0)
    y = np.array(["A"] * 950 + ["B"] * 50)
    x = pd.DataFrame({"a": rng.normal(size=1000) + 1.0 * (y == "B")})
    p = class_predictor(np.array(["A", "B"]), BOOSTING, 1)(x, y, x)
    assert p[y == "B", 1].mean() > 0.5


def test_an_unseen_class_has_no_probability() -> None:
    x = pd.DataFrame({"a": np.arange(60.0)})
    classes = np.array(["A", "B", "C"])
    y = np.array(["A", "B"] * 30)
    two = class_predictor(classes, BOOSTING, 1)(x, y, x)
    assert np.isnan(two[:, 2]).all()
    np.testing.assert_allclose(two[:, :2].sum(axis=1), 1.0)
    one = class_predictor(classes, BOOSTING, 1)(x, np.array(["B"] * 60), x)
    assert (one[:, 1] == 1).all()
    assert np.isnan(one[:, [0, 2]]).all()


RULE = DomainModelConfig(max_logged_probability=0.1, min_other_probability=0.7, min_run_m=10.0)


def _runs(depth_from: list[float], own: float, measured: bool = True) -> pd.DataFrame:
    data = pd.DataFrame({"hole_id": "A", "depth_from": depth_from, "domain": "MB"})
    data["depth_to"] = data["depth_from"] + 2.0
    probability = np.tile([1.0 if np.isnan(own) else 1.0 - own, own], (len(data), 1))
    return review_runs(
        data, np.array(["BX", "MB"]), probability, RULE, np.full(len(data), measured)
    )


def test_review_runs_do_not_cross_a_gap() -> None:
    assert _runs([0, 2, 4, 6, 8], 0.02)["length_m"].tolist() == [10.0]
    assert _runs([0, 2, 4, 20, 22], 0.02).empty  # 6 m y 4 m, separados


def test_a_domain_the_model_never_saw_is_not_reported() -> None:
    assert _runs([0, 2, 4, 6, 8], float("nan")).empty


def test_a_run_without_geochemistry_is_not_reported() -> None:
    assert _runs([0, 2, 4, 6, 8], 0.02, measured=False).empty
