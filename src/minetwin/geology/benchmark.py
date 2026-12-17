"""Contraste del proyecto con modelos ley-tonelaje públicos del USGS (tarea 2.5).

Funciones puras (salvo la lectura de las tablas de origen). Las tablas de depósitos se normalizan
a `DEPOSIT_COLUMNS`:

- `deposit`: nombre del depósito.
- `model`: modelo del USGS (`MODELS`).
- `au_gpt`, `ag_gpt`: ley media del depósito (g/t); `ag_gpt` NaN = no reportada.
- `tonnage_mt`: tonelaje del depósito (producción + reservas/recursos, Mt).
- `lists_as`: la fuente lista As entre sus indicadores geoquímicos (booleano anulable; NA si la
  fuente no lo informa).

Fuentes: Berger y otros (2014), USGS OFR 2014-1074 (sedimentario: general, Carlin y chino) y
Theodore y otros (1991), USGS Bulletin 1930, tabla 2 (Au-skarn, transcrita a mano).
"""

import io
import warnings
import zipfile
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

DEPOSIT_COLUMNS: Final = ("deposit", "model", "au_gpt", "ag_gpt", "tonnage_mt", "lists_as")
MODELS: Final = ("au_skarn", "sediment_hosted", "sediment_hosted_carlin", "sediment_hosted_chinese")
SEDIMENT_HOSTED_MEMBER: Final = "ofr2014-1074_appendixes/Appendix 2. Sediment-hosted Au DB.xlsx"


def _lists_as(indicators: object) -> object:
    if not isinstance(indicators, str):
        return pd.NA
    return "As" in {item.strip() for item in indicators.split(",")}


def read_sediment_hosted(archive: Path) -> pd.DataFrame:
    """Depósitos de oro en sedimentos del USGS OFR 2014-1074 (apéndice 2).

    Cada depósito aparece en el modelo general (`sediment_hosted`) y en el de su subtipo
    (`sediment_hosted_carlin` o `sediment_hosted_chinese`). Se excluyen los depósitos sin ley de Au.
    `AgToGrade` = 0 significa "no reportada" (NaN).

    Args:
        archive: zip de los apéndices (`ofr2014-1074_appendixes.zip`).

    Returns:
        Tabla con `DEPOSIT_COLUMNS`.
    """
    with zipfile.ZipFile(archive) as zf, warnings.catch_warnings():
        # El xlsx del USGS no trae estilo por defecto; openpyxl avisa y usa el suyo (inofensivo).
        warnings.filterwarnings("ignore", message="Workbook contains no default style")
        raw = pd.read_excel(io.BytesIO(zf.read(SEDIMENT_HOSTED_MEMBER)))
    raw = raw[raw["AuToGrade"].notna()]
    base = pd.DataFrame(
        {
            "deposit": raw["NameDeposit"].astype(str).str.strip(),
            "au_gpt": raw["AuToGrade"].astype(float),
            "ag_gpt": raw["AgToGrade"].astype(float).replace(0.0, np.nan),
            "tonnage_mt": raw["TotalTonnage"].astype(float),
            "lists_as": pd.Series(
                [_lists_as(v) for v in raw["GeochemicalIndicators"]],
                index=raw.index,
                dtype="boolean",
            ),
        }
    )
    subtype = raw["Subtype"].astype(str).str.strip().str.lower()
    general = base.assign(model="sediment_hosted")
    by_subtype = base.assign(model="sediment_hosted_" + subtype.to_numpy())
    out = pd.concat([general, by_subtype], ignore_index=True)
    return out.loc[:, list(DEPOSIT_COLUMNS)]


def read_au_skarn(csv: Path) -> pd.DataFrame:
    """Depósitos Au-skarn del USGS Bulletin 1930 (tabla 2, transcrita a mano).

    Args:
        csv: tabla `deposit, au_gpt, ag_gpt (vacío = no cuantificada), tonnage_t, source_page`;
            las líneas que empiezan con `#` son comentarios.

    Returns:
        Tabla con `DEPOSIT_COLUMNS` (`tonnage_mt` = `tonnage_t` / 1e6; `lists_as` NA).
    """
    raw = pd.read_csv(csv, comment="#")
    out = pd.DataFrame(
        {
            "deposit": raw["deposit"].astype(str),
            "model": "au_skarn",
            "au_gpt": raw["au_gpt"].astype(float),
            "ag_gpt": raw["ag_gpt"].astype(float),
            "tonnage_mt": raw["tonnage_t"].astype(float) / 1e6,
            "lists_as": pd.Series([pd.NA] * len(raw), index=raw.index, dtype="boolean"),
        }
    )
    return out.loc[:, list(DEPOSIT_COLUMNS)]
