"""Pruebas de las métricas de contraste con los modelos del USGS (puras)."""

import math

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from minetwin.config import EdaConfig
from minetwin.geology.benchmark import (
    POSITION_COLUMNS,
    CutoffGrade,
    au_ag_ratio,
    capped_segments,
    deposit_type_grade,
    domain_reference_grades,
    global_declustering_weights,
    model_positions,
    percentile_rank,
)

EDA = EdaConfig.model_validate(
    {
        "elements": ["au_ppb", "ag_ppm"],
        "censored": {"factor": 0.5, "sensitivity_factors": [0.0, 0.5, 1.0]},
        "declustering": {"cell_sizes_m": [5, 10, 20], "n_offsets": 3, "anisotropy_z": 1.0},
        "capping": {"default_percentile": 99.0},
        "min_samples": 20,
        "upper_limit_ppm": 10000,
    }
)


def _merged(au_ppb: list[float], domains: list[str]) -> pd.DataFrame:
    n = len(au_ppb)
    return pd.DataFrame(
        {
            "hole_id": [f"H{i}" for i in range(n)],
            "domain": domains,
            "sample_id": [f"S{i}" for i in range(n)],
            "x_mid": np.arange(n, dtype=float) * 10.0,
            "y_mid": np.zeros(n),
            "z_mid": np.zeros(n),
            "length": np.ones(n),
            "au_ppb": au_ppb,
            "au_below_dl": [False] * n,
            "ag_ppm": [1.0] * n,
        }
    )


def _caps(
    effective: dict[str, bool], value_ppb: float, ag_ppm: float | None = None
) -> pd.DataFrame:
    caps = pd.DataFrame(
        {
            "domain": list(effective),
            "element": ["au_ppb"] * len(effective),
            "cap_effective": list(effective.values()),
            "cap_value": [value_ppb] * len(effective),
        }
    )
    if ag_ppm is None:
        return caps
    silver = caps.assign(element="ag_ppm", cap_value=ag_ppm)
    return pd.concat([caps, silver], ignore_index=True)


def test_percentile_rank_bounds() -> None:
    reference = [1.0, 2.0, 3.0, 4.0]
    assert percentile_rank(0.5, reference) == 0.0
    assert percentile_rank(9.0, reference) == 100.0
    assert percentile_rank(2.5, reference) == 50.0
    assert percentile_rank(2.5, [1.0, np.nan, 2.0, 3.0, 4.0]) == 50.0
    assert math.isnan(percentile_rank(float("nan"), reference))
    assert math.isnan(percentile_rank(1.0, []))


@given(
    st.lists(st.floats(0.01, 100), min_size=1, max_size=30),
    st.floats(0, 200),
    st.floats(0, 200),
)
def test_percentile_rank_monotonic(reference: list[float], a: float, b: float) -> None:
    low, high = sorted((a, b))
    assert percentile_rank(low, reference) <= percentile_rank(high, reference)


def test_capped_au_respects_cap_effective() -> None:
    merged = _merged([5000.0, 5000.0, 100.0], ["Breccia", "Skarn", "Skarn"])
    caps = _caps({"Breccia": True, "Skarn": False}, 2000.0)
    segments = capped_segments(merged, caps, factor=0.5, au_dl_ppb=5.0)
    assert segments["au_gpt"].tolist() == [2.0, 5.0, 0.1]
    assert segments["ag_gpt"].tolist() == [1.0, 1.0, 1.0]


def test_capped_segments_caps_silver_too() -> None:
    merged = _merged([100.0, 100.0, 100.0], ["Breccia", "Breccia", "Skarn"])
    merged["ag_ppm"] = [1901.0, 2.0, 1901.0]
    caps = _caps({"Breccia": True, "Skarn": False}, 2000.0, ag_ppm=14.2)
    segments = capped_segments(merged, caps, factor=0.5, au_dl_ppb=5.0)
    assert segments["ag_gpt"].tolist() == [14.2, 2.0, 1901.0]


def test_capped_au_imputes_censored() -> None:
    merged = _merged([2.5, 100.0], ["Skarn", "Skarn"])
    merged["au_below_dl"] = [True, False]
    segments = capped_segments(merged, _caps({"Skarn": False}, 1.0), factor=0.5, au_dl_ppb=5.0)
    assert segments["au_gpt"].tolist() == [0.0025, 0.1]


def test_deposit_type_grade_weighted() -> None:
    segments = pd.DataFrame(
        {"length": [1.0, 3.0, 2.0], "au_gpt": [1.0, 0.6, 0.1], "ag_gpt": [2.0, np.nan, 9.0]}
    )
    weights = np.array([1.0, 3.0, 2.0])
    grade = deposit_type_grade(segments, weights, cutoff_gpt=0.5)
    assert grade == CutoffGrade(
        cutoff_gpt=0.5, mean_au_gpt=0.7, mean_ag_gpt=2.0, metres=4.0, fraction_metres=4.0 / 6.0
    )


def test_deposit_type_grade_none_above_cutoff() -> None:
    segments = pd.DataFrame({"length": [1.0], "au_gpt": [0.1], "ag_gpt": [1.0]})
    grade = deposit_type_grade(segments, np.array([1.0]), cutoff_gpt=0.5)
    assert math.isnan(grade.mean_au_gpt)
    assert math.isnan(grade.mean_ag_gpt)
    assert grade.metres == 0.0
    assert grade.fraction_metres == 0.0


def test_global_declustering_uniform_grid_not_needed() -> None:
    # Ley constante: ninguna celda puede bajar la media ponderada por largo.
    merged = _merged([1000.0] * 40, ["Skarn"] * 40)
    segments = capped_segments(merged, _caps({"Skarn": False}, 1.0), factor=0.5, au_dl_ppb=5.0)
    weights, size = global_declustering_weights(segments, EDA)
    assert size is None
    np.testing.assert_allclose(weights, segments["length"].to_numpy())


def test_global_declustering_downweights_cluster() -> None:
    # 20 muestras de alta ley agrupadas en 1 m y 20 de baja ley espaciadas cada 10 m.
    x = np.concatenate([np.linspace(0, 1, 20), 100 + np.arange(20) * 10.0])
    au = [5000.0] * 20 + [100.0] * 20
    merged = _merged(au, ["Skarn"] * 40)
    merged["x_mid"] = x
    segments = capped_segments(merged, _caps({"Skarn": False}, 1.0), factor=0.5, au_dl_ppb=5.0)
    weights, size = global_declustering_weights(segments, EDA)
    assert size is not None
    assert weights[:20].sum() < weights[20:].sum()
    assert math.isclose(weights.sum(), 40.0)


def test_domain_reference_grades_are_declustered_and_capped() -> None:
    # Skarn: 20 muestras de alta ley agrupadas en 1 m y 20 de baja ley cada 10 m; tope 3000 ppb.
    # Breccia: 3 muestras (< min_samples) → sin desagrupar, pesos = largos.
    x = np.concatenate([np.linspace(0, 1, 20), 100 + np.arange(20) * 10.0, [0.0, 10.0, 20.0]])
    au = [5000.0] * 20 + [100.0] * 20 + [1000.0, 2000.0, 3000.0]
    merged = _merged(au, ["Skarn"] * 40 + ["Breccia"] * 3)
    merged["x_mid"] = x
    caps = _caps({"Skarn": True, "Breccia": False}, 3000.0)
    segments = capped_segments(merged, caps, factor=0.5, au_dl_ppb=5.0)
    ref = domain_reference_grades(segments, EDA)
    assert list(ref.columns) == ["domain", "au_gpt", "cell_size_m"]
    mean_by = dict(zip(ref["domain"], ref["au_gpt"].astype(float), strict=True))
    cell = dict(zip(ref["domain"], ref["cell_size_m"].astype(float), strict=True))
    plain_capped = (20 * 3.0 + 20 * 0.1) / 40
    assert mean_by["Skarn"] < plain_capped
    assert cell["Skarn"] in (5.0, 10.0, 20.0)
    assert mean_by["Breccia"] == pytest.approx(2.0)
    assert np.isnan(cell["Breccia"])


def test_au_ag_ratio_ignores_missing_silver() -> None:
    assert au_ag_ratio([8.0, 2.0, 5.0, 1.0], [4.0, np.nan, 0.0, 1.0]) == 1.5
    assert math.isnan(au_ag_ratio([1.0], [np.nan]))


def test_model_positions_shape() -> None:
    grade_a = {
        0.3: CutoffGrade(0.3, 1.0, 2.0, 10.0, 0.5),
        0.5: CutoffGrade(0.5, float("nan"), float("nan"), 0.0, 0.0),
    }
    grade_b = pd.DataFrame(
        {"domain": ["Breccia", "Skarn"], "au_gpt": [1.4, 0.4], "cell_size_m": [50.0, np.nan]}
    )
    models = ("au_skarn", "sediment_hosted", "sediment_hosted_carlin", "sediment_hosted_chinese")
    deposits = pd.DataFrame(
        {
            "deposit": [f"D{i}" for i in range(8)],
            "model": [m for m in models for _ in range(2)],
            "au_gpt": [8.0, 10.0, 2.0, 4.0, 1.0, 3.0, 4.0, 6.0],
            "ag_gpt": np.nan,
            "tonnage_mt": 1.0,
            "lists_as": pd.array([pd.NA] * 8, dtype="boolean"),
        }
    )
    positions = model_positions(grade_a, grade_b, deposits)
    assert tuple(positions.columns) == POSITION_COLUMNS
    assert len(positions) == 16
    row = positions[(positions["model"] == "sediment_hosted") & (positions["label"] == "0.3")]
    assert row[["kind", "au_gpt", "percentile", "n_deposits", "model_median_au_gpt"]].iloc[
        0
    ].tolist() == ["A", 1.0, 0.0, 2, 3.0]
    empty = positions[positions["label"] == "0.5"]
    assert empty["percentile"].isna().all()
    b = positions[(positions["model"] == "au_skarn") & (positions["label"] == "Breccia")]
    assert b["kind"].iloc[0] == "B"
