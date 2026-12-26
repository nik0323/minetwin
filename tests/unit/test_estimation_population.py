"""Los sondajes marcados como no aptos (Q12) no cambian ningún resultado de la estimación."""

import shutil
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.config import find_project_root
from minetwin.drillholes import compositing_io
from minetwin.drillholes.merged import estimation_intervals
from minetwin.economics.terrain_io import terrain_points
from minetwin.geology import contrast_io, domain_validation, solids_io
from minetwin.geostats import eda_io
from tests.fixtures.excluded_hole import EXCLUDED_HOLE, usable, with_excluded_hole
from tests.unit import (
    test_compositing_io,
    test_contrast_io,
    test_domain_validation,
    test_eda,
    test_solids_io,
)

ROOT = find_project_root(Path(__file__).parent)


def _eda_frame() -> pd.DataFrame:
    return test_eda.merged_fixture().assign(ag_ppm=1.0, cu_ppm=2.0)


def _repo(root: Path) -> Path:
    root.mkdir()
    (root / "pyproject.toml").touch()
    shutil.copytree(ROOT / "configs", root / "configs")
    (root / "data" / "03_gold").mkdir(parents=True)
    return root


def _composites_repo(root: Path) -> Path:
    gold = _repo(root) / "data" / "03_gold"
    traces = test_compositing_io.traces()
    twin = traces[traces["hole_id"] == "H1"].assign(hole_id=EXCLUDED_HOLE)
    pd.concat([traces, twin]).to_parquet(gold / "drillhole_traces.parquet")
    test_compositing_io.caps().to_parquet(gold / "grade_caps.parquet")
    return root


def _solids_repo(root: Path) -> Path:
    _repo(root)
    (root / "configs" / "solids.yaml").write_text(
        "cell_m: 5.0\ncap_m: 20.0\nmask_m: 15.0\nkernel: linear\nneighbors: 16\n"
        "smoothing: 0.0\nfolds: 3\npad_m: 0.0\nmesh_smoothing: 2\n",
        encoding="utf-8",
    )
    return root


def _contrast_repo(root: Path) -> Path:
    root.mkdir()
    return test_contrast_io._repo(root)


CASES = {
    "eda": (_repo, _eda_frame, eda_io.main),
    "contactos": (_repo, test_domain_validation._merged, domain_validation.main),
    "sólidos": (_solids_repo, test_solids_io.merged, solids_io.main),
    "compósitos": (_composites_repo, test_compositing_io.merged, compositing_io.main),
    "contraste": (_contrast_repo, test_contrast_io._merged, contrast_io.main),
}


def _outputs(
    root: Path,
    prepare: Callable[[Path], Path],
    merged: pd.DataFrame,
    main: Callable[[list[str]], int],
) -> dict[str, bytes]:
    """Bytes de todo lo que escribe `main` con `merged` como `intervals_merged`."""
    repo = prepare(root)
    source = repo / "data" / "03_gold" / "intervals_merged.parquet"
    merged.to_parquet(source)
    before = {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()}
    assert main(["--root", str(repo)]) == 0
    return {
        p.relative_to(repo).as_posix(): p.read_bytes()
        for p in sorted(repo.rglob("*"))
        if p.is_file() and before.get(p) != p.read_bytes()
    }


@pytest.mark.parametrize("case", CASES)
def test_excluded_holes_change_nothing(case: str, tmp_path: Path) -> None:
    prepare, frame, main = CASES[case]
    clean = _outputs(tmp_path / "a", prepare, usable(frame()), main)
    dirty = _outputs(tmp_path / "b", prepare, with_excluded_hole(frame()), main)
    assert len(clean) >= 2  # al menos una tabla y el reporte
    assert dirty == clean


@pytest.mark.parametrize("case", CASES)
def test_the_same_hole_would_matter_if_it_were_usable(case: str, tmp_path: Path) -> None:
    """El sondaje de prueba sirve: si se usara, los resultados cambiarían."""
    prepare, frame, main = CASES[case]
    clean = _outputs(tmp_path / "a", prepare, usable(frame()), main)
    everything = with_excluded_hole(frame()).assign(for_estimation=True)
    assert _outputs(tmp_path / "b", prepare, everything, main) != clean


@pytest.mark.parametrize("case", CASES)
def test_a_table_from_before_the_rule_is_an_error_with_a_way_out(
    case: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    prepare, frame, main = CASES[case]
    repo = prepare(tmp_path / "a")
    frame().to_parquet(repo / "data" / "03_gold" / "intervals_merged.parquet")
    assert main(["--root", str(repo)]) == 1
    assert "make pipeline" in capsys.readouterr().err


def test_estimation_intervals_keeps_the_usable_rows() -> None:
    merged = with_excluded_hole(test_solids_io.merged())
    kept = estimation_intervals(merged)
    assert EXCLUDED_HOLE not in set(kept["hole_id"])
    assert len(kept) == len(test_solids_io.merged())


def test_estimation_intervals_rejects_a_table_from_before_the_rule() -> None:
    with pytest.raises(ValueError, match="for_estimation"):
        estimation_intervals(test_solids_io.merged())


def test_the_terrain_ignores_the_collar_and_the_samples_of_excluded_holes() -> None:
    collars = pd.DataFrame(
        {
            "hole_id": ["A", "SIN-TRAMOS", "Q"],
            "x_m": [0.0, 10.0, 99.0],
            "y_m": [0.0, 20.0, 99.0],
            "z_msnm": [100.0, 110.0, 900.0],
        }
    )
    merged = pd.DataFrame(
        {
            "hole_id": ["A", "A", "Q"],
            "x_mid": [0.0, np.nan, 99.0],
            "y_mid": [0.0, 0.0, 99.0],
            "z_mid": [95.0, 90.0, 890.0],
            "for_estimation": [True, True, False],
        }
    )
    with pytest.raises(ValueError, match="make pipeline"):
        terrain_points(collars, merged.drop(columns="for_estimation"))
    pads, samples = terrain_points(collars, merged)
    assert pads.tolist() == [[0.0, 0.0, 100.0], [10.0, 20.0, 110.0]]
    assert samples.tolist() == [[0.0, 0.0, 95.0]]
