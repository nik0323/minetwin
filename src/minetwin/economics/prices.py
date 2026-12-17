"""Precios de metales desde el Pink Sheet del Banco Mundial (tarea 2.5, insumo de la Fase 6).

`read_pink_sheet` lee la hoja *Monthly Prices* de `CMO-Historical-Data-Monthly.xlsx`: precios
mensuales nominales en USD/oz troy. Las columnas se ubican por su encabezado ("Gold", "Silver"),
no por posición, porque el Banco Mundial agrega commodities con el tiempo.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

SHEET: Final = "Monthly Prices"
METALS: Final = {"gold": "Gold", "silver": "Silver"}
PRICE_SUMMARY_COLUMNS: Final = ("metal", "statistic", "value_usd_oz", "start", "end")
_MONTH_PATTERN: Final = r"^\d{4}M\d{2}$"


def _header_row(sheet: pd.DataFrame) -> int:
    for i in range(min(len(sheet), 20)):
        if "Gold" in {str(v).strip() for v in sheet.iloc[i]}:
            return i
    raise ValueError(f"no se encontró la columna 'Gold' en la hoja {SHEET!r}")


def read_pink_sheet(xlsx: Path) -> pd.DataFrame:
    """Serie mensual del oro y la plata.

    Args:
        xlsx: `CMO-Historical-Data-Monthly.xlsx`.

    Returns:
        `month` (primer día del mes), `gold_usd_oz`, `silver_usd_oz` (USD/oz troy nominales; NaN
        si la fuente no trae dato, p. ej. "…"), ordenado por mes.

    Raises:
        ValueError: si la hoja no tiene las columnas "Gold" o "Silver".
    """
    sheet = pd.read_excel(xlsx, sheet_name=SHEET, header=None, dtype=object)
    header = _header_row(sheet)
    labels = [str(v).strip() for v in sheet.iloc[header]]
    months = sheet.iloc[:, 0].astype(str).str.strip()
    data = sheet[months.str.fullmatch(_MONTH_PATTERN)]
    out = pd.DataFrame(
        {
            "month": pd.to_datetime(months[data.index].str.replace("M", "-") + "-01").astype(
                "datetime64[ns]"
            )
        }
    )
    for metal, label in METALS.items():
        if label not in labels:
            raise ValueError(f"no se encontró la columna {label!r} en la hoja {SHEET!r}")
        column = data.iloc[:, labels.index(label)]
        out[f"{metal}_usd_oz"] = pd.to_numeric(column, errors="coerce").astype(np.float64)
    return out.sort_values("month").reset_index(drop=True)


def price_summary(prices: pd.DataFrame, windows_years: Sequence[int]) -> pd.DataFrame:
    """Último precio y promedios móviles terminados en el último mes con dato.

    Args:
        prices: salida de `read_pink_sheet`.
        windows_years: ventanas de promedio (años).

    Returns:
        `PRICE_SUMMARY_COLUMNS`: `statistic` = `last` o `mean_<n>y`; `value_usd_oz` (USD/oz
        troy nominal); `start`, `end` = primer y último mes de la ventana.
    """
    rows: list[dict[str, object]] = []
    for metal in METALS:
        series = prices.set_index("month")[f"{metal}_usd_oz"].dropna()
        end = series.index.max()
        rows.append(
            {
                "metal": metal,
                "statistic": "last",
                "value_usd_oz": float(series.loc[end]),
                "start": end,
                "end": end,
            }
        )
        for years in windows_years:
            start = end - pd.DateOffset(months=12 * years - 1)
            window = series[series.index >= start]
            rows.append(
                {
                    "metal": metal,
                    "statistic": f"mean_{years}y",
                    "value_usd_oz": float(window.mean()),
                    "start": start,
                    "end": end,
                }
            )
    return pd.DataFrame(rows, columns=list(PRICE_SUMMARY_COLUMNS))
