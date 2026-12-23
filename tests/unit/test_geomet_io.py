"""Pruebas de las tablas y el reporte geometalúrgicos (`minetwin.geomet.geomet_io`)."""

import functools
import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.block_model.resources import GRAMS_PER_OZ
from minetwin.block_model.resources_io import TOTAL
from minetwin.config import (
    GeometConfig,
    find_project_root,
    load_geomet_config,
    load_variography_config,
)
from minetwin.geomet import geomet_io
from minetwin.geomet.geomet_io import (
    BINS_COLUMNS,
    BLOCK_COLUMNS,
    DOMAIN_MEAN,
    KRIGED,
    REPORT_NAME,
    SENSITIVITY_COLUMNS,
    SUMMARY_COLUMNS,
    TABLES,
    ArsenicModel,
    GeometResult,
    build_geomet,
    build_geomet_report,
    estimate_arsenic,
    main,
)
from minetwin.geostats.sgs_io import ZARR_NAME, to_dataset, write_zarr
from tests.unit import test_resources_io, test_sgs_io, test_validation_io
from tests.unit.test_kriging_io import composites as gold_composites
from tests.unit.test_kriging_io import config, declustering

ROOT = find_project_root(Path(__file__).parent)
CUTOFF_GPT = 0.3
CUTOFFS = (0.0, CUTOFF_GPT, 5.0)
# Entradas compartidas, calculadas una vez (ningún test las modifica).
block_model = functools.cache(test_validation_io.block_model)
sgs_run = functools.cache(test_sgs_io.run)
resources_run = functools.cache(test_resources_io.run)


def composites() -> pd.DataFrame:
    """Los del kriging, con As proporcional al Au (A: 600–1 500 ppm; B: 150 ppm)."""
    frame = gold_composites()
    return frame.assign(as_ppm_cap=3.0 * frame["au_ppb_cap"])


def geomet_config() -> GeometConfig:
    return load_geomet_config(ROOT / "configs" / "geomet.yaml")


@functools.cache
def arsenic() -> ArsenicModel:
    return estimate_arsenic(
        composites(),
        block_model(),
        "as_ppm_cap",
        load_variography_config(ROOT / "configs" / "variography.yaml"),
        config(),
        declustering(),
        7,
    )


def run(category: str | None = None, as_model: ArsenicModel | None = None) -> GeometResult:
    classes = resources_run().blocks
    if category is not None:
        classes = classes.assign(category=category)
    return build_geomet(
        block_model(),
        sgs_run().values,
        classes,
        as_model or arsenic(),
        geomet_config(),
        "au_ppb_ok",
        CUTOFFS,
        CUTOFF_GPT,
    )


def test_arsenic_is_kriged_and_falls_back_to_the_domain_mean() -> None:
    out = arsenic()
    a = (block_model()["domain"] == "A").to_numpy()
    assert set(out.source[a]) == {KRIGED}
    # Misma geometría y As = 3 × Au: la estimación sigue al Au.
    au = block_model().loc[a, "au_ppb_ok"].to_numpy()
    np.testing.assert_allclose(out.as_ppm[a], 3 * au, rtol=0.1)
    assert set(out.source[~a]) == {DOMAIN_MEAN}  # B no tiene muestras para un variograma
    np.testing.assert_allclose(out.as_ppm[~a], 150.0)
    assert set(out.models["domain"]) == {"A"}


def test_negative_arsenic_estimates_are_clipped(monkeypatch: pytest.MonkeyPatch) -> None:
    kriged = block_model().assign(as_ppm_ok=-5.0)
    summary = pd.DataFrame({"domain": ["A", "B"], "declustered_mean": [900.0, 150.0]})
    monkeypatch.setattr(geomet_io, "build_variography", lambda *_: [])
    monkeypatch.setattr(geomet_io, "estimate_domains", lambda *_: (kriged, summary))
    out = arsenic.__wrapped__()
    assert set(out.source) == {KRIGED}
    assert (out.as_ppm == 0).all()


def test_constant_arsenic_falls_back_to_the_mean() -> None:
    out = estimate_arsenic(
        composites().assign(as_ppm_cap=1.0),  # todo bajo el límite de detección
        block_model(),
        "as_ppm_cap",
        load_variography_config(ROOT / "configs" / "variography.yaml"),
        config(),
        declustering(),
        7,
    )
    assert set(out.source) == {DOMAIN_MEAN}
    np.testing.assert_allclose(out.as_ppm, 1.0)


def test_share_above_the_negotiation_level_counts_tonnes_and_ounces() -> None:
    out = run()
    ok = block_model()["au_ppb_ok"].dropna().to_numpy() / 1000
    above = ok >= CUTOFF_GPT
    hard = above & (out.blocks["as_concentrate_pct"].to_numpy() > 1.0)
    assert out.negotiated[0] == pytest.approx(hard.sum() / above.sum())
    assert out.negotiated[1] == pytest.approx(ok[hard].sum() / ok[above].sum())


def test_blocks_carry_recovery_and_penalty() -> None:
    out = run().blocks
    assert list(out.columns) == list(BLOCK_COLUMNS)
    assert len(out) == 64  # solo los que tienen Au
    r = geomet_config().recovery
    np.testing.assert_allclose(out["recovery"], r.maximum - 0.1 * np.log10(out["as_ppm"] / 100.0))
    assert (out["penalty_usd_t"] > 0).all()


def test_summary_matches_a_direct_calculation() -> None:
    out = run()
    s = out.summary
    assert list(s.columns) == list(SUMMARY_COLUMNS)
    assert len(s) == 2 * len(CUTOFFS)  # A y TOTAL
    sims = sgs_run().values
    done = np.isfinite(sims).all(axis=1)
    gpt = sims[done].astype(np.float64) / 1000
    metal = 1000.0 * gpt * (gpt >= CUTOFF_GPT) / GRAMS_PER_OZ
    recovery = out.blocks["recovery"].to_numpy()[:, None]
    row = s[(s["domain"] == TOTAL) & (s["cutoff_gpt"] == CUTOFF_GPT)].to_dict("records")[0]
    recovered = (metal * recovery).sum(axis=0)
    assert row["recovered_ounces_p50"] == pytest.approx(np.percentile(recovered, 50), rel=1e-5)
    assert row["recovery_mean"] == pytest.approx((recovered / metal.sum(axis=0)).mean(), rel=1e-5)
    ok = block_model()["au_ppb_ok"].dropna().to_numpy() / 1000
    above = ok >= CUTOFF_GPT
    assert row["tonnes_ok"] == pytest.approx(1000.0 * above.sum())
    assert row["as_ppm_ok"] == pytest.approx(out.blocks["as_ppm"][above].mean())
    assert row["penalty_usd_t_ok"] == pytest.approx(out.blocks["penalty_usd_t"][above].mean())
    nothing = s[s["cutoff_gpt"] == 5.0]
    assert (nothing["recovered_ounces_p90"] == 0).all()
    assert nothing["recovery_ok"].isna().all()


def test_contained_ounces_agree_with_the_resources_table() -> None:
    mine = run().summary.set_index(["domain", "cutoff_gpt"])
    theirs = resources_run().summary
    theirs = theirs[theirs["category"] == "Clasificado"].set_index(["domain", "cutoff_gpt"])
    for column in ("tonnes_p50", "ounces_p10", "ounces_p90", "ounces_ok"):
        np.testing.assert_allclose(mine[column], theirs.loc[mine.index, column])


def test_bins_and_sensitivity_add_up_to_the_summary() -> None:
    out = run()
    assert list(out.bins.columns) == list(BINS_COLUMNS)
    row = out.summary[
        (out.summary["domain"] == TOTAL) & (out.summary["cutoff_gpt"] == CUTOFF_GPT)
    ].to_dict("records")[0]
    total = out.bins[out.bins["domain"] == TOTAL]
    assert total["tonnes"].sum() == pytest.approx(row["tonnes_ok"])
    assert total["recovered_ounces"].sum() == pytest.approx(row["recovered_ounces_ok"])
    assert total["penalty_usd"].sum() == pytest.approx(row["penalty_usd_t_ok"] * row["tonnes_ok"])
    assert total["as_to_ppm"].iloc[-1] == np.inf
    assert list(out.sensitivity.columns) == list(SENSITIVITY_COLUMNS)
    current = out.sensitivity[out.sensitivity["current"]].to_dict("records")
    assert len(current) == 1
    for p in ("p10", "p50", "p90", "ok"):
        assert current[0][f"recovered_ounces_{p}"] == pytest.approx(
            row[f"recovered_ounces_{p}"], rel=1e-5
        )
    assert out.sensitivity["recovered_ounces_ok"].is_monotonic_decreasing
    assert out.sensitivity["recovery_ok"].iloc[0] == pytest.approx(0.92)  # sin castigo


def test_inconsistent_inputs_are_rejected() -> None:
    args = (geomet_config(), "au_ppb_ok", CUTOFFS, CUTOFF_GPT)
    with pytest.raises(ValueError, match="make resources"):
        build_geomet(
            block_model(), sgs_run().values, resources_run().blocks.iloc[1:], arsenic(), *args
        )
    with pytest.raises(ValueError, match="cutoffs_gpt"):
        build_geomet(
            block_model(),
            sgs_run().values,
            resources_run().blocks,
            arsenic(),
            geomet_config(),
            "au_ppb_ok",
            CUTOFFS,
            0.45,
        )
    missing = replace(arsenic(), as_ppm=np.full(len(block_model()), np.nan))
    with pytest.raises(ValueError, match="sin ningún dato de As"):
        run(as_model=missing)


def test_report_states_assumptions_and_limits() -> None:
    text = build_geomet_report(run(), geomet_config(), CUTOFF_GPT)
    assert "Ejercicio académico" in text
    assert "No hay ensayos metalúrgicos" in text
    assert "cota superior" in text
    assert "(vigente)" in text
    assert "| TOTAL |" in text
    assert "≥ 2000" in text
    empty = run("Sin clasificar")
    assert empty.summary.empty
    assert len(empty.blocks) == 64
    assert "No hay bloques clasificados" in build_geomet_report(empty, geomet_config(), CUTOFF_GPT)


def _project(tmp_path: Path) -> Path:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    shutil.copytree(ROOT / "configs", tmp_path / "configs")
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    return gold


def test_main_writes_tables_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    gold = _project(tmp_path)
    assert main(["--root", str(tmp_path)]) == 1
    assert "make composites" in capsys.readouterr().err
    composites().to_parquet(gold / "composites_2m.parquet")
    block_model().to_parquet(gold / "block_model.parquet")
    write_zarr(to_dataset(sgs_run(), "au_ppb_sgs"), gold / ZARR_NAME)
    classes = resources_run().blocks
    classes.to_parquet(gold / "block_class.parquet")
    assert main(["--root", str(tmp_path)]) == 0
    assert "koz recuperables" in capsys.readouterr().out
    for name in TABLES:
        assert not pd.read_parquet(gold / f"{name}.parquet").empty
    assert (tmp_path / "reports" / REPORT_NAME).is_file()
    classes.assign(category="Sin clasificar").to_parquet(gold / "block_class.parquet")
    assert main(["--root", str(tmp_path)]) == 0
    assert "sin bloques clasificados" in capsys.readouterr().out
