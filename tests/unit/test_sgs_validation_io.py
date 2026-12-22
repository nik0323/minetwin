"""Pruebas de la validación de la SGS por dominio (`minetwin.geostats.sgs_validation_io`)."""

import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.config import SgsConfig, find_project_root, load_variography_config
from minetwin.geostats.sgs_validation_io import (
    HISTOGRAM_TABLE,
    REFERENCE,
    REPORT_NAME,
    SUMMARY_COLUMNS,
    SUMMARY_TABLE,
    VARIOGRAM_TABLE,
    SgsValidationResult,
    build_sgs_validation,
    build_sgs_validation_report,
    main,
)
from tests.unit.test_kriging_io import composites, config, declustering, models
from tests.unit.test_sgs_io import sgs_config
from tests.unit.test_validation_io import block_model

ROOT = find_project_root(Path(__file__).parent)


def experimental() -> pd.DataFrame:
    """Experimental de normal scores de los datos de A (solo dirección mayor, 3 clases)."""
    return pd.DataFrame(
        {
            "domain": "A",
            "variable": "au_ppb_cap_ns",
            "direction": "mayor",
            "lag": [0, 1, 2],
            "gamma": [0.3, 0.6, 0.8],
        }
    )


def validation_sgs_config() -> SgsConfig:
    base = sgs_config()
    validation = base.validation.model_copy(update={"realizations": 4, "sample_nodes": 200})
    return base.model_copy(update={"validation": validation})


def run(experimental_table: pd.DataFrame | None = None) -> SgsValidationResult:
    return build_sgs_validation(
        block_model(),
        composites(),
        models(),
        experimental() if experimental_table is None else experimental_table,
        config(),
        load_variography_config(ROOT / "configs" / "variography.yaml"),
        validation_sgs_config(),
        declustering(),
        seed=7,
    )


def test_histogram_has_reference_and_realizations_in_both_spaces() -> None:
    out = run()
    hist = out.histogram
    assert set(hist["space"]) == {"ns", "grade"}
    ns = hist[(hist["space"] == "ns")]
    reference = ns[ns["realization"] == REFERENCE].iloc[0]
    assert float(reference["mean"]) == 0.0
    assert float(reference["p90"]) == pytest.approx(1.2816, abs=1e-3)
    assert (ns["realization"] >= 0).sum() == 4
    grade = hist[(hist["space"] == "grade") & (hist["realization"] == REFERENCE)]
    assert float(grade["mean"].iloc[0]) > 0


def test_variogram_compares_simulation_model_and_data() -> None:
    out = run()
    v = out.variogram
    assert set(v["direction"]) == {"mayor", "menor", "vertical"}
    major = v[v["direction"] == "mayor"]
    assert major.loc[major["lag"] == 1, "gamma_data"].iloc[0] == 0.6
    assert v.loc[v["direction"] == "vertical", "gamma_data"].isna().all()


def test_summary_and_report() -> None:
    out = run()
    assert list(out.summary.columns) == list(SUMMARY_COLUMNS)
    row = out.summary.to_dict("records")[0]
    assert row["domain"] == "A"
    assert abs(float(row["ns_mean"])) < 0.6
    assert float(row["grade_mean_sim"]) > 0
    text = build_sgs_validation_report(out, validation_sgs_config())
    assert "Ejercicio académico" in text
    assert "| A |" in text


def test_report_flags_poor_reproduction() -> None:
    out = run()
    bad = out.summary.assign(
        ns_mean=0.4,
        ns_variance=1.6,
        variogram_error=0.5,
        grade_mean_sim=out.summary["grade_mean_nn"],
    )
    text = build_sgs_validation_report(
        SgsValidationResult(out.histogram, out.variogram, bad), validation_sgs_config()
    )
    assert "+0.40" in text
    assert "1.60" in text
    assert "0.50 de la meseta" in text
    assert "fuera del rango" not in text
    good = out.summary.assign(
        ns_mean=0.0,
        ns_variance=1.0,
        variogram_error=0.05,
        grade_mean_sim=300.0,
        grade_mean_nn=290.0,
        grade_mean_data=320.0,
    )
    for shifted in (200.0, 400.0):  # bajo o sobre las dos referencias, con más de 10 %
        off = good.assign(grade_mean_sim=shifted)
        assert "fuera del rango" in build_sgs_validation_report(
            SgsValidationResult(out.histogram, out.variogram, off), validation_sgs_config()
        )
    quiet = build_sgs_validation_report(
        SgsValidationResult(out.histogram, out.variogram, good), validation_sgs_config()
    )
    assert "Sin avisos" in quiet
    nan = out.summary.assign(grade_mean_data=np.nan)
    assert "| — |" in build_sgs_validation_report(
        SgsValidationResult(out.histogram, out.variogram, nan), validation_sgs_config()
    )


def test_without_models_tables_are_empty_with_columns() -> None:
    empty = build_sgs_validation(
        block_model(),
        composites(),
        models().iloc[:0],
        experimental(),
        config(),
        load_variography_config(ROOT / "configs" / "variography.yaml"),
        validation_sgs_config(),
        declustering(),
        seed=7,
    )
    assert empty.summary.empty
    assert "space" in empty.histogram.columns
    assert "gamma_data" in empty.variogram.columns


def test_main_writes_tables_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    configs = tmp_path / "configs"
    configs.mkdir()
    for name in ("project.yaml", "composites.yaml", "kriging.yaml", "variography.yaml", "eda.yaml"):
        shutil.copy(ROOT / "configs" / name, configs / name)
    (configs / "sgs.yaml").write_text(
        (ROOT / "configs" / "sgs.yaml")
        .read_text(encoding="utf-8")
        .replace("realizations: 10", "realizations: 2")
        .replace("sample_nodes: 20000", "sample_nodes: 100"),
        encoding="utf-8",
    )
    assert main(["--root", str(tmp_path)]) == 1
    assert "make kriging" in capsys.readouterr().err
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    block_model().to_parquet(gold / "block_model.parquet")
    composites().to_parquet(gold / "composites_2m.parquet")
    models().to_parquet(gold / "variogram_models.parquet")
    experimental().to_parquet(gold / "variogram_experimental.parquet")
    assert main(["--root", str(tmp_path)]) == 0
    assert "validación SGS" in capsys.readouterr().out
    for name in (HISTOGRAM_TABLE, VARIOGRAM_TABLE, SUMMARY_TABLE):
        assert (gold / f"{name}.parquet").is_file()
    assert (tmp_path / "reports" / REPORT_NAME).is_file()
