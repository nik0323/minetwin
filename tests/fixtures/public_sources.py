"""Fuentes públicas sintéticas (USGS y Pink Sheet) para los tests del contraste (tarea 2.5).

Reproducen el formato de los archivos reales con pocas filas; se registran en `data/external/`
con `download_sources` y un `fetch` falso (sin red).
"""

import io
import zipfile
from collections.abc import Iterable
from datetime import date
from pathlib import Path

import pandas as pd
from openpyxl import Workbook

from minetwin.config import ExternalSource
from minetwin.geology.benchmark import SEDIMENT_HOSTED_MEMBER
from minetwin.io.external import download_sources

SKARN_CSV = "deposit,au_gpt,ag_gpt,tonnage_t,source_page\nA,8,5,200000,41\nB,2,,1500000,43\n"
PINK_MONTHS = ("2025-01", "2026-11")


def sediment_zip() -> bytes:
    """Zip con el apéndice 2 del OFR 2014-1074 (dos depósitos: Carlin y chino)."""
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


def pink_sheet() -> bytes:
    """Pink Sheet con oro y plata constantes (3000 y 30 USD/oz) de 2025-01 a 2026-11."""
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Monthly Prices"
    for _ in range(4):
        ws.append(["título"])
    ws.append([None, "Gold", "Silver"])
    ws.append([None, "($/troy oz)", "($/troy oz)"])
    for p in pd.period_range(*PINK_MONTHS, freq="M"):
        ws.append([f"{p.year}M{p.month:02d}", 3000.0, 30.0])
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def register_fake_sources(external: Path, sources: Iterable[ExternalSource]) -> None:
    """Escribe y registra las fuentes en `external` según su nombre (sin red)."""
    sources = tuple(sources)
    by_name = {
        "usgs_sediment_hosted_au": sediment_zip(),
        "usgs_au_skarn": b"%PDF-1.4 sintetico",
        "worldbank_pink_sheet": pink_sheet(),
    }
    payload = {s.url: by_name[s.name] for s in sources}
    download_sources(sources, external, fetch=payload.__getitem__, today=date(2026, 12, 17))
