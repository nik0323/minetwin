"""Pruebas de la escritura de compósitos (`minetwin.drillholes.compositing_io`)."""

import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.config import (
    find_project_root,
    load_composites_config,
    load_domains_config,
    load_eda_config,
)
from minetwin.drillholes.compositing_io import (
    BALANCE_TABLE,
    REPORT_NAME,
    STATS_TABLE,
    CompositesResult,
    MetalBalanceError,
    build_all_composites,
    build_composites_report,
    check_metal,
    main,
    mixed_cap_notes,
    prepare_samples,
)
from tests.fixtures.excluded_hole import usable

ROOT = find_project_root(Path(__file__).parent)
ELEMENTS = ("au_ppb", "ag_ppm", "as_ppm", "cu_ppm", "zn_ppm")


def merged() -> pd.DataFrame:
    """Dos sondajes verticales de 12 m: Marble 0–6 m, Breccia 6–12 m (en H2 sin ensayo 8–9 m)."""
    rows = []
    for hole, x in (("H1", 0.0), ("H2", 50.0)):
        for top in np.arange(0.0, 12.0, 1.0):
            lith = "Marble" if top < 6 else "Breccia"
            au = None if (hole == "H2" and top == 8.0) else 100.0 * (1 + top)
            rows.append(
                {
                    "hole_id": hole,
                    "depth_from": float(top),
                    "depth_to": float(top + 1),
                    "length": 1.0,
                    "x_mid": x,
                    "y_mid": 0.0,
                    "z_mid": 100.0 - top - 0.5,
                    "sample_id": None if au is None else f"{hole}-{top:g}",
                    "au_ppb": au,
                    "au_below_dl": None if au is None else False,
                    "ag_ppm": None if au is None else 1.0,
                    "as_ppm": None if au is None else 10.0,
                    "cu_ppm": None if au is None else 5.0,
                    "zn_ppm": None if au is None else 20.0,
                    "rock_type": "X",
                    "rock_code": 1,
                    "domain": lith,
                    "domain_group": "G",
                }
            )
    out = pd.DataFrame(rows)
    out["au_below_dl"] = out["au_below_dl"].astype("boolean")
    out.loc[0, ["au_ppb", "au_below_dl"]] = [np.nan, True]  # censurado → DL/2
    return out


def traces() -> pd.DataFrame:
    rows = [
        (hole, depth, x, 0.0, 100.0 - depth, 0.0, -90.0)
        for hole, x in (("H1", 0.0), ("H2", 50.0))
        for depth in (0.0, 12.0)
    ]
    return pd.DataFrame(rows, columns=["hole_id", "depth", "x", "y", "z", "azimuth", "dip"])


def caps() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "domain": ["Breccia"],
            "element": ["au_ppb"],
            "cap_value": [1000.0],
            "cap_effective": [True],
        }
    )


def samples() -> pd.DataFrame:
    return prepare_samples(
        merged(),
        caps(),
        load_eda_config(ROOT / "configs" / "eda.yaml"),
        load_domains_config(ROOT / "configs" / "domains.yaml"),
        5.0,
    )


def test_prepare_samples_imputes_caps_and_groups_domains() -> None:
    out = samples()
    assert out.loc[0, "au_ppb"] == pytest.approx(2.5)  # DL/2
    assert set(out["domain"]) == {"MB", "BX"}
    breccia = out[out["domain"] == "BX"]
    assert breccia["au_ppb_cap"].max() == 1000.0
    assert breccia["was_capped"].sum() == 4  # 1100 y 1200 ppb en H1 y en H2


def test_build_all_composites_locates_validates_and_balances() -> None:
    config = load_composites_config(ROOT / "configs" / "composites.yaml")
    result = build_all_composites(samples(), traces(), config, ELEMENTS, 0.001)
    assert sorted(result.tables) == [2.0, 4.0, 6.0]
    two = result.tables[2.0]
    assert len(two) == 12  # 2 sondajes × 2 dominios × 3 compósitos
    first = two.iloc[0]
    assert (first["x_mid"], first["z_mid"]) == pytest.approx((0.0, 99.0))
    assert result.balance["relative_error"].max() < 1e-12
    assert set(result.balance["length_m"]) == {2.0, 4.0, 6.0}
    supports = set(result.stats["support"])
    assert supports == {"muestras", "2 m", "4 m", "6 m"}
    au = result.stats[(result.stats["element"] == "au_ppb") & (result.stats["domain"] == "MB")]
    means = au.set_index("support")["mean"]
    assert means["2 m"] == pytest.approx(means["muestras"])  # sin compósitos no estimables en MB
    variance = au.set_index("support")["variance"]
    assert variance["6 m"] < variance["muestras"]


def test_report_has_counts_support_balance_and_disclaimer() -> None:
    config = load_composites_config(ROOT / "configs" / "composites.yaml")
    result = build_all_composites(samples(), traces(), config, ELEMENTS, 0.001)
    text = build_composites_report(result, config, ELEMENTS)
    assert text.startswith("# Compósitos por dominio")
    assert "Ejercicio académico" in text
    assert "| 2 m | 12 |" in text
    assert "| BX |" in text
    assert "error relativo máximo" in text
    assert "Metal acumulado" in text
    assert "Ningún dominio de estimación mezcla topes" in text
    assert "composites_2m" in text


def test_main_writes_tables_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    configs = tmp_path / "configs"
    configs.mkdir()
    for name in ("project.yaml", "composites.yaml", "eda.yaml", "domains.yaml", "silver.yaml"):
        shutil.copy(ROOT / "configs" / name, configs / name)
    assert main(["--root", str(tmp_path)]) == 1
    assert "intervals_merged" in capsys.readouterr().err
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    usable(merged()).to_parquet(gold / "intervals_merged.parquet")
    traces().to_parquet(gold / "drillhole_traces.parquet")
    caps().to_parquet(gold / "grade_caps.parquet")
    assert main(["--root", str(tmp_path)]) == 0
    assert "12 de 2 m" in capsys.readouterr().out
    for name in ("composites_2m", "composites_4m", "composites_6m", STATS_TABLE, BALANCE_TABLE):
        assert (gold / f"{name}.parquet").is_file()
    assert (tmp_path / "reports" / REPORT_NAME).is_file()


def test_report_marks_supports_without_estimable_composites() -> None:
    config = load_composites_config(ROOT / "configs" / "composites.yaml")
    result = build_all_composites(samples(), traces(), config, ELEMENTS, 0.001)
    stats = result.stats[~((result.stats["domain"] == "BX") & (result.stats["support"] == "6 m"))]
    edited = CompositesResult(
        result.tables, stats, result.balance, result.cumulative_error, result.excluded
    )
    assert "—" in build_composites_report(edited, config, ELEMENTS)


def test_check_metal_rejects_a_bad_balance() -> None:
    config = load_composites_config(ROOT / "configs" / "composites.yaml")
    result = build_all_composites(samples(), traces(), config, ELEMENTS, 0.001)
    assert check_metal(result) < 1e-12
    bad = CompositesResult(result.tables, result.stats, result.balance, 0.01, result.excluded)
    with pytest.raises(MetalBalanceError, match="no conservan el metal"):
        check_metal(bad)


def test_excluded_metal_counts_intervals_without_lithology() -> None:
    raw = merged()
    raw.loc[raw.index[-1], "domain"] = None  # último metro de H2 (1200 ppb) sin litología
    prepared = prepare_samples(
        raw,
        caps(),
        load_eda_config(ROOT / "configs" / "eda.yaml"),
        load_domains_config(ROOT / "configs" / "domains.yaml"),
        5.0,
    )
    config = load_composites_config(ROOT / "configs" / "composites.yaml")
    result = build_all_composites(prepared, traces(), config, ELEMENTS, 0.001)
    total = prepared["au_ppb"].sum()  # intervalos de 1 m
    assert result.excluded["au_ppb"] == pytest.approx(1200.0 / total)
    assert result.excluded["ag_ppm"] > 0


def test_mixed_cap_notes_list_groups_with_different_caps() -> None:
    domains = load_domains_config(ROOT / "configs" / "domains.yaml")
    table = pd.DataFrame(
        {
            "domain": ["Coarse-clastic", "Fine-clastic", "Marble", "Carbonates", "Breccia"],
            "element": ["au_ppb"] * 5,
            "cap_value": [1251.0, 15797.0, 3287.0, 3287.0, 12549.0],
            "cap_effective": [True, True, True, True, True],
        }
    )
    notes = mixed_cap_notes(table, domains, "au_ppb")
    assert notes == ["- CL: Coarse-clastic 1 251, Fine-clastic 15 797."]


def test_main_writes_nothing_when_metal_is_not_conserved(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    configs = tmp_path / "configs"
    configs.mkdir()
    for name in ("project.yaml", "composites.yaml", "eda.yaml", "domains.yaml", "silver.yaml"):
        shutil.copy(ROOT / "configs" / name, configs / name)
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    usable(merged()).to_parquet(gold / "intervals_merged.parquet")
    traces().to_parquet(gold / "drillhole_traces.parquet")
    caps().to_parquet(gold / "grade_caps.parquet")
    monkeypatch.setattr("minetwin.drillholes.compositing_io.cumulative_metal_error", lambda *_: 0.5)
    assert main(["--root", str(tmp_path)]) == 2
    assert "no conservan el metal" in capsys.readouterr().err
    assert not (gold / "composites_2m.parquet").exists()
