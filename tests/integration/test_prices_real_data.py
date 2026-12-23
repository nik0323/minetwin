"""Precios reales registrados en `data/external/` (se omite sin ellos, p. ej. en la CI)."""

from pathlib import Path

import pandas as pd
import pytest

from minetwin.config import find_project_root, load_prices_config
from minetwin.economics.prices import crosscheck_summary
from minetwin.economics.prices_io import read_prices
from minetwin.io.external import require_external

ROOT = find_project_root(Path(__file__).parent)
EXTERNAL = ROOT / "data" / "external"
CONFIG = load_prices_config(ROOT / "configs" / "prices.yaml")


def _registered() -> bool:
    try:
        return bool(require_external(EXTERNAL, [s.name for s in CONFIG.sources]))
    except FileNotFoundError:
        return False


pytestmark = pytest.mark.skipif(
    not _registered(), reason="sin precios en data/external (make prices)"
)


def test_both_sources_agree_and_start_at_the_official_price() -> None:
    result = read_prices(CONFIG, EXTERNAL)
    gold = result.prices.set_index("month")["gold_usd_oz"]
    # Precio oficial de Bretton Woods.
    assert gold.loc[pd.Timestamp("1960-01-01")] == pytest.approx(35.0)
    assert gold.dropna().index.max() >= pd.Timestamp("2026-01-01")
    gaps = crosscheck_summary(result.crosscheck, CONFIG.crosscheck_window_years)
    assert set(gaps["metal"]) == {"gold", "silver"}
    assert (gaps["months"] == 12 * CONFIG.crosscheck_window_years).all()
    assert (gaps["max_difference"] < CONFIG.crosscheck_tolerance).all()
