"""EDA por dominio: estadísticas, desagrupamiento, topes, censurados y correlaciones (tarea 2.4)."""

from collections.abc import Hashable
from typing import Any

import numpy as np
import pandas as pd
import pytest

from minetwin.config import (
    CappingConfig,
    CensoredConfig,
    DeclusteringConfig,
    EdaConfig,
)
from minetwin.geostats.eda import BASES, EdaResult, build_eda

# Límite de detección de Au del fixture (ppb): las 4 censuradas de Breccia (10 ppb) → 5 ppb.
DL = 10.0

CONFIG = EdaConfig(
    elements=("au_ppb", "as_ppm", "zn_ppm"),
    censored=CensoredConfig(factor=0.5, sensitivity_factors=(0.0, 0.5, 1.0)),
    declustering=DeclusteringConfig(
        cell_sizes_m=(5.0, 50.0, 1000.0), n_offsets=2, anisotropy_z=1.0
    ),
    capping=CappingConfig(default_percentile=99.0, percentile_by_domain={"Skarn": 95.0}),
    min_samples=20,
    upper_limit_ppm=10_000.0,
)


def merged_fixture() -> pd.DataFrame:
    """Breccia: 200 muestras de 10 ppb (4 censuradas) y una de 1000; Skarn: 30; QDP: 5."""
    rows = []
    for i in range(200):
        au = 1000.0 if i == 199 else 10.0
        censored = i < 4
        rows.append(
            ("H1", "Breccia", float(i), 0.0, au, censored, 2 * au * (0.5 if censored else 1))
        )
    for i in range(30):
        rows.append(("H2", "Skarn", 500.0 + 10 * i, 0.0, 5.0 + i, False, 1.0 + (i % 7)))
    for i in range(5):
        rows.append(("H3", "QDP", 900.0, float(i), 7.0, False, 3.0))
    frame = pd.DataFrame(
        rows, columns=["hole_id", "domain", "x_mid", "y_mid", "au_ppb", "au_below_dl", "as_ppm"]
    )
    frame["z_mid"] = 2000.0
    frame["length"] = 2.0
    frame["sample_id"] = [f"S{i}" for i in range(len(frame))]
    frame["zn_ppm"] = np.nan
    extra = pd.DataFrame(
        {
            # sin ensayo y sin dominio: quedan fuera
            "hole_id": ["H1", "H2"],
            "domain": ["Breccia", None],
            "x_mid": [0.0, 0.0],
            "y_mid": [0.0, 0.0],
            "z_mid": [2000.0, 2000.0],
            "length": [1.0, 1.0],
            "sample_id": [None, "S999"],
            "au_ppb": [np.nan, 99999.0],
            "au_below_dl": [pd.NA, False],
            "as_ppm": [np.nan, 1.0],
            "zn_ppm": [np.nan, np.nan],
        }
    )
    return pd.concat([frame, extra], ignore_index=True)


def index(df: pd.DataFrame, *keys: str) -> dict[tuple[Any, ...], dict[Hashable, Any]]:
    """Filas de `df` como diccionarios, indexadas por las columnas `keys`."""
    return {tuple(r[k] for k in keys): r for r in df.to_dict("records")}


@pytest.fixture(scope="module")
def result() -> EdaResult:
    return build_eda(merged_fixture(), CONFIG, DL)


def test_stats_have_every_basis_for_large_domains(result: EdaResult) -> None:
    breccia = result.stats[
        (result.stats["domain"] == "Breccia") & (result.stats["element"] == "au_ppb")
    ]
    assert set(breccia["basis"]) == set(BASES)
    qdp = result.stats[result.stats["domain"] == "QDP"]
    assert set(qdp["basis"]) == {"raw"}


def test_raw_stats_exclude_segments_without_assay_or_domain(result: EdaResult) -> None:
    raw = index(result.stats, "domain", "element", "basis")
    assert raw[("Skarn", "au_ppb", "raw")]["n"] == 30
    assert raw[("Breccia", "au_ppb", "raw")]["n"] == 200
    assert result.stats["max"].max() < 99999.0


def test_raw_au_mean_imputes_censored(result: EdaResult) -> None:
    breccia = index(result.stats, "domain", "element", "basis")[("Breccia", "au_ppb", "raw")]
    au = np.r_[np.full(199, 10.0), 1000.0]
    au[:4] *= 0.5
    assert breccia["mean"] == pytest.approx(au.mean())
    assert breccia["total_weight_m"] == pytest.approx(400.0)


def test_all_null_element_is_skipped(result: EdaResult) -> None:
    assert "zn_ppm" not in set(result.stats["element"])


def test_caps_follow_parrish_and_domain_percentile(result: EdaResult) -> None:
    caps = index(result.caps, "domain", "element")
    breccia = caps[("Breccia", "au_ppb")]
    assert bool(breccia["cap_needed"])
    assert float(breccia["percentile"]) == 99.0
    assert int(breccia["n_capped"]) == 1
    assert 0 < float(breccia["metal_removed_pct"]) < 100
    skarn = caps[("Skarn", "au_ppb")]
    assert float(skarn["percentile"]) == 95.0
    assert not bool(skarn["cap_needed"])
    assert np.isnan(float(skarn["cap_value"]))
    assert "QDP" not in set(result.caps["domain"])


def test_capped_stats_use_the_cap(result: EdaResult) -> None:
    stats = index(result.stats, "domain", "element", "basis")
    cap = index(result.caps, "domain", "element")[("Breccia", "au_ppb")]["cap_value"]
    assert stats[("Breccia", "au_ppb", "capped")]["max"] == pytest.approx(cap)
    assert (
        stats[("Breccia", "au_ppb", "capped")]["mean"] < stats[("Breccia", "au_ppb", "raw")]["mean"]
    )


def test_declustering_curve_marks_optimal_size_unless_not_needed(result: EdaResult) -> None:
    curve = result.declustering
    assert set(curve["domain"]) == {"Breccia", "Skarn"}
    assert len(curve) == 2 * len(CONFIG.declustering.cell_sizes_m)
    for _, block in curve.groupby("domain"):
        (status,) = set(block["status"])
        assert status in {"applied", "edge", "not_needed"}
        assert block["optimal"].sum() == (0 if status == "not_needed" else 1)


def _domain(name: str, xs: np.ndarray, au: np.ndarray) -> pd.DataFrame:
    n = len(xs)
    return pd.DataFrame(
        {
            "hole_id": "HX",
            "domain": name,
            "x_mid": xs,
            "y_mid": 0.0,
            "z_mid": 2000.0,
            "length": 2.0,
            "sample_id": [f"{name}{i}" for i in range(n)],
            "au_ppb": au,
            "au_below_dl": False,
            "as_ppm": np.nan,
            "zn_ppm": np.nan,
        }
    )


def _curve_status(frame: pd.DataFrame) -> str:
    result = build_eda(frame, CONFIG, DL)
    return str(result.declustering["status"].iloc[0])


def test_declustering_applied_when_high_grades_are_clustered() -> None:
    xs = np.r_[np.linspace(0, 4, 30), np.linspace(100, 900, 10)]
    au = np.r_[np.full(30, 100.0), np.full(10, 1.0)]
    assert _curve_status(_domain("Breccia", xs, au)) == "applied"


def test_declustering_not_needed_when_low_grades_are_clustered() -> None:
    xs = np.r_[np.linspace(0, 4, 30), np.linspace(100, 900, 10)]
    au = np.r_[np.full(30, 1.0), np.full(10, 100.0)]
    frame = _domain("Carbonates", xs, au)
    result = build_eda(frame, CONFIG, DL)
    assert set(result.declustering["status"]) == {"not_needed"}
    stats = index(result.stats, "domain", "element", "basis")
    declustered = stats[("Carbonates", "au_ppb", "declustered")]
    raw = stats[("Carbonates", "au_ppb", "raw")]
    assert declustered["mean"] == pytest.approx(raw["mean"])


def test_declustering_edge_when_optimum_is_the_largest_size() -> None:
    config = CONFIG.model_copy(
        update={
            "declustering": DeclusteringConfig(
                cell_sizes_m=(1.0, 2.0), n_offsets=1, anisotropy_z=1.0
            )
        }
    )
    xs = np.r_[np.linspace(0, 4, 30), np.linspace(100, 900, 10)]
    au = np.r_[np.full(30, 100.0), np.full(10, 1.0)]
    result = build_eda(_domain("Breccia", xs, au), config, DL)
    assert set(result.declustering["status"]) == {"edge"}


def test_declustered_weights_use_only_rows_with_the_element(result: EdaResult) -> None:
    merged = merged_fixture()
    breccia = merged.index[merged["domain"] == "Breccia"]
    merged.loc[breccia[::2], "as_ppm"] = np.nan  # As en la mitad de las muestras
    stats = index(build_eda(merged, CONFIG, DL).stats, "domain", "element", "basis")
    raw = stats[("Breccia", "as_ppm", "raw")]["total_weight_m"]
    assert stats[("Breccia", "as_ppm", "declustered")]["total_weight_m"] == pytest.approx(raw)


def test_declustering_needs_enough_au_values() -> None:
    xs = np.linspace(0, 100, 40)
    au = np.r_[np.full(5, 10.0), np.full(35, np.nan)]
    frame = _domain("Breccia", xs, au).assign(as_ppm=1.0 + np.arange(40.0))
    result = build_eda(frame, CONFIG, DL)
    assert result.declustering.empty


def test_cap_without_effect_is_flagged() -> None:
    xs = np.linspace(0, 1000, 100)
    au = np.r_[np.ones(98), 1000.0, 1000.0]
    result = build_eda(_domain("Marble", xs, au), CONFIG, DL)
    cap = index(result.caps, "domain", "element")[("Marble", "au_ppb")]
    assert cap["cap_needed"]
    assert cap["n_capped"] == 0
    assert not cap["cap_effective"]


def test_censored_sensitivity_is_monotonic(result: EdaResult) -> None:
    sens = result.censored_sensitivity
    breccia = sens[sens["domain"] == "Breccia"].sort_values("factor")
    assert list(breccia["factor"]) == [0.0, 0.5, 1.0]
    assert breccia["mean_au_ppb"].is_monotonic_increasing
    assert breccia["mean_au_ppb"].iloc[0] < breccia["mean_au_ppb"].iloc[-1]


def test_correlations_spearman(result: EdaResult) -> None:
    corr = index(result.correlations, "domain", "element_a", "element_b")
    assert corr[("Breccia", "au_ppb", "as_ppm")]["spearman"] == pytest.approx(1.0)
    assert ("Breccia", "au_ppb", "zn_ppm") not in corr


def test_rejects_missing_columns() -> None:
    with pytest.raises(ValueError, match="columnas"):
        build_eda(merged_fixture().drop(columns=["x_mid"]), CONFIG, DL)


def test_spearman_handles_degenerate_pairs() -> None:
    from minetwin.geostats.eda import _spearman

    assert np.isnan(_spearman(pd.Series([1.0, 2.0]), pd.Series([1.0, 2.0])))
    assert np.isnan(_spearman(pd.Series([1.0, 1.0, 1.0]), pd.Series([1.0, 2.0, 3.0])))
    assert _spearman(pd.Series([1.0, 2.0, 3.0]), pd.Series([3.0, 2.0, 1.0])) == pytest.approx(-1.0)


def test_without_au_there_is_no_declustering_nor_sensitivity() -> None:
    config = CONFIG.model_copy(update={"elements": ("as_ppm",)})
    result = build_eda(merged_fixture(), config, DL)
    assert set(result.stats["basis"]) == {"raw", "capped"}
    assert result.declustering.empty
    assert result.censored_sensitivity.empty


def test_rejects_missing_element_columns() -> None:
    with pytest.raises(ValueError, match="columnas de ley"):
        build_eda(merged_fixture().drop(columns=["zn_ppm"]), CONFIG, DL)


def test_element_with_few_values_gets_only_raw_stats() -> None:
    merged = merged_fixture()
    skarn = merged.index[merged["domain"] == "Skarn"]
    merged.loc[skarn[5:], "as_ppm"] = np.nan  # solo 5 valores de As en Skarn
    result = build_eda(merged, CONFIG, DL)
    skarn_as = result.stats[
        (result.stats["domain"] == "Skarn") & (result.stats["element"] == "as_ppm")
    ]
    assert set(skarn_as["basis"]) == {"raw"}
    assert ("Skarn", "as_ppm") not in set(
        zip(result.caps["domain"], result.caps["element"], strict=True)
    )
    assert ("Skarn", "au_ppb") in set(
        zip(result.caps["domain"], result.caps["element"], strict=True)
    )


def test_values_at_upper_lab_limit_are_counted() -> None:
    merged = merged_fixture()
    skarn = merged.index[merged["domain"] == "Skarn"]
    merged.loc[skarn[:3], "as_ppm"] = 10_000.0
    result = build_eda(merged, CONFIG, DL)
    counts = index(result.upper_limit, "domain", "element")
    assert counts[("Skarn", "as_ppm")]["n_at_limit"] == 3
    assert ("Skarn", "au_ppb") not in counts  # el límite es para elementos en ppm
