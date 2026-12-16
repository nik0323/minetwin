"""Modelos dbt gold sobre los datos reales (tarea 2.3). Se omite sin `data/` (p. ej. en CI)."""

from pathlib import Path

import duckdb
import pytest

from minetwin.config import find_project_root, load_project_config
from minetwin.io.dbt_runner import DBT_PROJECT_DIR_NAME, GOLD_DUCKDB_NAME, run_dbt

pytestmark = pytest.mark.integration

ROOT = find_project_root(Path(__file__).parent)
PATHS = load_project_config(ROOT / "configs" / "project.yaml").paths
SILVER = PATHS.resolve("silver", ROOT)
GOLD_PY = PATHS.resolve("gold", ROOT)

# Au ponderado por largo y por dominio (ppb, redondeado al entero). Coincidía con la auditoría §2.2
# hasta las decisiones del usuario del 2026-12-16: al conservar un duplicado de cada par Q6 y pasar
# 08QD-565 54.44–82.29 m a Breccia: Breccia 1498 → 1492, Skarn 474 → 473, Carbonates 168 → 166.
AUDIT_AU_PPB = {
    "Breccia": 1492,
    "Skarn": 473,
    "Fine-clastic": 324,
    "Marble": 254,
    "Carbonates": 166,
    "N.R": 100,
    "QDP": 68,
    "Coarse-clastic": 40,
}

requires_data = pytest.mark.skipif(
    not (SILVER / "silver.duckdb").is_file()
    or not (GOLD_PY / "intervals_merged.parquet").is_file(),
    reason="sin silver.duckdb o intervals_merged.parquet reales",
)


@pytest.fixture(scope="module")
def gold(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Construye gold en un directorio temporal con los Parquet reales copiados."""
    tmp = tmp_path_factory.mktemp("gold_real")
    for name in ("intervals_merged.parquet", "drillhole_traces.parquet"):
        (tmp / name).write_bytes((GOLD_PY / name).read_bytes())
    ok = run_dbt(
        ["build"],
        project_dir=ROOT / DBT_PROJECT_DIR_NAME,
        silver_dir=SILVER,
        gold_dir=tmp,
        target_path=tmp / "target",
    )
    assert ok
    return tmp


@requires_data
def test_domain_stats_reproduce_audit(gold: Path) -> None:
    with duckdb.connect(str(gold / GOLD_DUCKDB_NAME), read_only=True) as con:
        rows = con.execute("SELECT domain, au_ppb_wavg FROM domain_stats").fetchall()
    assert {d: round(au) for d, au in rows} == AUDIT_AU_PPB


@requires_data
def test_drillhole_summary_has_every_collar(gold: Path) -> None:
    with duckdb.connect(str(gold / GOLD_DUCKDB_NAME), read_only=True) as con:
        assert con.execute("SELECT count(*) FROM drillhole_summary").fetchone() == (264,)
