"""Contraste con fuentes públicas reales (se omite sin `data/external/`, p. ej. en la CI).

Reproduce las medianas publicadas por el USGS desde las tablas que usa el reporte.
"""

from pathlib import Path

import pandas as pd
import pytest

from minetwin.config import find_project_root, load_contrast_config
from minetwin.economics.prices import read_pink_sheet
from minetwin.geology.benchmark import read_au_skarn, read_sediment_hosted
from minetwin.io.external import require_external
from minetwin.schemas.gold import GOLD_PRICE_MONTHLY

ROOT = find_project_root(Path(__file__).parent)
EXTERNAL = ROOT / "data" / "external"

pytestmark = pytest.mark.skipif(
    not (EXTERNAL / "external_manifest.json").is_file(), reason="sin data/external (make external)"
)


def test_usgs_sediment_hosted_published_medians() -> None:
    zip_path = require_external(EXTERNAL, ["usgs_sediment_hosted_au"])["usgs_sediment_hosted_au"]
    deposits = read_sediment_hosted(zip_path)
    by_model = deposits.groupby("model")
    n = by_model.size()
    au = by_model["au_gpt"].median()
    # Berger y otros (2014), resumen: general n = 118, 2.9 g/t, 5.7 Mt; Carlin n = 88, 2.0 g/t;
    # chino n = 30, 4.6 g/t.
    assert n["sediment_hosted"] == 118
    assert au["sediment_hosted"] == pytest.approx(2.9, abs=0.05)
    assert by_model["tonnage_mt"].median()["sediment_hosted"] == pytest.approx(5.7, abs=0.1)
    assert n["sediment_hosted_carlin"] == 88
    assert au["sediment_hosted_carlin"] == pytest.approx(2.0, abs=0.05)
    assert n["sediment_hosted_chinese"] == 30
    assert au["sediment_hosted_chinese"] == pytest.approx(4.6, abs=0.05)


def test_usgs_au_skarn_published_medians() -> None:
    config = load_contrast_config(ROOT / "configs" / "contrast.yaml")
    deposits = read_au_skarn(ROOT / config.au_skarn_csv)
    # Theodore y otros (1991), p. 1 y fig. 1C/2C/13A: n = 40, 8.6 g/t Au, Ag con dato en 29
    # depósitos y mediana "about 5.0" g/t.
    assert len(deposits) == 40
    assert deposits["au_gpt"].median() == pytest.approx(8.6, abs=0.05)
    assert deposits["ag_gpt"].count() == 29
    assert deposits["ag_gpt"].median() == pytest.approx(5.0, abs=0.15)
    # El texto da "about 213,000 t", leído del gráfico; la tabla 2 deja la mediana entre el
    # 20.º (0.120 Mt, Lebedskoe) y el 21.º (0.206 Mt, Second Relief) tonelaje: 0.163 Mt.
    ordered = deposits["tonnage_mt"].sort_values().to_numpy()
    assert ordered[19] == pytest.approx(0.120)
    assert ordered[20] == pytest.approx(0.206)


def test_pink_sheet_real() -> None:
    xlsx = require_external(EXTERNAL, ["worldbank_pink_sheet"])["worldbank_pink_sheet"]
    prices = read_pink_sheet(xlsx).set_index("month")
    GOLD_PRICE_MONTHLY.validate(prices.reset_index())
    assert prices.loc[pd.Timestamp("1960-01-01"), "gold_usd_oz"] == pytest.approx(35.0)
    assert prices["gold_usd_oz"].dropna().index.max() >= pd.Timestamp("2026-01-01")
