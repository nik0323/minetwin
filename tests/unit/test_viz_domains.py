"""Pruebas de las figuras de la validación de dominios (`minetwin.viz.domains`)."""

from pathlib import Path

import pandas as pd
import pytest

from minetwin.geology.domain_validation import TABLES, DomainValidation, build_domain_validation
from minetwin.io.parquet import write_parquet_atomic
from minetwin.viz.domains import (
    contact_profile_figure,
    domain_boxplot,
    estimation_domain_colors,
    load_domain_tables,
)
from minetwin.viz.theme import DOMAIN_PALETTE
from tests.unit.test_domain_validation import CONFIG, _merged

LITH_COLORS = {"Breccia": DOMAIN_PALETTE[5], "Marble": DOMAIN_PALETTE[3], "Carbonates": "#123456"}


def _result() -> DomainValidation:
    return build_domain_validation(_merged(), CONFIG, factor=0.5, dl_ppb=5.0, tolerance_m=0.001)


def test_estimation_domain_colors_follow_first_lithology() -> None:
    assert estimation_domain_colors(CONFIG, LITH_COLORS) == {
        "BX": DOMAIN_PALETTE[5],
        "MB": DOMAIN_PALETTE[3],
    }


def test_domain_boxplot_uses_precomputed_quantiles() -> None:
    stats = _result().stats
    fig = domain_boxplot(stats, "estimación", {"BX": "#000001", "MB": "#000002"})
    assert [t.name for t in fig.data] == ["BX", "MB"]
    bx = fig.data[0]
    row = stats[(stats["level"] == "estimación") & (stats["domain"] == "BX")].iloc[0]
    assert bx.median[0] == pytest.approx(row["p50_gpt"])
    assert bx.lowerfence[0] == pytest.approx(row["p10_gpt"])
    assert bx.upperfence[0] == pytest.approx(row["p90_gpt"])
    assert bx.marker.color == "#000001"
    assert fig.layout.yaxis.type == "log"


def test_contact_profile_figure() -> None:
    profiles = _result().profiles
    fig = contact_profile_figure(profiles, "litológico", "Breccia|Marble", 4.0, LITH_COLORS)
    names = [t.name for t in fig.data]
    assert names == ["Breccia", "Marble"]
    breccia = fig.data[0]
    assert max(breccia.x) < 0  # Breccia es el lado A (distancias negativas)
    assert breccia.line.color == LITH_COLORS["Breccia"]
    band = [s for s in fig.layout.shapes if s.type == "rect"]
    assert (band[0].x0, band[0].x1) == (-4.0, 4.0)
    assert fig.layout.yaxis.type == "log"


def test_contact_profile_unknown_pair() -> None:
    with pytest.raises(ValueError, match="X\\|Y"):
        contact_profile_figure(_result().profiles, "litológico", "X|Y", 4.0, LITH_COLORS)


def test_load_domain_tables(tmp_path: Path) -> None:
    result = _result()
    for name, table in zip(
        TABLES, (result.contacts, result.profiles, result.classes, result.stats), strict=True
    ):
        write_parquet_atomic(table, tmp_path / f"{name}.parquet")
    tables = load_domain_tables(tmp_path)
    assert set(tables) == set(TABLES)
    assert isinstance(tables["contact_classes"], pd.DataFrame)
    (tmp_path / "contact_classes.parquet").unlink()
    with pytest.raises(FileNotFoundError, match="make domains"):
        load_domain_tables(tmp_path)
