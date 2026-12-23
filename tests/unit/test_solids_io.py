"""Pruebas de la escritura de sólidos de dominio (`minetwin.geology.solids_io`)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.config import DomainsConfig, SolidsConfig, load_domains_config
from minetwin.geology.implicit import SolidsResult, build_solids
from minetwin.geology.solids_io import (
    CELLS_TABLE,
    REPORT_NAME,
    SOLIDS_DIR,
    TABLE,
    build_solids_report,
    main,
    solid_samples,
)
from minetwin.io.vtk import read_vtk_polydata
from tests.fixtures.excluded_hole import usable

CONFIG = SolidsConfig(
    cell_m=5.0,
    cap_m=20.0,
    mask_m=15.0,
    kernel="linear",
    neighbors=16,
    smoothing=0.0,
    folds=3,
    pad_m=0.0,
    mesh_smoothing=2,
)


def merged() -> pd.DataFrame:
    """`intervals_merged` mínimo: sondajes verticales, Marble arriba y Breccia abajo."""
    rows: list[tuple[str, float, float, float, float, float, str | None]] = []
    for i, (x, y) in enumerate((x, y) for x in range(0, 50, 10) for y in range(0, 50, 10)):
        for top in map(float, np.arange(0.0, 60.0, 2.0)):
            lith = "Marble" if top < 30 else "Breccia"
            rows.append((f"H{i:02d}", top, top + 2.0, x, y, 99.0 - top, lith))
    rows.append(("H00", 60.0, 62.0, 0, 0, 37.0, None))  # tramo ensayado sin litología
    return pd.DataFrame(
        rows, columns=["hole_id", "depth_from", "depth_to", "x_mid", "y_mid", "z_mid", "domain"]
    )


def _domains() -> DomainsConfig:
    root = Path(__file__).resolve().parents[2]
    return load_domains_config(root / "configs" / "domains.yaml")


def test_solid_samples_maps_estimation_domains_and_drops_unlogged() -> None:
    samples = solid_samples(merged(), _domains())
    assert set(samples["domain"]) == {"MB", "BX"}
    assert len(samples) == len(merged()) - 1


def test_report_has_method_table_and_disclaimer() -> None:
    samples = solid_samples(merged(), _domains())
    result = build_solids(samples, ["BX", "MB", "SK"], CONFIG, seed=1)
    text = build_solids_report(result, CONFIG)
    assert text.startswith("# Sólidos de dominio")
    assert "Ejercicio académico" in text
    assert "| BX |" in text
    assert "vecino más cercano" in text
    assert "SK" in text  # dominio sin muestras: aparece con volumen 0
    assert "sin muestras" in text


def test_report_flags_domains_below_the_baseline() -> None:
    samples = solid_samples(merged(), _domains())
    result = build_solids(samples, ["BX", "MB"], CONFIG, seed=1)
    summary = result.summary.copy()
    summary.loc[summary["domain"] == "BX", ["cv_accuracy", "nn_accuracy"]] = [0.30, 0.45]
    edited = SolidsResult(result.meshes, summary, result.overall, result.grid)
    text = build_solids_report(edited, CONFIG)
    assert "BX: el modelo acierta menos que el vecino más cercano" in text


def test_report_shows_balanced_accuracy_and_pads() -> None:
    samples = solid_samples(merged(), _domains())
    result = build_solids(samples, ["BX", "MB"], CONFIG, seed=1)
    text = build_solids_report(result, CONFIG)
    assert "25 plataformas" in text
    assert "balanceado" in text
    assert "en el promedio por dominio" in text


@pytest.mark.parametrize(
    ("model", "nearest", "expected"),
    [(0.60, 0.50, "supera"), (0.40, 0.50, "queda bajo"), (0.505, 0.50, "empata")],
)
def test_report_compares_with_the_baseline(model: float, nearest: float, expected: str) -> None:
    samples = solid_samples(merged(), _domains())
    result = build_solids(samples, ["BX", "MB"], CONFIG, seed=1)
    overall = {**result.overall, "cv_accuracy": model, "nn_accuracy": nearest}
    edited = SolidsResult(result.meshes, result.summary, overall, result.grid)
    assert f"Ponderado por metros, el modelo {expected} al vecino" in build_solids_report(
        edited, CONFIG
    )


def test_main_writes_table_vtk_and_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = Path(__file__).resolve().parents[2]
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    configs = tmp_path / "configs"
    configs.mkdir()
    for name in ("project.yaml", "domains.yaml"):
        (configs / name).write_text((root / "configs" / name).read_text(encoding="utf-8"), "utf-8")
    (configs / "solids.yaml").write_text(
        "cell_m: 5.0\ncap_m: 20.0\nmask_m: 15.0\nkernel: linear\nneighbors: 16\n"
        "smoothing: 0.0\nfolds: 3\npad_m: 0.0\nmesh_smoothing: 2\n",
        encoding="utf-8",
    )
    assert main(["--root", str(tmp_path)]) == 1
    assert "intervals_merged" in capsys.readouterr().err

    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    usable(merged()).to_parquet(gold / "intervals_merged.parquet")
    stale = gold / SOLIDS_DIR / "OLD.vtk"
    stale.parent.mkdir()
    stale.write_text("viejo", encoding="ascii")
    assert main(["--root", str(tmp_path)]) == 0
    assert "sólidos" in capsys.readouterr().out

    table = pd.read_parquet(gold / f"{TABLE}.parquet")
    assert list(table["domain"]) == ["BX", "SK", "MB", "QDP", "CL", "NR"]
    assert not stale.exists()  # se borran los sólidos de una corrida anterior
    bx = read_vtk_polydata(gold / SOLIDS_DIR / "BX.vtk")
    assert bx.n_faces == int(table.loc[table["domain"] == "BX", "faces"].iloc[0])
    assert not (gold / SOLIDS_DIR / "SK.vtk").exists()  # sin muestras, sin archivo
    assert (tmp_path / "reports" / REPORT_NAME).is_file()
    cells = pd.read_parquet(gold / f"{CELLS_TABLE}.parquet")
    assert len(cells) == int(table["cells"].sum())
    assert set(cells["domain"]) <= set(table["domain"])


def test_report_says_when_there_is_no_validation() -> None:
    samples = solid_samples(merged(), _domains())
    single = build_solids(samples[samples["hole_id"] == "H03"], ["BX", "MB"], CONFIG, seed=1)
    text = build_solids_report(single, CONFIG)
    assert "No hay plataformas ni muestras suficientes" in text
    assert "Acierto del modelo" not in text
