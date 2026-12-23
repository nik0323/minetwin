"""Los 17 sondajes de Q12 no llegan a la estimación con los datos reales (se omite sin datos)."""

from pathlib import Path

import pandas as pd
import pytest

from minetwin.config import find_project_root, load_composites_config, load_project_config

ROOT = find_project_root(Path(__file__).parent)
PATHS = load_project_config(ROOT / "configs" / "project.yaml").paths
COLLAR = PATHS.resolve("silver", ROOT) / "collar.parquet"
GOLD = PATHS.resolve("gold", ROOT)
COMPOSITES = load_composites_config(ROOT / "configs" / "composites.yaml")
TABLES = [GOLD / f"{COMPOSITES.table_name(length)}.parquet" for length in COMPOSITES.lengths_m]

pytestmark = pytest.mark.skipif(
    not all(p.is_file() for p in (COLLAR, GOLD / "intervals_merged.parquet", *TABLES)),
    reason="sin tablas silver y gold reales",
)


def test_suspect_holes_are_logged_but_not_estimated() -> None:
    collar = pd.read_parquet(COLLAR)
    suspect = set(collar.loc[collar["coord_quality"] == "suspect", "hole_id"])
    merged = pd.read_parquet(GOLD / "intervals_merged.parquet")
    assert len(suspect) == 17
    assert set(merged.loc[~merged["for_estimation"], "hole_id"]) == suspect
    for path in TABLES:
        holes = set(pd.read_parquet(path, columns=["hole_id"])["hole_id"])
        assert holes == set(collar["hole_id"]) - suspect
