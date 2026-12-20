"""Pruebas de las tablas y el reporte de variografía (`minetwin.geostats.variography_io`)."""

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.config import VariographyConfig, find_project_root, load_variography_config
from minetwin.geostats.variography import Structure, VariogramModel
from minetwin.geostats.variography_io import (
    EXPERIMENTAL_TABLE,
    MAPS_TABLE,
    MODELS_TABLE,
    REPORT_NAME,
    DomainVariography,
    build_variography,
    build_variography_report,
    fit_error,
    main,
    review_notes,
    tables,
)

ROOT = find_project_root(Path(__file__).parent)


def composites() -> pd.DataFrame:
    """Sondajes verticales cada 20 m en dos dominios.

    A tiene 400 compósitos y una ley que cambia solo hacia el este (continua hacia el norte); B
    tiene 40 y se omite por tener pocos.
    """
    rows: list[tuple[str, float, float, str, float, float, float, float]] = []
    rng = np.random.default_rng(5)
    hole = 0
    for x in range(0, 200, 20):
        for y in range(0, 80, 20):
            hole += 1
            for k in range(10):
                top = 2.0 * k
                au = 500 + 400 * np.sin(x / 40) + 50 * rng.normal()
                rows.append((f"H{hole:02d}", top, top + 2, "A", x, y, 100 - top - 1, au))
    for k in range(40):
        rows.append(("HB", 2.0 * k, 2.0 * k + 2, "B", 500.0, 500.0, 100 - 2.0 * k - 1, 10.0))
    frame = pd.DataFrame(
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
        ],
    )
    frame["estimable"] = True
    return frame


def config() -> VariographyConfig:
    return load_variography_config(ROOT / "configs" / "variography.yaml")


def test_build_variography_models_domains_with_enough_samples() -> None:
    results = build_variography(composites(), config())
    assert [(r.domain, r.variable) for r in results] == [
        ("A", "au_ppb_cap"),
        ("A", "au_ppb_cap_ns"),
    ]
    grade, ns = results
    # La ley cambia solo hacia el este: la dirección mayor es la norte (0°), en las dos variables.
    assert ns.model.azimuth_deg == 0.0
    assert grade.model.azimuth_deg == ns.model.azimuth_deg
    assert grade.model.total_sill == pytest.approx(grade.variance)
    assert set(grade.experimental["direction"]) == {"omni", "mayor", "menor", "vertical", "sondaje"}
    assert 0 <= fit_error(ns) < 1  # campo sinusoidal: efecto agujero que la esférica no sigue


def test_tables_and_report() -> None:
    results = build_variography(composites(), config())
    experimental, maps, models = tables(results)
    assert list(experimental.columns[:3]) == ["domain", "variable", "direction"]
    assert list(maps.columns[:2]) == ["domain", "variable"]
    model = VariogramModel.from_dict(json.loads(models["model_json"].iloc[0]))
    assert model == results[0].model
    text = build_variography_report(results, config())
    assert text.startswith("# Variografía")
    assert "Ejercicio académico" in text
    assert "| A | `au_ppb_cap` |" in text
    assert "scikit-gstat" in text


def test_fit_error_without_classes_is_nan() -> None:
    result = build_variography(composites(), config())[0]
    empty = DomainVariography(
        result.domain,
        result.variable,
        result.n,
        result.variance,
        result.experimental.iloc[0:0],
        result.variogram_map,
        result.model,
        result.azimuth_scores,
    )
    assert np.isnan(fit_error(empty))


def test_main_writes_tables_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    configs = tmp_path / "configs"
    configs.mkdir()
    for name in ("project.yaml", "composites.yaml", "variography.yaml"):
        shutil.copy(ROOT / "configs" / name, configs / name)
    assert main(["--root", str(tmp_path)]) == 1
    assert "make composites" in capsys.readouterr().err
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    composites().to_parquet(gold / "composites_2m.parquet")
    assert main(["--root", str(tmp_path)]) == 0
    assert "1 dominios (A)" in capsys.readouterr().out
    for name in (EXPERIMENTAL_TABLE, MAPS_TABLE, MODELS_TABLE):
        assert (gold / f"{name}.parquet").is_file()
    assert (tmp_path / "reports" / REPORT_NAME).is_file()


def test_without_modelable_domains_tables_are_empty_with_columns() -> None:
    few = composites()
    results = build_variography(few[few["domain"] == "B"], config())
    assert results == []
    experimental, maps, models = tables(results)
    assert experimental.empty
    assert "gamma" in experimental.columns
    assert list(models.columns[:2]) == ["domain", "variable"]
    assert maps.empty
    assert "Modelos" in build_variography_report(results, config())


def test_review_notes_flag_ranges_at_the_limit_and_poor_fits() -> None:
    result = build_variography(composites(), config())[1]
    capped = VariogramModel(
        result.model.nugget,
        (Structure(result.variance - result.model.nugget, 300.0, 300.0, 300.0),),
        0.0,
    )
    flagged = DomainVariography(
        result.domain,
        result.variable,
        result.n,
        result.variance,
        result.experimental,
        result.variogram_map,
        capped,
        result.azimuth_scores,
    )
    notes = review_notes([flagged], config())
    assert any("mayor, menor, vertical en el tope" in n for n in notes)
    assert any("ajuste pobre" in n for n in notes)
    assert review_notes([], config()) == ["- Sin avisos."]
    quiet = DomainVariography(
        result.domain,
        result.variable,
        result.n,
        result.variance,
        result.experimental.iloc[0:0],  # sin clases: no hay error que medir
        result.variogram_map,
        VariogramModel(0.1, (Structure(0.9, 50.0, 40.0, 20.0),), 0.0),
        result.azimuth_scores,
    )
    assert review_notes([quiet], config()) == ["- Sin avisos."]
