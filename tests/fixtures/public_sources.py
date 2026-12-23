"""Fuentes públicas sintéticas (USGS, Pink Sheet y Cochilco) para los tests (tareas 2.5 y 6.4).

Reproducen el formato de los archivos reales con pocas filas; se registran en `data/external/`
con `download_sources` y un `fetch` falso (sin red).
"""

import functools
import io
import zipfile
from collections.abc import Collection, Iterable
from datetime import date
from pathlib import Path

import pandas as pd
from openpyxl import Workbook

from minetwin.config import ExternalSource, PricesConfig
from minetwin.economics.prices_io import refresh_prices
from minetwin.geology.benchmark import SEDIMENT_HOSTED_MEMBER
from minetwin.io.external import download_sources

SKARN_CSV = "deposit,au_gpt,ag_gpt,tonnage_t,source_page\nA,8,5,200000,41\nB,2,,1500000,43\n"
PINK_MONTHS = ("2005-01", "2026-11")
COCHILCO_MONTHS = ("2005-01", "2024-12")


@functools.cache
def sediment_zip() -> bytes:
    """Zip con el apéndice 2 del OFR 2014-1074 (dos depósitos: Carlin y chino).

    Se arma una vez por proceso: el Excel y el zip guardan la hora, y los reportes citan su huella.
    """
    table = pd.DataFrame(
        {
            "NameDeposit": ["Uno", "Dos"],
            "Subtype": ["Carlin", "Chinese"],
            "AuToGrade": [2.0, 4.0],
            "AgToGrade": [0.0, 1.0],
            "TotalTonnage": [5.0, 3.0],
            "GeochemicalIndicators": ["Au, As", "Au, Sb"],
        }
    )
    xlsx = io.BytesIO()
    table.to_excel(xlsx, index=False)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr(SEDIMENT_HOSTED_MEMBER, xlsx.getvalue())
    return buffer.getvalue()


def pink_sheet(
    months: tuple[str, str] = PINK_MONTHS,
    gold: float = 3000.0,
    silver: float = 30.0,
    without_gold: Collection[str] = (),
    repeated: Collection[str] = (),
) -> bytes:
    """Pink Sheet con oro y plata constantes (USD/oz), de `months[0]` a `months[1]` (AAAA-MM).

    `without_gold` son meses con "…" en el oro y `repeated`, meses que salen dos veces.
    """
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Monthly Prices"
    for _ in range(4):
        ws.append(["título"])
    ws.append([None, "Gold", "Silver"])
    ws.append([None, "($/troy oz)", "($/troy oz)"])
    for p in pd.period_range(*months, freq="M"):
        row = [f"{p.year}M{p.month:02d}", "…" if str(p) in without_gold else gold, silver]
        for _ in range(2 if str(p) in repeated else 1):
            ws.append(row)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def cochilco_sheet(
    value: float, months: tuple[str, str] = COCHILCO_MONTHS, unit: str = "US$/tr oz"
) -> bytes:
    """Planilla mensual de Cochilco con un precio constante (USD/oz)."""
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    for title in ("Comisión Chilena del Cobre", "Dirección de Estudios", "PRECIO", "(dólares)"):
        ws.append([title])
    ws.append(["Mes - Año", f"London Fix AM ({unit})"])
    for p in pd.period_range(*months, freq="M"):
        ws.append([p.to_timestamp().to_pydatetime(), value])
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


PINK_LINK = "https://thedocs.worldbank.org/en/doc/abc-2026/related/CMO-Historical-Data-Monthly.xlsx"
GOLD_LINK = "https://www.cochilco.cl/web/download/888/oro/1/precios-del-oro-mensual-2.xlsx"
SILVER_LINK = "https://www.cochilco.cl/web/download/889/plata/2/precios-de-la-plata-mensual.xlsx"


class FakeWeb:
    """Páginas y planillas de precios en memoria; una dirección ausente falla como la red."""

    def __init__(self, config: PricesConfig) -> None:
        cochilco = (
            f'<a href="{GOLD_LINK.replace("mensual", "anual")}">anual</a>'
            f'<a href="{GOLD_LINK}">oro</a> <a href="{SILVER_LINK}">plata</a>'
        )
        self.pages: dict[str, bytes] = {
            config.primary.page: f'<a href="{PINK_LINK}">Monthly prices</a>'.encode(),
            **{source.page: cochilco.encode() for source in config.crosscheck.values()},
            PINK_LINK: pink_sheet(),
            GOLD_LINK: cochilco_sheet(3000.0),
            SILVER_LINK: cochilco_sheet(30.0),
        }

    def __call__(self, url: str) -> bytes:
        if url not in self.pages:
            raise OSError(f"sin conexión: {url}")
        return self.pages[url]


def register_fake_prices(external: Path, config: PricesConfig) -> None:
    """Descarga y registra los precios sintéticos en `external` (sin red)."""
    refresh_prices(config, external, FakeWeb(config), date(2026, 12, 17))


def register_fake_sources(external: Path, sources: Iterable[ExternalSource]) -> None:
    """Escribe y registra las fuentes en `external` según su nombre (sin red)."""
    sources = tuple(sources)
    by_name = {
        "usgs_sediment_hosted_au": sediment_zip(),
        "usgs_au_skarn": b"%PDF-1.4 sintetico",
    }
    payload = {s.url: by_name[s.name] for s in sources}
    download_sources(sources, external, fetch=payload.__getitem__, today=date(2026, 12, 17))
