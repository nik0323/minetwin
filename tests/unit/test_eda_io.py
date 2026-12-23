"""Reporte Markdown y escritura de las tablas de la EDA (tarea 2.4)."""

import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.config import find_project_root
from minetwin.geostats.eda import build_eda
from minetwin.geostats.eda_io import (
    CAPS_TABLE,
    REPORT_NAME,
    STATS_TABLE,
    build_eda_report,
    main,
    write_eda,
)
from minetwin.silver.report import DISCLAIMER
from tests.fixtures.excluded_hole import usable
from tests.unit.test_eda import CONFIG, DL, merged_fixture

ROOT = find_project_root(Path(__file__).parent)


def test_report_has_disclaimer_sections_and_domains() -> None:
    text = build_eda_report(build_eda(merged_fixture(), CONFIG, DL), CONFIG)
    assert DISCLAIMER in text
    for heading in (
        "## 1. Estadísticas por dominio",
        "## 2. Desagrupamiento",
        "## 3. Topes",
        "## 4. Sensibilidad de los censurados",
        "## 5. Correlaciones",
    ):
        assert heading in text
    for domain in ("Breccia", "Skarn", "QDP"):
        assert domain in text
    assert "DL/2" in text or "0.5 · DL" in text


def test_report_handles_empty_sections() -> None:
    config = CONFIG.model_copy(update={"elements": ("as_ppm",)})
    text = build_eda_report(build_eda(merged_fixture(), config, DL), config)
    assert "Sin dominios con muestras suficientes." in text
    assert "Sin datos de Au." in text
    assert "Sin pares de elementos." in text


def test_report_is_deterministic() -> None:
    result = build_eda(merged_fixture(), CONFIG, DL)
    assert build_eda_report(result, CONFIG) == build_eda_report(result, CONFIG)


def test_report_marks_caps_and_optimal_cell() -> None:
    text = build_eda_report(build_eda(merged_fixture(), CONFIG, DL), CONFIG)
    caps_section = text.split("## 3. Topes")[1].split("## 4.")[0]
    assert "| Breccia | au_ppb | sí |" in caps_section
    assert "| Skarn | au_ppb | no |" in caps_section
    assert "Estado" in text.split("## 2. Desagrupamiento")[1].split("## 3.")[0]


def test_write_eda_writes_tables_and_report(tmp_path: Path) -> None:
    gold, reports = tmp_path / "03_gold", tmp_path / "reports"
    gold.mkdir()
    usable(merged_fixture()).to_parquet(gold / "intervals_merged.parquet", index=False)
    result = write_eda(gold, reports, CONFIG, DL)
    stats = pd.read_parquet(gold / f"{STATS_TABLE}.parquet")
    caps = pd.read_parquet(gold / f"{CAPS_TABLE}.parquet")
    assert len(stats) == len(result.stats)
    assert set(caps["domain"]) == {"Breccia", "Skarn"}
    assert (reports / REPORT_NAME).read_text(encoding="utf-8").startswith("# EDA")


def test_write_eda_requires_intervals_merged(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        write_eda(tmp_path, tmp_path / "reports", CONFIG, DL)


def _project(root: Path) -> Path:
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    shutil.copytree(ROOT / "configs", root / "configs")
    return root


def test_main_writes_report(tmp_path: Path) -> None:
    root = _project(tmp_path)
    gold = root / "data" / "03_gold"
    gold.mkdir(parents=True)
    frame = merged_fixture().assign(ag_ppm=1.0, cu_ppm=2.0)  # configs/eda.yaml usa 5 elementos
    usable(frame).to_parquet(gold / "intervals_merged.parquet", index=False)
    assert main(["--root", str(root)]) == 0
    assert (root / "reports" / REPORT_NAME).is_file()


def test_main_returns_one_without_gold(tmp_path: Path) -> None:
    assert main(["--root", str(_project(tmp_path))]) == 1


def test_report_with_only_small_domains(tmp_path: Path) -> None:
    merged = merged_fixture()
    small = merged[merged["domain"] == "QDP"]
    result = build_eda(small, CONFIG, DL)
    assert result.caps.empty
    assert {"domain", "element", "cap_needed", "cap_value"} <= set(result.caps.columns)
    assert "## 3. Topes" in build_eda_report(result, CONFIG)


def test_report_shows_declustering_not_needed() -> None:
    from tests.unit.test_eda import _domain

    xs = np.r_[np.linspace(0, 4, 30), np.linspace(100, 900, 10)]
    au = np.r_[np.full(30, 1.0), np.full(10, 100.0)]
    text = build_eda_report(build_eda(_domain("Carbonates", xs, au), CONFIG, DL), CONFIG)
    assert "no aplicado (toda celda sube la media)" in text


def test_report_shows_declustering_applied() -> None:
    from tests.unit.test_eda import _domain

    xs = np.r_[np.linspace(0, 4, 30), np.linspace(100, 900, 10)]
    au = np.r_[np.full(30, 100.0), np.full(10, 1.0)]
    text = build_eda_report(build_eda(_domain("Breccia", xs, au), CONFIG, DL), CONFIG)
    section = text.split("## 2. Desagrupamiento")[1].split("## 3.")[0]
    assert "| Breccia | aplicado |" in section


def test_report_lists_values_at_upper_lab_limit() -> None:
    merged = merged_fixture()
    merged.loc[merged["domain"] == "Skarn", "as_ppm"] = 10_000.0
    text = build_eda_report(build_eda(merged, CONFIG, DL), CONFIG)
    assert "límite superior del laboratorio" in text
    assert "| Skarn | as_ppm | 30 |" in text
