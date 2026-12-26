"""Orientación de los ejes de las coordenadas (ADR-047)."""

import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.drillholes.axis_check import (
    ELEMENTS,
    chance_test,
    compare_orientations,
    main,
    rotated,
)
from tests.fixtures.pipeline import ROOT


def deposit(crossed: bool) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Sondajes que se cruzan en un campo suave; `crossed`: con los ejes de la boca cambiados."""
    rng = np.random.default_rng(3)
    mouths = rng.uniform(0, 400, (60, 2))
    azimuth, along = rng.uniform(0, 2 * np.pi, 60), np.arange(0.0, 200.0, 4.0)
    rows = []
    for k, (mouth, a) in enumerate(zip(mouths, azimuth, strict=True)):
        flat = along[:, None] * 0.7 * np.array([np.sin(a), np.cos(a)])
        x, y = (mouth + flat).T
        z = -0.7 * along
        # Franjas en diagonal: un espejo o un giro las desordena.
        field = np.sin(x / 40 + y / 90) + np.cos(z / 50)
        start = mouth[::-1] if crossed else mouth
        rows.append(
            pd.DataFrame(
                {
                    "hole_id": f"S{k}",
                    "x_mid": start[0] + flat[:, 0],
                    "y_mid": start[1] + flat[:, 1],
                    "z_mid": z,
                    "depth_from": along,
                    "domain": np.where(field > 0, "A", "B"),
                    **dict.fromkeys(ELEMENTS, field),
                }
            )
        )
    start = mouths[:, ::-1] if crossed else mouths
    collars = pd.DataFrame(
        {"hole_id": [f"S{k}" for k in range(60)], "x": start[:, 0], "y": start[:, 1]}
    ).assign(coord_quality="ok")
    return pd.concat(rows, ignore_index=True), collars


@pytest.mark.parametrize("crossed", [False, True])
def test_the_true_orientation_agrees_best(crossed: bool) -> None:
    found = compare_orientations(*deposit(crossed))
    assert len(found) == 16
    best = found.iloc[int(found["au_ppb_cap"].argmin())]
    assert (bool(best["mirror"]), best["angle_deg"]) == (crossed, 0.0)
    assert found["same_rock"].max() == best["same_rock"]


def test_chance_rarely_beats_the_true_orientation() -> None:
    right = chance_test(*deposit(False), draws=19, seed=1)
    wrong = chance_test(*deposit(True), draws=19, seed=1)
    assert (right == 1 / 20).all()
    assert wrong["au_ppb_cap"] > 0.05


def test_rotations_and_mirror() -> None:
    offsets = np.array([[10.0, 0.0]])
    np.testing.assert_allclose(rotated(offsets, 90.0, False), [[0.0, 10.0]], atol=1e-12)
    np.testing.assert_allclose(rotated(offsets, 0.0, True), [[0.0, 10.0]], atol=1e-12)


def test_main_reports_the_current_orientation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").touch()
    (tmp_path / "configs").mkdir()
    for name in ("project.yaml", "composites.yaml"):
        shutil.copy(ROOT / "configs" / name, tmp_path / "configs" / name)
    assert main(["--root", str(tmp_path)]) == 1
    assert "make composites" in capsys.readouterr().err
    silver, gold = tmp_path / "data" / "02_silver", tmp_path / "data" / "03_gold"
    for folder in (silver, gold):
        folder.mkdir(parents=True)
    for crossed, code in ((False, 0), (True, 1)):
        composites, collars = deposit(crossed)
        composites.to_parquet(gold / "composites_2m.parquet")
        collars.to_parquet(silver / "collar.parquet")
        assert main(["--root", str(tmp_path)]) == code
