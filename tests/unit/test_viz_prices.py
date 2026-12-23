"""Pruebas de las figuras de precios (`minetwin.viz.prices`)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.economics.prices import crosscheck_prices, price_summary
from minetwin.economics.prices_io import TABLES, result_frames
from minetwin.viz.prices import (
    averages_figure,
    crosscheck_figure,
    load_prices,
    price_figure,
    prices_stamp,
)
from tests.fixtures.public_sources import FakeWeb
from tests.unit.test_prices_io import CONFIG
from tests.unit.test_prices_io import result as run


def _prices() -> pd.DataFrame:
    months = pd.date_range("2000-01-01", "2026-11-01", freq="MS")
    gold = np.linspace(300, 4000, len(months))
    return pd.DataFrame({"month": months, "gold_usd_oz": gold, "silver_usd_oz": gold / 80})


def test_load_prices_requires_tables(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make prices"):
        load_prices(tmp_path)
    assert prices_stamp(tmp_path) == 0.0
    out = run(FakeWeb(CONFIG), tmp_path / "external")
    for name, frame in zip(TABLES, result_frames(out), strict=True):
        frame.to_parquet(tmp_path / f"{name}.parquet")
    assert prices_stamp(tmp_path) > 0
    pd.testing.assert_frame_equal(load_prices(tmp_path).prices, out.prices)


def test_price_figure_keeps_the_average_when_zooming() -> None:
    prices = _prices()
    everything = price_figure(prices, 2750.0, 5)
    recent = price_figure(prices, 2750.0, 5, last_years=10)
    assert len(everything.data[0].x) == len(prices)
    assert len(recent.data[0].x) == 120
    # El promedio se calcula con toda la serie, no solo con lo que se muestra.
    average = np.asarray(recent.data[1].y)
    assert np.isfinite(average).all()
    assert average[-1] == pytest.approx(prices["gold_usd_oz"].tail(60).mean())
    assert "2 750" in recent.layout.annotations[0].text


def test_price_figure_leaves_a_gap_in_the_average_when_a_month_is_missing() -> None:
    prices = _prices()
    prices.loc[len(prices) - 24, "gold_usd_oz"] = np.nan
    average = np.asarray(price_figure(prices, 2750.0, 5).data[1].y, dtype=float)
    assert np.isnan(average[-1])


def test_averages_figure_puts_the_last_month_first() -> None:
    summary = price_summary(_prices(), [1, 5])
    fig = averages_figure(summary, 2750.0, (2100.0, 3350.0))
    dots = fig.data[0]
    assert list(dots.y) == ["Último mes", "Promedio de 1 año", "Promedio de 5 años"]
    assert dots.x[0] == pytest.approx(4000)
    band = fig.layout.shapes[0]
    assert (band.x0, band.x1) == (2100.0, 3350.0)


def test_crosscheck_figure_shows_percent_in_the_window() -> None:
    prices = _prices()
    reference = pd.DataFrame(
        {"month": prices["month"], "value_usd_oz": prices["gold_usd_oz"] / 1.01}
    )
    table = crosscheck_prices(prices, {"gold": reference})
    fig = crosscheck_figure(table, 20, 0.02)
    assert len(fig.data[0].x) == 240
    np.testing.assert_allclose(np.asarray(fig.data[0].y, dtype=float), 1.0)
    band = fig.layout.shapes[0]
    assert (band.y0, band.y1) == (-2.0, 2.0)
    # El eje sobrepasa la banda (y cualquier diferencia mayor) para que se vean sus bordes.
    assert fig.layout.yaxis.range[1] > 2.0
    wide = crosscheck_figure(table.assign(relative_difference=-0.05), 20, 0.02)
    assert wide.layout.yaxis.range[0] < -5.0
