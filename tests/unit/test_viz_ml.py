"""Pruebas de la figura que se guarda en MLflow (`minetwin.viz.ml`)."""

import numpy as np

from minetwin.ml.ml_io import total_metric
from minetwin.viz.ml import BASALT, LOGSHEET, plotly_template, scheme_figure
from tests.unit.test_ml_io import result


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


def test_the_template_is_dark_and_writes_numbers_as_the_texts() -> None:
    layout = plotly_template().layout
    assert (layout.paper_bgcolor, layout.font.color) == (BASALT, LOGSHEET)
    assert layout.separators == ". "
