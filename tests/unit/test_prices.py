"""Pruebas de la lectura del Pink Sheet del Banco Mundial y del resumen de precios."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from openpyxl import Workbook

from minetwin.economics.prices import PRICE_SUMMARY_COLUMNS, price_summary, read_pink_sheet
from minetwin.schemas.gold import GOLD_PRICE_MONTHLY


def _months(start: str, end: str) -> list[str]:
    return [f"{p.year}M{p.month:02d}" for p in pd.period_range(start, end, freq="M")]


def _pink_sheet(tmp_path: Path, *, with_gold: bool = True, silver: str = "Silver") -> Path:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Monthly Prices"
    ws.append(["World Bank Commodity Price Data (The Pink Sheet)"])
    ws.append(["monthly prices in nominal US dollars"])
    ws.append(["(monthly series are available only in nominal US dollar terms)"])
    ws.append(["Updated on December 02, 2026"])
    ws.append([None, "Crude oil, average", "Gold" if with_gold else "Platinum", silver])
    ws.append([None, "($/bbl)", "($/troy oz)", "($/troy oz)"])
    months = _months("2015-01", "2026-11")
    for i, month in enumerate(months):
        last = i == len(months) - 1
        gold: object = 200.0 if last else 100.0
        if month == "2015M02":
            gold = "…"
        ws.append([month, 50.0, gold, 20.0 if last else 10.0])
    wb.create_sheet("Monthly Indices")
    path = tmp_path / "pink.xlsx"
    wb.save(path)
    return path


def test_reads_gold_and_silver_by_header(tmp_path: Path) -> None:
    prices = read_pink_sheet(_pink_sheet(tmp_path))
    assert list(prices.columns) == ["month", "gold_usd_oz", "silver_usd_oz"]
    assert len(prices) == len(_months("2015-01", "2026-11"))
    assert prices["gold_usd_oz"].iloc[-1] == 200.0
    assert prices["silver_usd_oz"].iloc[0] == 10.0


def test_ellipsis_becomes_nan(tmp_path: Path) -> None:
    prices = read_pink_sheet(_pink_sheet(tmp_path))
    february = prices[prices["month"] == pd.Timestamp("2015-02-01")]
    assert np.isnan(february["gold_usd_oz"].to_numpy()).all()
    assert len(february) == 1


def test_month_parsed_first_day(tmp_path: Path) -> None:
    prices = read_pink_sheet(_pink_sheet(tmp_path))
    assert prices["month"].iloc[0] == pd.Timestamp("2015-01-01")
    assert prices["month"].is_monotonic_increasing


def test_missing_gold_column_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Gold"):
        read_pink_sheet(_pink_sheet(tmp_path, with_gold=False))


def test_missing_silver_column_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Silver"):
        read_pink_sheet(_pink_sheet(tmp_path, silver="Platinum"))


def test_schema_validates(tmp_path: Path) -> None:
    GOLD_PRICE_MONTHLY.validate(read_pink_sheet(_pink_sheet(tmp_path)))


def test_price_summary_windows(tmp_path: Path) -> None:
    summary = price_summary(read_pink_sheet(_pink_sheet(tmp_path)), [1, 5])
    assert tuple(summary.columns) == PRICE_SUMMARY_COLUMNS
    gold = summary[summary["metal"] == "gold"].set_index("statistic")
    assert gold.loc["last", "value_usd_oz"] == 200.0
    assert gold.loc["mean_1y", "value_usd_oz"] == pytest.approx((11 * 100 + 200) / 12)
    assert gold.loc["mean_1y", "start"] == pd.Timestamp("2025-12-01")
    assert gold.loc["mean_1y", "end"] == pd.Timestamp("2026-11-01")
    assert gold.loc["mean_5y", "value_usd_oz"] == pytest.approx((59 * 100 + 200) / 60)
    silver = summary[summary["metal"] == "silver"].set_index("statistic")
    assert silver.loc["last", "value_usd_oz"] == 20.0


def test_price_summary_ignores_trailing_missing_month(tmp_path: Path) -> None:
    prices = read_pink_sheet(_pink_sheet(tmp_path))
    extra = pd.DataFrame(
        {"month": [pd.Timestamp("2026-12-01")], "gold_usd_oz": [np.nan], "silver_usd_oz": [np.nan]}
    )
    summary = price_summary(pd.concat([prices, extra], ignore_index=True), [1])
    gold = summary[summary["metal"] == "gold"].set_index("statistic")
    assert gold.loc["last", "end"] == pd.Timestamp("2026-11-01")
    assert gold.loc["last", "value_usd_oz"] == 200.0
