"""Pruebas de la SGS por dominio (`minetwin.geostats.sgs_io`)."""

import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from minetwin.config import SgsConfig, find_project_root, load_sgs_config
from minetwin.geostats.sgs_io import (
    BLOCK_TABLE,
    REALIZATIONS_TABLE,
    REPORT_NAME,
    SUMMARY_COLUMNS,
    SUMMARY_TABLE,
    ZARR_NAME,
    SgsResult,
    block_statistics,
    build_sgs,
    build_sgs_report,
    main,
    to_dataset,
    write_zarr,
)
from tests.unit.test_kriging_io import composites, config, declustering, models
from tests.unit.test_validation_io import block_model

ROOT = find_project_root(Path(__file__).parent)
CUTOFF = 400.0


def sgs_config() -> SgsConfig:
    base = load_sgs_config(ROOT / "configs" / "sgs.yaml")
    return base.model_copy(update={"realizations": 5, "batch_realizations": 2, "max_offsets": 2000})


def run() -> SgsResult:
    return build_sgs(
        block_model(),
        composites(),
        models(),
        "au_ppb_cap_ns",
        config(),
        sgs_config(),
        declustering(),
        CUTOFF,
        seed=7,
    )


def test_block_statistics_over_realizations() -> None:
    values = np.array([[1.0, 2.0, 3.0, 4.0, 5.0], [np.nan] * 5])
    stats = block_statistics(values, cutoff=2.5)
    assert stats.loc[0, "mean"] == pytest.approx(3.0)
    assert stats.loc[0, "p50"] == pytest.approx(3.0)
    first = stats.to_dict("records")[0]
    assert float(first["p10"]) < float(first["p90"])
    assert stats.loc[0, "prob_above_cutoff"] == pytest.approx(0.6)
    assert stats.loc[1].isna().all()


def test_build_sgs_simulates_the_modelled_domain() -> None:
    out = run()
    blocks = block_model()
    assert out.values.shape == (len(blocks), 5)
    a = (blocks["domain"] == "A").to_numpy()
    assert np.isfinite(out.values[a]).all()
    assert np.isnan(out.values[~a]).all()  # B no tiene bloques estimados
    assert (out.values[a] >= 0).all()
    # Las realizaciones varían entre sí pero siguen la tendencia al este.
    assert out.values[a].std(axis=1).mean() > 0
    east = blocks["x"].to_numpy() > blocks.loc[a, "x"].median()
    assert out.values[a & east].mean() > out.values[a & ~east].mean()
    row = out.summary.to_dict("records")[0]
    assert row["domain"] == "A"
    assert list(out.summary.columns) == list(SUMMARY_COLUMNS)
    assert row["blocks"] == 64
    assert row["nodes"] == 64 * 4
    assert 0 < int(row["data_used"]) <= int(row["composites"])
    assert float(row["mean_p10"]) <= float(row["sgs_mean"]) <= float(row["mean_p90"])
    assert float(row["sgs_mean"]) == pytest.approx(float(row["declustered_mean"]), rel=0.25)
    assert len(out.realizations) == 5
    assert out.block_stats["prob_above_cutoff"].dropna().between(0, 1).all()


def test_simulation_is_reproducible_with_the_seed() -> None:
    np.testing.assert_array_equal(run().values, run().values)


def test_dataset_round_trips_through_zarr(tmp_path: Path) -> None:
    out = run()
    path = tmp_path / ZARR_NAME
    write_zarr(to_dataset(out, "au_ppb_sgs"), path)
    write_zarr(to_dataset(out, "au_ppb_sgs"), path)  # reescribe sin dejar la temporal
    assert not (tmp_path / f"{ZARR_NAME}.tmp").exists()
    ds = xr.open_zarr(path, chunks=None, consolidated=False)
    assert ds["au_ppb_sgs"].dims == ("block", "realization")
    np.testing.assert_array_equal(ds["au_ppb_sgs"].values, out.values)
    assert list(ds["domain"].values[:3]) == list(out.blocks["domain"][:3])


def test_report_has_method_table_and_disclaimer() -> None:
    text = build_sgs_report(run(), sgs_config(), CUTOFF)
    assert "Ejercicio académico" in text
    assert "## Método" in text
    assert "| A |" in text
    assert "5.2" in text


def test_without_models_nothing_is_simulated() -> None:
    empty = build_sgs(
        block_model(),
        composites(),
        models().iloc[:0],
        "au_ppb_cap_ns",
        config(),
        sgs_config(),
        declustering(),
        CUTOFF,
        seed=7,
    )
    assert np.isnan(empty.values).all()
    assert empty.summary.empty
    assert empty.block_stats["mean"].isna().all()
    assert "| — |" not in build_sgs_report(empty, sgs_config(), CUTOFF)


def test_report_shows_dashes_for_missing_values() -> None:
    out = run()
    summary = out.summary.assign(declustered_mean=np.nan)
    edited = SgsResult(out.values, out.blocks, out.block_stats, out.realizations, summary)
    assert "| — |" in build_sgs_report(edited, sgs_config(), CUTOFF)


def test_main_writes_zarr_tables_and_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    configs = tmp_path / "configs"
    configs.mkdir()
    for name in (
        "project.yaml",
        "composites.yaml",
        "kriging.yaml",
        "variography.yaml",
        "eda.yaml",
        "contrast.yaml",
    ):
        shutil.copy(ROOT / "configs" / name, configs / name)
    (configs / "sgs.yaml").write_text(
        (ROOT / "configs" / "sgs.yaml")
        .read_text(encoding="utf-8")
        .replace("realizations: 100", "realizations: 3"),
        encoding="utf-8",
    )
    assert main(["--root", str(tmp_path)]) == 1
    assert "make kriging" in capsys.readouterr().err
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    block_model().to_parquet(gold / "block_model.parquet")
    composites().to_parquet(gold / "composites_2m.parquet")
    models().to_parquet(gold / "variogram_models.parquet")
    assert main(["--root", str(tmp_path)]) == 0
    assert "3 realizaciones" in capsys.readouterr().out
    assert (gold / ZARR_NAME).is_dir()
    for name in (BLOCK_TABLE, REALIZATIONS_TABLE, SUMMARY_TABLE):
        assert (gold / f"{name}.parquet").is_file()
    assert len(pd.read_parquet(gold / f"{BLOCK_TABLE}.parquet")) == len(block_model())
    assert (tmp_path / "reports" / REPORT_NAME).is_file()
