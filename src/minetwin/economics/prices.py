"""Precios de metales: lectura del Pink Sheet y de Cochilco, resumen y contraste (2.5 y 6.4).

`read_pink_sheet` lee la hoja *Monthly Prices* de `CMO-Historical-Data-Monthly.xlsx`: precios
mensuales nominales en USD/oz troy. Las columnas se ubican por su encabezado ("Gold", "Silver"),
no por posición, porque el Banco Mundial agrega commodities con el tiempo. `read_cochilco` lee las
planillas históricas de Cochilco (un metal cada una). Todo es puro; la descarga y las tablas gold
están en `minetwin.economics.prices_io`.
"""

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import IO, Final

import numpy as np
import pandas as pd

SHEET: Final = "Monthly Prices"
METALS: Final = {"gold": "Gold", "silver": "Silver"}
PRICE_SUMMARY_COLUMNS: Final = ("metal", "statistic", "value_usd_oz", "start", "end")
CROSSCHECK_COLUMNS: Final = (
    "metal",
    "month",
    "price_usd_oz",
    "reference_usd_oz",
    "relative_difference",
)
_COCHILCO_UNIT: Final = "US$/tr oz"
_MONTH_PATTERN: Final = r"^\d{4}M\d{2}$"


def _header_row(sheet: pd.DataFrame) -> int:
    for i in range(min(len(sheet), 20)):
        if "Gold" in {str(v).strip() for v in sheet.iloc[i]}:
            return i
    raise ValueError(f"no se encontró la columna 'Gold' en la hoja {SHEET!r}")


def read_pink_sheet(xlsx: Path | IO[bytes]) -> pd.DataFrame:
    """Serie mensual del oro y la plata.

    Args:
        xlsx: `CMO-Historical-Data-Monthly.xlsx`, como ruta o archivo abierto.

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


def read_cochilco(xlsx: Path | IO[bytes]) -> pd.DataFrame:
    """Serie mensual de una planilla histórica de Cochilco.

    Args:
        xlsx: planilla con la fecha en la primera columna y el precio en la segunda.

    Returns:
        `month` (primer día del mes) y `value_usd_oz` (USD/oz troy nominales), ordenado por mes.

    Raises:
        ValueError: si la columna del precio no declara USD por onza troy.
    """
    sheet = pd.read_excel(xlsx, header=None, dtype=object)
    if not sheet.iloc[:, 1].astype(str).str.contains(_COCHILCO_UNIT, regex=False).any():
        raise ValueError(f"la planilla de Cochilco no declara {_COCHILCO_UNIT!r}")
    data = sheet[[isinstance(v, datetime) for v in sheet.iloc[:, 0]]]
    months = pd.to_datetime(data.iloc[:, 0]).dt.to_period("M").dt.to_timestamp()
    out = pd.DataFrame(
        {
            "month": months.astype("datetime64[ns]"),
            "value_usd_oz": pd.to_numeric(data.iloc[:, 1], errors="coerce").astype(np.float64),
        }
    )
    return out.dropna().sort_values("month").reset_index(drop=True)


def price_summary(prices: pd.DataFrame, windows_years: Sequence[int]) -> pd.DataFrame:
    """Último precio y promedios móviles terminados en el último mes con dato.

    Args:
        prices: salida de `read_pink_sheet`.
        windows_years: ventanas de promedio (años).

    Returns:
        `PRICE_SUMMARY_COLUMNS`: `statistic` = `last` o `mean_<n>y`; `value_usd_oz` (USD/oz
        troy nominal); `start`, `end` = primer y último mes de la ventana.

    Raises:
        ValueError: si un metal no tiene precios o le falta algún mes de una ventana.
    """
    rows: list[dict[str, object]] = []
    for metal in METALS:
        series = prices.set_index("month")[f"{metal}_usd_oz"].dropna()
        if series.empty:
            raise ValueError(f"la serie no trae precios de {metal}")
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
            if len(window) != 12 * years:
                raise ValueError(
                    f"faltan precios de {metal} para el promedio de {years} años: hay "
                    f"{len(window)} meses de {12 * years}"
                )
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


def crosscheck_prices(prices: pd.DataFrame, references: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Diferencia entre la serie principal y otra fuente, mes a mes.

    Args:
        prices: salida de `read_pink_sheet`.
        references: por metal, `month` y `value_usd_oz` (USD/oz troy).

    Returns:
        `CROSSCHECK_COLUMNS`, solo con los meses que traen precio en ambas;
        `relative_difference` = principal / referencia − 1 (fracción).
    """
    frames = []
    for metal, reference in references.items():
        ours = prices[["month", f"{metal}_usd_oz"]].set_axis(["month", "price_usd_oz"], axis=1)
        other = reference.rename(columns={"value_usd_oz": "reference_usd_oz"})
        both = ours.merge(other, on="month").dropna()
        both["relative_difference"] = both["price_usd_oz"] / both["reference_usd_oz"] - 1
        frames.append(both.assign(metal=metal)[list(CROSSCHECK_COLUMNS)])
    return pd.concat(frames, ignore_index=True)


def crosscheck_summary(crosscheck: pd.DataFrame, window_years: int) -> pd.DataFrame:
    """Mayor diferencia entre las fuentes en los últimos años comunes.

    Args:
        crosscheck: salida de `crosscheck_prices`.
        window_years: ventana terminada en el último mes común de cada metal (años).

    Returns:
        Una fila por metal con meses comunes: `metal`, `months`, `start`, `end`,
        `mean_difference` y `max_difference` (en valor absoluto, fracción) y `max_month`.
    """
    rows = []
    for metal, table in crosscheck.groupby("metal", sort=False):
        end = table["month"].max()
        window = table[table["month"] > end - pd.DateOffset(years=window_years)]
        gap = window["relative_difference"].abs()
        rows.append(
            {
                "metal": metal,
                "months": len(window),
                "start": window["month"].min(),
                "end": end,
                "mean_difference": float(gap.mean()),
                "max_difference": float(gap.max()),
                "max_month": window.loc[gap.idxmax(), "month"],
            }
        )
    columns = ["metal", "months", "start", "end", "mean_difference", "max_difference", "max_month"]
    return pd.DataFrame(rows, columns=columns)


def months_behind(last: pd.Timestamp, today: date) -> int:
    """Meses entre el último precio y el mes en curso.

    Args:
        last: último mes con precio.
        today: fecha actual.

    Returns:
        0 si el último precio es del mes en curso, 1 si es del anterior, etc.
    """
    return (today.year - last.year) * 12 + today.month - last.month


def series_changes(old: pd.DataFrame, new: pd.DataFrame) -> tuple[int, int]:
    """Qué cambió entre dos versiones de una serie.

    Args:
        old: versión anterior, con el mes como índice.
        new: versión nueva, con las mismas columnas.

    Returns:
        Meses que antes no estaban y meses ya publicados con otro valor.
    """
    common = old.index.intersection(new.index)
    same = np.isclose(old.loc[common], new.loc[common], rtol=1e-9, equal_nan=True).all(axis=1)
    return len(new.index.difference(old.index)), int((~same).sum())
