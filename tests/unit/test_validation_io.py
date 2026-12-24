"""Pruebas de las tablas y el reporte de validación (`minetwin.geostats.validation_io`)."""

import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.block_model.grid import blocks_from_cells
from minetwin.config import ValidationConfig, find_project_root, load_validation_config
from minetwin.geostats.kriging_io import estimate_domains
from minetwin.geostats.validation_io import (
    CROSSVAL_TABLE,
    GLOBAL_TABLE,
    QKNA_TABLE,
    REPORT_NAME,
    SUMMARY_TABLE,
    SWATHS_TABLE,
    ValidationResult,
    build_validation,
    build_validation_report,
    main,
)
from tests.unit.test_kriging_io import cells, composites, config, declustering, models

ROOT = find_project_root(Path(__file__).parent)


def validation_config() -> ValidationConfig:
    base = load_validation_config(ROOT / "configs" / "validation.yaml")
    swaths = base.swaths.model_copy(
        update={"width_horizontal_m": 20.0, "width_vertical_m": 10.0, "min_blocks": 4}
    )
    qkna = base.qkna.model_copy(update={"blocks_per_domain": 10, "max_samples": (8, 24)})
    resampling = base.resampling.model_copy(update={"draws": 10})
    return base.model_copy(update={"swaths": swaths, "qkna": qkna, "resampling": resampling})


def block_model() -> pd.DataFrame:
    _, blocks = blocks_from_cells(cells(), 20.0, (10.0, 10.0, 5.0))
    out, _ = estimate_domains(composites(), models(), blocks, config(), declustering())
    return out


def result() -> ValidationResult:
    _, summary = estimate_domains(
        composites(),
        models(),
        blocks_from_cells(cells(), 20.0, (10.0, 10.0, 5.0))[1],
        config(),
        declustering(),
    )
    return build_validation(
        block_model(), summary, composites(), models(), config(), validation_config(), seed=7
    )


def test_global_check_compares_ok_with_nearest_neighbour() -> None:
    out = result()
    table = out.global_check.set_index("domain")
    assert list(table.index) == ["A"]  # B no tiene bloques estimados
    row = table.loc["A"]
    blocks = block_model()
    a = blocks[blocks["domain"] == "A"]
    assert row["ok_mean"] == pytest.approx(a["au_ppb_ok"].mean())
    assert row["difference"] == pytest.approx(row["ok_mean"] / row["nn_mean"] - 1)
    assert row["variance_ratio"] < 1  # el OK suaviza
    assert row["declustered_mean"] > 0
    assert row["difference_low"] < row["difference"] < row["difference_high"]


def test_no_sampling_interval_with_few_pads() -> None:
    few = validation_config()
    few = few.model_copy(
        update={"resampling": few.resampling.model_copy(update={"min_groups": 1000})}
    )
    _, summary = estimate_domains(
        composites(),
        models(),
        blocks_from_cells(cells(), 20.0, (10.0, 10.0, 5.0))[1],
        config(),
        declustering(),
    )
    out = build_validation(block_model(), summary, composites(), models(), config(), few, seed=7)
    assert np.isnan(out.global_check["difference_low"]).all()
    text = build_validation_report(out, few, config())
    assert "P5–P95:" not in text.split("## Avisos")[1]


def test_swaths_cover_the_three_axes() -> None:
    swaths = result().swaths
    assert set(swaths["axis"]) == {"x", "y", "z"}
    assert (swaths["blocks"] >= 4).all()
    x = swaths[swaths["axis"] == "x"].sort_values("band_center")
    # La ley crece al este en compósitos, NN y OK.
    assert x["ok_mean"].is_monotonic_increasing
    assert x["composite_mean"].is_monotonic_increasing


def test_cross_validation_by_hole_and_pad() -> None:
    out = result()
    assert set(out.crossval["scheme"]) == {"hole", "pad"}
    hole = out.crossval[out.crossval["scheme"] == "hole"]
    assert len(hole) == 500  # los compósitos estimables de A
    assert hole["estimate"].notna().all()
    rows = {r["scheme"]: r for r in out.crossval_summary.to_dict("records")}
    assert rows["hole"]["n"] == 500
    assert float(rows["hole"]["correlation"]) > 0.8  # la tendencia es fuerte
    # Sondajes a 20 m: cada plataforma de 15 m es un sondaje y los dos esquemas coinciden.
    assert float(rows["hole"]["rmse"]) == pytest.approx(float(rows["pad"]["rmse"]))


def test_qkna_has_one_row_per_neighbourhood() -> None:
    qkna = result().qkna
    assert list(qkna["max_samples"]) == [8, 24]
    assert (qkna["domain"] == "A").all()
    assert (qkna["blocks"] == 10).all()


def test_report_has_all_validations_and_disclaimer() -> None:
    text = build_validation_report(result(), validation_config(), config())
    assert "Ejercicio académico" in text
    for heading in ("Global", "Swath", "Validación cruzada", "QKNA", "Avisos"):
        assert heading in text
    assert "| A |" in text


def test_report_flags_biases_and_poor_cross_validation() -> None:
    out = result()
    biased = out.global_check.assign(difference=0.2, difference_low=0.1, difference_high=0.3)
    poor = out.crossval_summary.assign(slope=0.5, z_variance=2.5, skill=-0.04)
    edited = ValidationResult(biased, out.swaths, out.crossval, poor, out.qkna)
    text = build_validation_report(edited, validation_config(), config())
    assert "+20 %" in text
    assert "pendiente 0.50" in text
    assert "varianza del error estandarizado 2.50" in text
    assert "el muestreo solo no la explica (P5–P95: +10 a +30 %)" in text
    assert "no le gana a la media de los demás datos (-4 %)" in text
    noise = biased.assign(difference_low=-0.1)
    edited = ValidationResult(noise, out.swaths, out.crossval, poor, out.qkna)
    text = build_validation_report(edited, validation_config(), config())
    assert "no concluyente (P5–P95: -10 a +30 %)" in text


def test_main_writes_tables_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    configs = tmp_path / "configs"
    configs.mkdir()
    for name in ("project.yaml", "composites.yaml", "kriging.yaml", "validation.yaml"):
        shutil.copy(ROOT / "configs" / name, configs / name)
    assert main(["--root", str(tmp_path)]) == 1
    assert "make kriging" in capsys.readouterr().err
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    _, summary = estimate_domains(
        composites(),
        models(),
        blocks_from_cells(cells(), 20.0, (10.0, 10.0, 5.0))[1],
        config(),
        declustering(),
    )
    block_model().to_parquet(gold / "block_model.parquet")
    summary.to_parquet(gold / "block_model_summary.parquet")
    composites().to_parquet(gold / "composites_2m.parquet")
    models().to_parquet(gold / "variogram_models.parquet")
    assert main(["--root", str(tmp_path)]) == 0
    assert "validación" in capsys.readouterr().out
    for name in (GLOBAL_TABLE, SWATHS_TABLE, CROSSVAL_TABLE, SUMMARY_TABLE, QKNA_TABLE):
        assert (gold / f"{name}.parquet").is_file()
    assert (tmp_path / "reports" / REPORT_NAME).is_file()


def test_without_models_tables_are_empty_with_columns() -> None:
    _, summary = estimate_domains(
        composites(),
        models(),
        blocks_from_cells(cells(), 20.0, (10.0, 10.0, 5.0))[1],
        config(),
        declustering(),
    )
    empty = build_validation(
        block_model(), summary, composites(), models().iloc[:0], config(), validation_config(), 7
    )
    assert empty.global_check.empty
    assert "difference" in empty.global_check.columns
    assert empty.swaths.empty
    assert "axis" in empty.swaths.columns
    assert empty.qkna.empty
    assert "Sin avisos" in build_validation_report(empty, validation_config(), config())


def test_report_flags_a_better_neighbourhood_and_missing_values() -> None:
    out = result()
    qkna = out.qkna.copy()
    qkna.loc[qkna["max_samples"] == 8, "mean_efficiency"] = 0.9
    qkna.loc[qkna["max_samples"] == 24, "mean_efficiency"] = 0.5
    no_decluster = out.global_check.assign(declustered_mean=np.nan)
    edited = ValidationResult(no_decluster, out.swaths, out.crossval, out.crossval_summary, qkna)
    text = build_validation_report(edited, validation_config(), config())
    assert "mejora la eficiencia media en 0.40 con 8 muestras" in text
    assert "| — |" in text
    # Si el vecindario usado no está en la curva, no se compara.
    other = config().model_copy(
        update={"search": config().search.model_copy(update={"max_samples": 30})}
    )
    assert "mejora la eficiencia" not in build_validation_report(edited, validation_config(), other)


def test_report_is_quiet_for_a_well_calibrated_cross_validation() -> None:
    out = result()
    good = out.crossval_summary.assign(slope=1.0, z_variance=1.0)
    edited = ValidationResult(out.global_check, out.swaths, out.crossval, good, out.qkna)
    text = build_validation_report(edited, validation_config(), config())
    assert "pendiente 1.00" not in text
    assert "error estandarizado" not in text.split("## Avisos")[1]
