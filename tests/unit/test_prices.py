"""Pruebas de la lectura de precios (Pink Sheet y Cochilco), su resumen y su contraste."""

from datetime import date
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from openpyxl import Workbook

from minetwin.economics.prices import (
    CROSSCHECK_COLUMNS,
    PRICE_SUMMARY_COLUMNS,
    crosscheck_prices,
    crosscheck_summary,
    months_behind,
    price_summary,
    read_cochilco,
    read_pink_sheet,
    series_changes,
)
from minetwin.schemas.gold import GOLD_PRICE_MONTHLY
from tests.fixtures.public_sources import cochilco_sheet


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


def test_price_summary_rejects_a_metal_without_prices(tmp_path: Path) -> None:
    prices = read_pink_sheet(_pink_sheet(tmp_path)).assign(silver_usd_oz=np.nan)
    with pytest.raises(ValueError, match="silver"):
        price_summary(prices, [1])


def test_price_summary_rejects_an_incomplete_window(tmp_path: Path) -> None:
    prices = read_pink_sheet(_pink_sheet(tmp_path))
    with pytest.raises(ValueError, match="20 años"):
        price_summary(prices, [1, 20])  # la serie parte en 2015
    prices.loc[len(prices) - 6, "gold_usd_oz"] = np.nan
    with pytest.raises(ValueError, match="1 años"):
        price_summary(prices, [1])


def test_reads_cochilco_months_and_prices() -> None:
    series = read_cochilco(BytesIO(cochilco_sheet(1900.5, ("2023-11", "2024-02"))))
    assert list(series.columns) == ["month", "value_usd_oz"]
    assert series["month"].tolist() == list(pd.date_range("2023-11-01", periods=4, freq="MS"))
    assert (series["value_usd_oz"] == 1900.5).all()


def test_cochilco_in_another_unit_is_rejected() -> None:
    with pytest.raises(ValueError, match="tr oz"):
        read_cochilco(BytesIO(cochilco_sheet(1900.5, unit="US$/kg")))


def _series(values: dict[str, float]) -> pd.DataFrame:
    return pd.DataFrame(
        {"month": pd.to_datetime(list(values)), "value_usd_oz": list(values.values())}
    )


def _monthly(values: dict[str, float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "month": pd.to_datetime(list(values)),
            "gold_usd_oz": list(values.values()),
            "silver_usd_oz": [10.0] * len(values),
        }
    )


def test_crosscheck_compares_only_common_months() -> None:
    prices = _monthly({"2024-10-01": 2000.0, "2024-11-01": np.nan, "2024-12-01": 2100.0})
    reference = _series({"2024-09-01": 1.0, "2024-10-01": 1600.0, "2024-11-01": 1.0})
    table = crosscheck_prices(prices, {"gold": reference})
    assert tuple(table.columns) == CROSSCHECK_COLUMNS
    assert len(table) == 1
    row = table.iloc[0]
    assert (row["metal"], row["month"]) == ("gold", pd.Timestamp("2024-10-01"))
    assert row["relative_difference"] == pytest.approx(0.25)


def test_crosscheck_summary_looks_only_at_the_recent_window() -> None:
    prices = _monthly({"1980-12-01": 110.0, "2024-11-01": 99.0, "2024-12-01": 100.5})
    reference = _series({"1980-12-01": 100.0, "2024-11-01": 100.0, "2024-12-01": 100.0})
    table = crosscheck_prices(prices, {"gold": reference})
    recent = crosscheck_summary(table, 20).iloc[0]
    assert recent["months"] == 2
    assert recent["max_difference"] == pytest.approx(0.01)
    assert recent["max_month"] == pd.Timestamp("2024-11-01")
    assert recent["end"] == pd.Timestamp("2024-12-01")
    assert crosscheck_summary(table, 50).iloc[0]["max_difference"] == pytest.approx(0.10)


@pytest.mark.parametrize(
    ("last", "today", "expected"),
    [("2026-11-01", date(2026, 12, 23), 1), ("2026-11-01", date(2027, 1, 1), 2)],
)
def test_months_behind(last: str, today: date, expected: int) -> None:
    assert months_behind(pd.Timestamp(last), today) == expected


def test_series_changes_counts_new_and_revised_months() -> None:
    old = _series({"2024-10-01": 100.0, "2024-11-01": 200.0}).set_index("month")
    new = _series({"2024-10-01": 100.0, "2024-11-01": 201.0, "2024-12-01": 5.0}).set_index("month")
    assert series_changes(old, new) == (1, 1)
    assert series_changes(old, old) == (0, 0)
