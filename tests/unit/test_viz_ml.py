"""Pruebas de las figuras de ML (`minetwin.viz.ml`)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.ml.ml_io import TABLES, result_frames, total_metric
from minetwin.viz.ml import (
    bias_figure,
    buffer_figure,
    confusion_figure,
    dependence_figure,
    detection_figure,
    estimate_figure,
    importance_figure,
    load_ml,
    profile_figure,
    richest_holes,
    scatter_figure,
    scheme_figure,
)
from tests.unit.test_ml_io import result


@pytest.fixture(scope="module")
def gold(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("gold")
    for name, frame in zip(TABLES, result_frames(result()), strict=True):
        frame.to_parquet(folder / f"{name}.parquet")
    return folder


def test_load_ml_requires_tables(gold: Path, tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make ml"):
        load_ml(tmp_path)
    assert set(load_ml(gold)) == set(TABLES)


def test_scheme_figure_draws_each_model_with_its_mean() -> None:
    metrics = result().grade_metrics
    fig = scheme_figure(metrics)
    traces = {t.name: t for t in fig.data}
    r2 = total_metric(metrics, "r2")
    line = traces["ML con geoquímica y roca"]
    assert list(line.x) == ["Al azar", "Sondaje", "Plataforma", "Bloque"]
    np.testing.assert_allclose(np.asarray(line.y), r2.loc["geochem"])
    assert (np.asarray(line.error_y.array) >= 0).all()
    assert (np.asarray(line.error_y.arrayminus) >= 0).all()
    without = metrics[metrics["model"] != "kriging"]
    assert len(scheme_figure(without).data) == len(fig.data) - 1
    assert len({t.line.color for t in fig.data}) == len(fig.data)


def test_buffer_figure_compares_the_gap_with_dropping_data_anywhere() -> None:
    table = result().grade_buffer
    fig = buffer_figure(table)
    traces = {t.name: t for t in fig.data}
    assert set(traces) == {
        "Sin los datos cercanos",
        "Sin otros bloques, al azar",
        "Media del dominio",
    }
    near = table[(table["model"] == "geochem") & (table["domain"] == "TODOS")]
    r2 = near.groupby("buffer_m")["r2"].mean()
    np.testing.assert_allclose(np.asarray(traces["Sin los datos cercanos"].y), r2)
    # El control parte del mismo punto: sin franja no se quita nada.
    assert traces["Sin otros bloques, al azar"].y[0] == pytest.approx(r2.iloc[0])


def test_bias_figure_draws_an_interval_per_domain_and_skips_the_unknown() -> None:
    table = result().grade_bias.copy()
    fig = bias_figure(table)
    assert list(fig.layout.yaxis.ticktext)[-1] == "Total"  # Plotly dibuja la última arriba
    order = table.iloc[::-1]
    for trace, name, low, high in (
        (fig.data[0], "bias", "bias_low", "bias_high"),
        (fig.data[1], "bias_uncapped", "uncapped_low", "uncapped_high"),
    ):
        x = np.asarray(trace.x)
        np.testing.assert_allclose(x, 100 * order[name])
        np.testing.assert_allclose(x + np.asarray(trace.error_x.array), 100 * order[high])
        np.testing.assert_allclose(x - np.asarray(trace.error_x.arrayminus), 100 * order[low])
    table.loc[table["domain"] == "SK", ["bias_low", "bias_high"]] = np.nan
    assert "SK" not in list(bias_figure(table).layout.yaxis.ticktext)


def test_scatter_counts_every_composite_of_the_domain() -> None:
    predictions = result().grade_predictions
    everything = np.asarray(scatter_figure(predictions, None).data[0].customdata)[:, :, 2].sum()
    assert everything == len(predictions)
    marble = np.asarray(scatter_figure(predictions, "MB").data[0].customdata)[:, :, 2].sum()
    assert marble == (predictions["domain"] == "MB").sum()


def test_profile_shows_the_hole_in_order_and_breaks_at_gaps() -> None:
    predictions = result().grade_predictions
    hole = str(predictions["hole_id"].iloc[0])
    data = predictions[predictions["hole_id"] == hole]
    fig = profile_figure(data.drop(index=data.index[3]), hole)
    real = next(t for t in fig.data if t.name == "Au ensayado")
    depth = np.asarray(real.x, dtype=float)
    assert np.isnan(np.asarray(real.y, dtype=float)).sum() == 1
    assert (np.diff(depth[np.isfinite(depth)]) >= 0).all()
    assert np.nanmax(np.asarray(real.y, dtype=float)) < 100  # g/t, no ppb


def test_richest_holes_come_first() -> None:
    table = pd.DataFrame({"hole_id": ["A", "A", "B", "B"], "true": [1.0, 1.0, 5.0, 2.0]})
    assert richest_holes(table) == ["B", "A"]


def test_importance_ranks_arsenic_first() -> None:
    fig = importance_figure(result().grade_shap)
    assert list(fig.data[0].y)[-1] == "As"  # Plotly dibuja la última arriba
    assert min(fig.data[0].x) >= 0


def test_dependence_uses_a_factor_and_only_measured_values() -> None:
    shap = result().grade_shap.copy()
    fig = dependence_figure(shap, "as_ppm_cap")
    assert (np.asarray(fig.data[0].y) > 0).all()
    assert len(fig.data[0].x) == (shap["feature"] == "as_ppm_cap").sum()
    shap.loc[shap["feature"] == "as_ppm_cap", "value"] = np.nan
    assert len(dependence_figure(shap, "as_ppm_cap").data[0].x) == 0


def test_confusion_rows_add_up_to_one() -> None:
    fig = confusion_figure(result().domain_confusion)
    np.testing.assert_allclose(np.asarray(fig.data[0].z).sum(axis=1), 1.0)
    assert list(fig.data[0].x) == list(fig.data[0].y)


def test_detection_compares_both_methods_with_chance() -> None:
    fig = detection_figure(result().anomaly_detection, 0.02)
    assert {t.name for t in fig.data} == {"Isolation Forest", "Mayor diferencia", "Ambos"}
    assert fig.layout.shapes[0].x0 == pytest.approx(0.02)


def test_estimate_figure_places_the_range_the_mean_and_the_cutoff() -> None:
    fig = estimate_figure({"au_gpt": 0.9, "p10_gpt": 0.1, "p50_gpt": 0.5, "p90_gpt": 2.0}, 0.5)
    band, median, mean = fig.data
    assert list(band.x) == [0.1, 2.0]
    assert list(median.x) == [0.5]
    assert list(mean.x) == [0.9]
    assert fig.layout.xaxis.type == "log"
    assert fig.layout.shapes[0].x0 == 0.5
    # En un eje logarítmico Plotly ubica las anotaciones por su log10.
    assert fig.layout.annotations[0].x == pytest.approx(np.log10(0.5))
