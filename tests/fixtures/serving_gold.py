"""Silver y gold mínimos para la capa de servicio: tres sondajes y 2 × 2 × 3 bloques."""

import json
import shutil
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from minetwin.economics.plan_io import CASE_BENCHES_TABLE, CASE_BLOCKS_TABLE
from minetwin.serving.frames import sources
from minetwin.serving.schema import load_info, serving, web_dataset, web_table
from tests.fixtures.pipeline import ROOT
from tests.unit.test_pit_io import economics, geomet
from tests.unit.test_plan_io import config as plan_config
from tests.unit.test_plan_io import result as plan_result

HOLES = ("05QD-1", "06QD-2", "08QD-3")


def _blocks() -> pd.DataFrame:
    """Bloques de 10 × 10 × 5 m; el último no tiene ley."""
    index = pd.DataFrame(list(product(range(2), range(2), range(3))), columns=["i", "j", "k"])
    out = index.assign(
        x=1005.0 + 10 * index["i"],
        y=2005.0 + 10 * index["j"],
        z=102.5 + 5 * index["k"],
        domain=np.where(index["i"] == 0, "BX", "MB"),
        au_ppb_ok=100.0 * np.arange(1, 13),
    )
    out.loc[11, "au_ppb_ok"] = np.nan
    return out


def _tables() -> dict[str, pd.DataFrame]:
    blocks = _blocks()
    index = blocks[["i", "j", "k"]]
    known = index.iloc[:11]
    ley = blocks["au_ppb_ok"].iloc[:11]
    composites = pd.DataFrame(
        {
            "hole_id": ["05QD-1", "05QD-1", "06QD-2"],
            "domain": ["BX", "MB", "MB"],
            "depth_from": [0.0, 2.0, 0.0],
            "depth_to": [2.0, 4.0, 2.0],
            "x_mid": [1000.0, 1000.0, 1100.0],
            "y_mid": [2000.0, 2000.0, 2100.0],
            "z_mid": [149.0, 147.0, 149.0],
            "au_ppb": [2500.0, np.nan, 300.0],
            "au_ppb_cap": [2000.0, np.nan, 300.0],
            "estimable": True,
            **{f"{e}_ppm": [1.0, 2.0, 3.0] for e in ("ag", "as", "cu", "zn")},
        }
    )
    metrics = {
        f"{quantity}_{statistic}": 1.0
        for quantity in ("tonnes", "grade_gpt", "ounces")
        for statistic in ("p10", "p50", "p90", "ok")
    }
    resources = pd.DataFrame(
        [
            {"domain": d, "category": c, "cutoff_gpt": cut, **metrics}
            for d in ("BX", "TOTAL")
            for c in ("Indicado", "Inferido")
            for cut in (0.0, 0.3, 1.0)
        ]
    )
    resources.loc[0, "grade_gpt_p50"] = np.nan
    out = plan_result()
    return {
        "collar": pd.DataFrame(
            {
                "hole_id": HOLES,
                "campaign": pd.array([2005, 2006, 2008], dtype="Int64"),
                "hole_type": "QD",
                "x": [1000.0, 1100.0, 1200.0],
                "y": [2000.0, 2100.0, 2200.0],
                "z": 150.0,
            }
        ),
        "viewer_collars": pd.DataFrame(
            {
                "hole_id": HOLES[:2],
                "max_depth_m": [4.0, 2.0],
                "au_ppb_wavg": [2500.0, 300.0],
                "main_domain": ["Breccia", None],
            }
        ),
        "drillhole_traces": pd.DataFrame(
            {
                "hole_id": ["05QD-1", "05QD-1", "06QD-2"],
                "depth": [0.0, 4.0, 0.0],
                "x": [1000.0, 1000.0, 1100.0],
                "y": [2000.0, 2000.0, 2100.0],
                "z": [150.0, 146.0, 150.0],
                "azimuth": 0.0,
                "dip": -90.0,
            }
        ),
        "intervals_merged": pd.DataFrame(
            {
                "hole_id": ["05QD-1", "05QD-1", "06QD-2"],
                "depth_from": [0.0, 2.0, 0.0],
                "depth_to": [2.0, 4.0, 2.0],
                "sample_id": ["S1", None, 'raro, con "comillas"'],
                "au_ppb": [2500.0, np.nan, 300.0],
                "au_below_dl": pd.array([False, None, False], dtype="boolean"),
                **{f"{e}_ppm": [1.0, np.nan, 3.0] for e in ("ag", "as", "cu", "zn")},
                "rock_type": ["MRBX", "QDP", "QDP"],
                "domain": ["Breccia", "QDP", ""],
            }
        ),
        "composites_2m": composites,
        "variogram_models": pd.DataFrame(
            {
                "domain": ["BX"],
                "variable": ["au_ppb_cap"],
                "n": [2],
                "variance": [4.0],
                "model_json": [json.dumps({"nugget": 1.0, "structures": []})],
            }
        ),
        "variogram_experimental": pd.DataFrame(
            {
                "domain": "BX",
                "variable": "au_ppb_cap",
                "direction": ["omni", "omni"],
                "lag": [1, 0],
                "mean_distance_m": [20.0, 5.0],
                "gamma": [3.0, np.nan],
                "n_pairs": [40, 0],
            }
        ),
        "block_model": blocks,
        "block_model_summary": pd.DataFrame(
            {
                "domain": ["BX", "MB"],
                "blocks": 6,
                "estimated_blocks": [6, 5],
                "volume_m3": 3000.0,
                "composites": [1, 2],
                "declustered_mean": [2500.0, np.nan],
                "ok_mean": [350.0, 900.0],
            }
        ),
        "block_model_sgs_summary": known.assign(
            mean=ley, p10=ley / 2, p50=ley, p90=ley * 2, prob_above_cutoff=0.5
        ),
        "block_class": known.assign(category="Inferido", tonnes=1325.0, above_terrain=False),
        "block_geomet": known.assign(as_ppm=200.0, recovery=0.9, penalty_usd_t=1.5),
        "block_value": index.assign(margin_sgs_usd_t=5.0, pit_sgs=True),
        "grade_tonnage_summary": resources,
        "npv_distribution": out.distribution,
        "plan_summary": out.summary,
        CASE_BLOCKS_TABLE: out.case_blocks,
        CASE_BENCHES_TABLE: out.case_benches,
    }


def check_frames(frames: dict[str, pd.DataFrame]) -> None:
    """Las tablas cumplen el esquema: columnas, obligatorias con dato y clave sin repetir."""
    others = (load_info, web_dataset, web_table)
    tables = {t.name: t for t in serving.sorted_tables if t not in others}
    assert set(frames) == set(tables)
    for name, table in tables.items():
        assert {c.name for c in table.columns} <= set(frames[name].columns), name
        for column in table.columns:
            if not column.nullable:
                assert frames[name][column.name].notna().all(), f"{name}.{column.name}"
        assert not frames[name].duplicated([c.name for c in table.primary_key]).any(), name


def make_serving_project(root: Path) -> Path:
    """Escribe los `configs/` y las tablas que lee `minetwin.serving.frames`."""
    (root / "pyproject.toml").touch()
    shutil.copytree(ROOT / "configs", root / "configs")
    # Las tablas de casos salen de un cuerpo sintético con su propia configuración.
    for name, model in (
        ("economics", economics()),
        ("geomet", geomet()),
        ("mine_plan", plan_config()),
    ):
        text = yaml.safe_dump(model.model_dump(mode="json"), allow_unicode=True)
        (root / "configs" / f"{name}.yaml").write_text(text, encoding="utf-8")
    files, tables = sources(root), _tables()
    assert set(files) == set(tables)
    for name, path in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        tables[name].to_parquet(path, index=False)
    return root
