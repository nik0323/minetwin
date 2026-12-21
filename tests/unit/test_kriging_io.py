"""Pruebas del modelo de bloques por kriging (`minetwin.geostats.kriging_io`)."""

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.block_model.grid import blocks_from_cells
from minetwin.config import (
    DeclusteringConfig,
    KrigingConfig,
    find_project_root,
    load_eda_config,
    load_kriging_config,
)
from minetwin.geostats.kriging_io import (
    BLOCK_TABLE,
    REPORT_NAME,
    SUMMARY_COLUMNS,
    SUMMARY_TABLE,
    build_kriging_report,
    declustered_mean,
    estimate_domains,
    main,
)
from minetwin.geostats.variography import Structure, VariogramModel

ROOT = find_project_root(Path(__file__).parent)
MODEL = VariogramModel(5000.0, (Structure(20000.0, 120.0, 80.0, 40.0),), 0.0)


def composites() -> pd.DataFrame:
    """Sondajes verticales cada 20 m en A (ley creciente al este) y un sondaje en B."""
    rows: list[tuple[str, float, float, str, float, float, float, float, bool]] = []
    rng = np.random.default_rng(3)
    hole = 0
    for x in range(0, 100, 20):
        for y in range(0, 100, 20):
            hole += 1
            for k in range(20):
                top = 2.0 * k
                au = 200 + 3 * x + 30 * rng.normal()
                rows.append(
                    (f"H{hole:02d}", top, top + 2, "A", float(x), float(y), 99.0 - top, au, True)
                )
    for k in range(10):
        rows.append(("HB", 2.0 * k, 2.0 * k + 2, "B", 200.0, 0.0, 99.0 - 2 * k, 50.0, True))
    rows.append(("HB", 20.0, 22.0, "B", 200.0, 0.0, 78.0, np.nan, True))  # sin ley
    rows.append(("H01", 40.0, 40.5, "A", 0.0, 0.0, 59.0, 9999.0, False))  # no estimable
    return pd.DataFrame(
        rows,
        columns=[
            "hole_id",
            "depth_from",
            "depth_to",
            "domain",
            "x_mid",
            "y_mid",
            "z_mid",
            "au_ppb_cap",
            "estimable",
        ],
    )


def models() -> pd.DataFrame:
    other = VariogramModel(0.3, (Structure(0.7, 50.0, 50.0, 50.0),), 0.0)
    return pd.DataFrame(
        {
            "domain": ["A", "A"],
            "variable": ["au_ppb_cap", "au_ppb_cap_ns"],
            "model_json": [json.dumps(MODEL.to_dict()), json.dumps(other.to_dict())],
        }
    )


def cells() -> pd.DataFrame:
    """Celdas de 20 m: A sobre los sondajes (2 × 2 × 1) y una de B."""
    index = [(ix, iy, 3) for ix in (1, 2) for iy in (1, 2)] + [(10, 0, 3)]
    frame = pd.DataFrame(index, columns=["ix", "iy", "iz"])
    frame[["x", "y", "z"]] = frame[["ix", "iy", "iz"]].to_numpy() * 20.0 + np.array([0, 0, 20])
    frame["domain"] = ["A"] * 4 + ["B"]
    return frame


def config() -> KrigingConfig:
    return load_kriging_config(ROOT / "configs" / "kriging.yaml")


def declustering() -> DeclusteringConfig:
    return load_eda_config(ROOT / "configs" / "eda.yaml").declustering


def test_estimate_domains_fills_the_modelled_domain_only() -> None:
    _, blocks = blocks_from_cells(cells(), 20.0, (10.0, 10.0, 5.0))
    block_model, summary = estimate_domains(
        composites(), models(), blocks, config(), declustering()
    )
    assert len(block_model) == len(blocks) == 5 * 16
    a = block_model[block_model["domain"] == "A"]
    b = block_model[block_model["domain"] == "B"]
    assert a["au_ppb_ok"].notna().all()
    assert a["au_ppb_sk"].notna().all()
    assert b["au_ppb_ok"].isna().all()  # B no tiene modelo de variograma
    for column in ("au_ppb_ok_var", "au_ppb_sk_var", "efficiency", "slope", "n_samples"):
        assert column in block_model.columns
    # La tendencia al este se reproduce: los bloques del este son más ricos.
    east = a[a["x"] > a["x"].median()]["au_ppb_ok"].mean()
    west = a[a["x"] <= a["x"].median()]["au_ppb_ok"].mean()
    assert east > west + 30
    assert list(summary.columns) == list(SUMMARY_COLUMNS)
    row = summary.set_index("domain").loc["A"]
    assert row["blocks"] == 64
    assert row["estimated_blocks"] == 64
    assert row["volume_m3"] == pytest.approx(64 * 500.0)
    assert row["composites"] == 500  # sin el no estimable
    assert row["ok_mean"] == pytest.approx(a["au_ppb_ok"].mean())
    assert row["sk_mean_used"] == pytest.approx(row["declustered_mean"])
    assert 0 < row["mean_efficiency"] <= 1
    b_row = summary.set_index("domain").loc["B"]
    assert b_row["estimated_blocks"] == 0
    assert b_row["composites"] == 10
    assert not b_row["has_model"]


def test_report_has_method_table_notes_and_disclaimer() -> None:
    _, blocks = blocks_from_cells(cells(), 20.0, (10.0, 10.0, 5.0))
    _, summary = estimate_domains(composites(), models(), blocks, config(), declustering())
    text = build_kriging_report(summary, config())
    assert "Ejercicio académico" in text
    assert "## Método" in text
    assert "pykrige" in text
    assert "| A |" in text
    assert "B: sin modelo de variograma" in text


def test_report_flags_negative_estimates_and_mean_differences() -> None:
    _, blocks = blocks_from_cells(cells(), 20.0, (10.0, 10.0, 5.0))
    _, summary = estimate_domains(composites(), models(), blocks, config(), declustering())
    edited = summary.copy()
    edited.loc[edited["domain"] == "A", "sk_negative"] = 3
    edited.loc[edited["domain"] == "A", "ok_mean"] *= 1.5
    edited.loc[edited["domain"] == "A", "estimated_blocks"] = 32
    text = build_kriging_report(edited, config())
    assert "3 bloques con SK negativo" in text
    assert "la media OK difiere" in text
    assert "50 % de los bloques sin estimar" in text


def test_declustered_mean_without_data_is_nan() -> None:
    mean, cell = declustered_mean(composites().iloc[:0], "au_ppb_cap", declustering())
    assert np.isnan(mean)
    assert np.isnan(cell)


def test_report_skips_the_mean_check_without_declustered_mean() -> None:
    _, blocks = blocks_from_cells(cells(), 20.0, (10.0, 10.0, 5.0))
    _, summary = estimate_domains(composites(), models(), blocks, config(), declustering())
    edited = summary.copy()
    edited.loc[edited["domain"] == "A", "declustered_mean"] = np.nan
    edited.loc[edited["domain"] == "A", "ok_mean"] *= 2
    assert "la media OK difiere" not in build_kriging_report(edited, config())


def test_main_writes_tables_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    configs = tmp_path / "configs"
    configs.mkdir()
    for name in ("project.yaml", "composites.yaml", "kriging.yaml", "eda.yaml", "solids.yaml"):
        shutil.copy(ROOT / "configs" / name, configs / name)
    assert main(["--root", str(tmp_path)]) == 1
    assert "falta" in capsys.readouterr().err
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    composites().to_parquet(gold / "composites_2m.parquet")
    models().to_parquet(gold / "variogram_models.parquet")
    cells().to_parquet(gold / "domain_cells.parquet")
    assert main(["--root", str(tmp_path)]) == 0
    assert "64 de 80 bloques" in capsys.readouterr().out
    table = pd.read_parquet(gold / f"{BLOCK_TABLE}.parquet")
    assert len(table) == 80
    assert (gold / f"{SUMMARY_TABLE}.parquet").is_file()
    assert (tmp_path / "reports" / REPORT_NAME).is_file()
