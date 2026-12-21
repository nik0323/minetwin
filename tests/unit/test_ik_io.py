"""Pruebas del kriging de indicadores por dominio (`minetwin.geostats.ik_io`)."""

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.config import (
    IkConfig,
    find_project_root,
    load_ik_config,
    load_variography_config,
)
from minetwin.geostats.ik_io import (
    BLOCK_TABLE,
    CUTOFFS_TABLE,
    REPORT_NAME,
    SUMMARY_TABLE,
    VARIOGRAMS_TABLE,
    IkResult,
    build_ik,
    build_ik_report,
    main,
)
from tests.unit.test_kriging_io import composites, config, declustering, models
from tests.unit.test_validation_io import block_model

ROOT = find_project_root(Path(__file__).parent)
CUTOFF_PPB = 500.0


def ik_config() -> IkConfig:
    return load_ik_config(ROOT / "configs" / "ik.yaml")


def run() -> IkResult:
    return build_ik(
        block_model(),
        composites(),
        models(),
        config(),
        load_variography_config(ROOT / "configs" / "variography.yaml"),
        ik_config(),
        declustering(),
        CUTOFF_PPB,
    )


def test_cutoffs_and_variogram_per_domain() -> None:
    out = run()
    rows = out.cutoffs[out.cutoffs["domain"] == "A"]
    assert len(rows) == 10  # 9 cortes + la cola sobre el último
    assert rows["cutoff"].isna().sum() == 1
    cutoffs = rows[rows["cutoff"].notna()]
    assert cutoffs["cutoff"].is_monotonic_increasing
    assert cutoffs["cdf"].between(0, 1).all()
    assert cutoffs["median"].sum() == 1  # un solo corte da el variograma
    assert rows["class_mean"].notna().all()
    assert rows["class_mean"].is_monotonic_increasing
    variograms = out.variograms.set_index("domain")
    assert list(variograms.index) == ["A"]  # B no tiene bloques estimados
    model = json.loads(str(variograms.loc["A", "model_json"]))
    assert model["azimuth_deg"] == 0.0  # la dirección de los normal scores


def test_block_distributions_are_valid_and_etype_tracks_ok() -> None:
    out = run()
    blocks = out.blocks
    a = blocks[blocks["domain"] == "A"]
    cdf = a[[f"cdf_{k}" for k in range(1, 10)]].to_numpy()
    assert np.all(np.diff(cdf, axis=1) >= -1e-12)
    assert np.all((cdf >= 0) & (cdf <= 1))
    assert a["prob_above_cutoff"].between(0, 1).all()
    ok = (
        block_model()
        .set_index(["i", "j", "k"])
        .loc[a.set_index(["i", "j", "k"]).index, "au_ppb_ok"]
    )
    corr = np.corrcoef(a["au_ppb_ik_etype"], ok)[0, 1]
    assert corr > 0.9
    # Ley creciente al este: más probabilidad de superar el corte en el este.
    east = a[a["x"] > a["x"].median()]["prob_above_cutoff"].mean()
    west = a[a["x"] <= a["x"].median()]["prob_above_cutoff"].mean()
    assert east > west
    assert blocks[blocks["domain"] == "B"]["au_ppb_ik_etype"].isna().all()


def test_summary_compares_etype_with_ok_and_volumes_above_cutoff() -> None:
    out = run()
    row = out.summary.set_index("domain").loc["A"]
    a = out.blocks[out.blocks["domain"] == "A"]
    assert row["etype_mean"] == pytest.approx(a["au_ppb_ik_etype"].mean())
    assert row["cutoffs"] == 9
    assert 0 <= row["order_corrected"] <= 1
    assert row["volume_above_ik_m3"] == pytest.approx(a["prob_above_cutoff"].sum() * 500.0)
    assert row["volume_above_ok_m3"] >= 0


def test_report_has_sections_and_disclaimer() -> None:
    text = build_ik_report(run(), ik_config(), CUTOFF_PPB)
    assert "Ejercicio académico" in text
    for heading in ("Método", "Cortes", "Resumen", "Avisos"):
        assert heading in text
    assert "| A |" in text


def test_report_flags_few_cutoffs_and_many_corrections() -> None:
    out = run()
    summary = out.summary.assign(cutoffs=5, order_corrected=0.4, etype_mean=np.nan)
    text = build_ik_report(
        IkResult(out.cutoffs, out.variograms, out.blocks, summary), ik_config(), CUTOFF_PPB
    )
    assert "5 cortes distintos" in text
    assert "40 % de los bloques" in text
    assert "| — |" in text


def test_without_models_tables_are_empty_with_columns() -> None:
    empty = build_ik(
        block_model(),
        composites(),
        models().iloc[:0],
        config(),
        load_variography_config(ROOT / "configs" / "variography.yaml"),
        ik_config(),
        declustering(),
        CUTOFF_PPB,
    )
    assert empty.summary.empty
    assert "cutoff" in empty.cutoffs.columns
    assert empty.blocks["au_ppb_ik_etype"].isna().all()
    assert "Sin avisos" in build_ik_report(empty, ik_config(), CUTOFF_PPB)


def test_main_writes_tables_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    configs = tmp_path / "configs"
    configs.mkdir()
    for name in (
        "project.yaml",
        "composites.yaml",
        "kriging.yaml",
        "variography.yaml",
        "ik.yaml",
        "eda.yaml",
        "contrast.yaml",
    ):
        shutil.copy(ROOT / "configs" / name, configs / name)
    assert main(["--root", str(tmp_path)]) == 1
    assert "make kriging" in capsys.readouterr().err
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    block_model().to_parquet(gold / "block_model.parquet")
    composites().to_parquet(gold / "composites_2m.parquet")
    models().to_parquet(gold / "variogram_models.parquet")
    assert main(["--root", str(tmp_path)]) == 0
    assert "IK" in capsys.readouterr().out
    for name in (CUTOFFS_TABLE, VARIOGRAMS_TABLE, BLOCK_TABLE, SUMMARY_TABLE):
        assert (gold / f"{name}.parquet").is_file()
    assert len(pd.read_parquet(gold / f"{BLOCK_TABLE}.parquet")) == len(block_model())
    assert (tmp_path / "reports" / REPORT_NAME).is_file()
