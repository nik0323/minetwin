"""Tests del panel ejecutivo: onzas por categoría, oro por año y alertas."""

import dataclasses
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.config import load_economics_config
from minetwin.economics.prices_io import PriceStatus
from minetwin.viz.overview import (
    ounces_by_category,
    ounces_figure,
    price_alerts,
    production_figure,
    project_alerts,
)

ECONOMICS = load_economics_config(Path(__file__).parents[2] / "configs" / "economics.yaml")
GOOD_PRICES = PriceStatus(
    months_behind=1,
    up_to_date=True,
    max_difference=0.01,
    crosscheck_ok=True,
    base_gap=0.0,
    base_ok=True,
)


def _resources(**ounces: float) -> pd.DataFrame:
    """Resumen con las onzas P50 de cada categoría; P10 y P90 quedan a ±10 %."""
    known = {"Medido": 0.0, "Indicado": 0.0, "Inferido": 0.0, "Sin clasificar": 0.0} | {
        name.replace("_", " "): value for name, value in ounces.items()
    }
    groups = known | {
        "Clasificado": known["Medido"] + known["Indicado"] + known["Inferido"],
    }
    rows = [
        {
            "domain": domain,
            "category": category,
            "cutoff_gpt": cutoff,
            "tonnes_mean": value * scale,
            "ounces_p10": 0.9 * value * scale,
            "ounces_p50": value * scale,
            "ounces_p90": 1.1 * value * scale,
        }
        for domain, scale in (("MB", 0.5), ("TOTAL", 1.0))
        for cutoff in (0.3, 0.5)
        for category, value in groups.items()
    ]
    return pd.DataFrame(rows)


def _years() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "scenario": ["sgs"] * 4 + ["ok"],
            "year": [1, 2, 3, 4, 1],
            "recovered_ounces_p10": [0.0, 80e3, 90e3, 0.0, 1.0],
            "recovered_ounces_p50": [0.0, 100e3, 120e3, 0.0, 1.0],
            "recovered_ounces_p90": [0.0, 130e3, 150e3, 0.0, 1.0],
        }
    )


def test_ounces_by_category_takes_the_total_at_the_nearest_cutoff() -> None:
    table = ounces_by_category(_resources(Inferido=6e6, Sin_clasificar=1e6), 0.52)
    assert table.loc["Inferido", "ounces_p50"] == 6e6
    assert table.loc["Clasificado", "ounces_p90"] == pytest.approx(6.6e6)
    assert set(table["cutoff_gpt"]) == {0.5}


def test_ounces_figure_shows_every_category_even_without_ounces() -> None:
    table = ounces_by_category(_resources(Inferido=6e6, Sin_clasificar=1e6), 0.5)
    fig = ounces_figure(table)
    (bars,) = fig.data
    assert list(bars.y) == ["Medido", "Indicado", "Inferido", "Sin clasificar"]
    assert list(bars.x) == [0.0, 0.0, 6.0, 1.0]  # millones de onzas
    assert list(bars.error_x.array) == pytest.approx([0.0, 0.0, 0.6, 0.1])
    assert [a.text for a in fig.layout.annotations] == ["0", "0", "6.0", "1.0"]


def test_production_figure_covers_only_the_years_with_gold() -> None:
    band, median = production_figure(_years(), "sgs").data
    assert list(median.x) == [2, 3]
    assert list(median.y) == [100.0, 120.0]  # koz
    assert max(band.y) == 150.0
    assert min(band.y) == 80.0


def test_production_keeps_a_year_without_gold_in_the_middle() -> None:
    years = _years().assign(scenario="sgs", year=[1, 2, 3, 4, 5])
    years["recovered_ounces_p50"] = [100e3, 100e3, 0.0, 100e3, 0.0]
    band, median = production_figure(years, "sgs").data
    assert list(median.x) == [1, 2, 3, 4]
    assert np.asarray(median.y)[2] == 0.0
    assert list(band.x) == [1, 2, 3, 4, 4, 3, 2, 1]


def test_no_alerts_when_everything_is_in_range() -> None:
    table = ounces_by_category(_resources(Medido=4e6, Inferido=1e6), 0.5)
    assert project_alerts(table, 1e8) == []
    assert price_alerts(GOOD_PRICES, ECONOMICS, 3000.0, 3000.0) == []


@pytest.mark.parametrize(
    ("ounces", "expected"),
    [
        ({"Inferido": 6e6}, "Todo el recurso"),
        ({"Indicado": 2e6, "Inferido": 6e6}, "75 % del recurso"),
    ],
)
def test_alerts_when_the_resource_is_mostly_inferred(
    ounces: dict[str, float], expected: str
) -> None:
    (alert,) = project_alerts(ounces_by_category(_resources(**ounces), 0.5), 1e8)
    assert expected in alert.title


def test_alerts_when_the_base_case_loses_value() -> None:
    (alert,) = project_alerts(None, -1e8)
    assert "caso base" in alert.title
    assert project_alerts(None, None) == []


def test_no_classified_resource_is_an_alert_of_its_own() -> None:
    (alert,) = project_alerts(ounces_by_category(_resources(Sin_clasificar=1e6), 0.5), None)
    assert "clasificado" in alert.title


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"up_to_date": False, "months_behind": 5}, "5 meses"),
        ({"crosscheck_ok": False}, "no coinciden"),
        ({"base_ok": False, "base_gap": -0.25}, "25 % bajo"),
        ({"base_ok": False, "base_gap": 0.25}, "25 % sobre"),
    ],
)
def test_price_alerts_follow_the_checks(change: dict[str, float], expected: str) -> None:
    status = dataclasses.replace(GOOD_PRICES, **change)  # type: ignore[arg-type]
    (alert,) = price_alerts(status, ECONOMICS, 3000.0, None)
    assert expected in f"{alert.title} {alert.detail}"


def test_alerts_when_the_market_leaves_the_sensitivity_or_the_plan_is_older() -> None:
    (outside,) = price_alerts(GOOD_PRICES, ECONOMICS, 9000.0, 9000.0)
    assert "sobre el caso más alto" in outside.detail
    (older,) = price_alerts(GOOD_PRICES, ECONOMICS, 3000.0, 2900.0)
    assert "make plan" in older.detail
