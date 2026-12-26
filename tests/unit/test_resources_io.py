"""Pruebas de las tablas y el reporte de recursos (`minetwin.block_model.resources_io`)."""

import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.block_model.resources import CATEGORIES, GRAMS_PER_OZ
from minetwin.block_model.resources_io import (
    CLASS_COLUMNS,
    CLASS_GROUPS,
    REPORT_NAME,
    SUMMARY_COLUMNS,
    TABLES,
    TOTAL,
    ResourcesResult,
    build_resources,
    build_resources_report,
    counted_category,
    main,
)
from minetwin.config import (
    DensitiesConfig,
    ResourcesConfig,
    find_project_root,
    load_resources_config,
)
from minetwin.geostats.sgs_io import ZARR_NAME, to_dataset, write_zarr
from tests.unit.test_kriging_io import composites, config
from tests.unit.test_sgs_io import run as sgs_run
from tests.unit.test_validation_io import block_model

ROOT = find_project_root(Path(__file__).parent)
CUTOFF_GPT = 0.3
DENSITIES = DensitiesConfig(densities={"A": 2.0, "B": 3.0}, sensitivity=0.1)


def resources_config(max_error: float = 0.15) -> ResourcesConfig:
    base = load_resources_config(ROOT / "configs" / "resources.yaml")
    c = base.classification
    update = {"max_error": max_error}
    classification = c.model_copy(
        update={
            "measured": c.measured.model_copy(update=update),
            "indicated": c.indicated.model_copy(update=update),
        }
    )
    return base.model_copy(
        update={"classification": classification, "cutoffs_gpt": (0.0, CUTOFF_GPT, 5.0)}
    )


GROUND = np.zeros(len(block_model()), dtype=np.bool_)
"""Ningún bloque sobre el terreno."""


def run(max_error: float = 0.15, airborne: np.ndarray = GROUND) -> ResourcesResult:
    return build_resources(
        block_model(),
        sgs_run().values,
        composites(),
        config(),
        DENSITIES,
        resources_config(max_error),
        CUTOFF_GPT,
        airborne,
    )


def test_blocks_have_tonnes_distances_and_a_category() -> None:
    out = run()
    assert list(out.blocks.columns) == list(CLASS_COLUMNS)
    assert len(out.blocks) == 64  # solo los simulados (A)
    assert (out.blocks["tonnes"] == 2.0 * 500.0).all()
    assert (out.blocks["nearest_hole_m"] <= out.blocks["spacing_m"]).all()
    assert out.blocks["nearest_hole_m"].max() < 20.0  # sondajes cada 20 m
    assert set(out.blocks["category"]) <= set(CATEGORIES)


def test_curves_match_the_realizations_and_add_up() -> None:
    out = run()
    sims = sgs_run().values
    grades = sims[np.isfinite(sims).all(axis=1)] / 1000
    total = out.curves[
        (out.curves["domain"] == TOTAL)
        & (out.curves["category"] == "Clasificado")
        & (out.curves["cutoff_gpt"] == CUTOFF_GPT)
    ].sort_values("realization")
    above = grades >= CUTOFF_GPT
    np.testing.assert_allclose(total["tonnes"], 1000.0 * above.sum(axis=0))
    metal = 1000.0 * (grades * above).sum(axis=0) / GRAMS_PER_OZ
    np.testing.assert_allclose(total["ounces"], metal, rtol=1e-6)
    # Categorías disjuntas: Medido + Indicado + Inferido = Clasificado, en cada realización.
    one = out.curves[(out.curves["domain"] == "A") & (out.curves["cutoff_gpt"] == 0.0)]
    by = one.pivot(index="realization", columns="category", values="tonnes")
    np.testing.assert_allclose(by["Medido"] + by["Indicado"], by["Medido + Indicado"])
    np.testing.assert_allclose(by["Medido + Indicado"] + by["Inferido"], by["Clasificado"])
    np.testing.assert_allclose(by["Clasificado"] + by["Sin clasificar"], 64_000.0)


def test_summary_has_ordered_bands_and_the_kriging_curve() -> None:
    out = run()
    s = out.summary
    assert list(s.columns) == list(SUMMARY_COLUMNS)
    assert len(s) == 2 * len(CLASS_GROUPS) * 3  # A y TOTAL
    some = s[s["tonnes_p50"] > 0]
    assert (some["tonnes_p10"] <= some["tonnes_p50"]).all()
    assert (some["ounces_p50"] <= some["ounces_p90"]).all()
    row = s[
        (s["domain"] == "A") & (s["category"] == "Clasificado") & (s["cutoff_gpt"] == CUTOFF_GPT)
    ].to_dict("records")[0]
    ok = block_model()["au_ppb_ok"].dropna().to_numpy() / 1000
    assert float(row["tonnes_ok"]) == pytest.approx(1000.0 * (ok >= CUTOFF_GPT).sum())
    empty = s[(s["cutoff_gpt"] == 5.0)]
    assert empty["grade_gpt_p50"].isna().all()  # sin material no hay ley
    assert (empty["tonnes_p90"] == 0).all()


def test_blocks_above_the_terrain_are_kept_but_not_counted() -> None:
    blocks = block_model()
    top = (blocks["z"] == blocks["z"].max()).to_numpy()
    whole, clipped = run(), run(airborne=top)
    table = clipped.blocks
    done = np.isfinite(sgs_run().values).all(axis=1)
    assert table["above_terrain"].tolist() == top[done].tolist()  # el rajo necesita todas las filas
    assert table.loc[table["above_terrain"], "error_year"].isna().all()

    def total(result: ResourcesResult, group: str) -> float:
        s = result.summary
        here = s[(s["domain"] == TOTAL) & (s["category"] == group) & (s["cutoff_gpt"] == 0.0)]
        return float(here["tonnes_p50"].iloc[0])

    def everything(result: ResourcesResult) -> float:
        return total(result, "Clasificado") + total(result, "Sin clasificar")

    lost = 1000.0 * int(top[done].sum())
    assert lost > 0
    assert everything(clipped) == pytest.approx(everything(whole) - lost)
    assert clipped.airborne["tonnes"].sum() == pytest.approx(lost)
    assert clipped.probability["tonnes"].max() < whole.probability["tonnes"].max()
    text = build_resources_report(clipped, resources_config(), DENSITIES, CUTOFF_GPT)
    assert "sobre el terreno" in text
    shown = counted_category(table)
    assert (shown.loc[table["above_terrain"], "category"] == "Sin clasificar").all()
    assert "above_terrain" not in shown


def test_a_terrain_below_every_block_leaves_no_resource() -> None:
    out = run(airborne=~GROUND)
    assert out.summary.empty
    assert len(out.blocks) == 64
    assert out.airborne["blocks"].sum() == 64


def test_probability_curve_counts_blocks_by_certainty() -> None:
    out = run()
    sims = sgs_run().values
    grades = sims[np.isfinite(sims).all(axis=1)] / 1000
    certainty = (grades >= CUTOFF_GPT).mean(axis=1)
    curve = out.probability[
        (out.probability["domain"] == TOTAL) & (out.probability["category"] == "Clasificado")
    ].set_index("probability")["tonnes"]
    for level in (0.2, 0.6, 1.0):  # 5 realizaciones: niveles exactos
        assert curve[level] == pytest.approx(1000.0 * (certainty >= level - 1e-9).sum())
    assert curve.is_monotonic_decreasing


def test_a_looser_error_tolerance_only_upgrades_blocks() -> None:
    strict, loose = run(1e-6), run(10.0)
    rank = {name: k for k, name in enumerate(CATEGORIES)}
    before, after = (r.blocks["category"].map(rank) for r in (strict, loose))
    assert (after <= before).all()
    assert (strict.blocks["category"] == "Inferido").all()
    assert (after < before).any()
    # Las tolerancias alternativas del reporte se comportan igual.
    pivot = strict.sensitivity.pivot(index="max_error", columns="category", values="tonnes")
    better = pivot["Medido"] + pivot["Indicado"]
    assert better.is_monotonic_increasing
    np.testing.assert_allclose(pivot.sum(axis=1), pivot.sum(axis=1).iloc[0])


def test_total_adds_the_same_realization_of_every_domain() -> None:
    """Con dos dominios simulados, el TOTAL suma realización a realización, no percentiles."""
    blocks = block_model()
    sims = sgs_run().values.copy()
    b = (blocks["domain"] == "B").to_numpy()
    sims[b] = np.array([5000.0, 100.0, 5000.0, 100.0, 100.0], dtype=np.float32)
    blocks.loc[b, "au_ppb_ok"] = 1000.0
    out = build_resources(
        blocks, sims, composites(), config(), DENSITIES, resources_config(), CUTOFF_GPT, GROUND
    )
    at = out.curves[
        (out.curves["category"] == "Clasificado") & (out.curves["cutoff_gpt"] == CUTOFF_GPT)
    ]
    tonnes = at.pivot(index="realization", columns="domain", values="tonnes")
    np.testing.assert_allclose(tonnes["A"] + tonnes["B"], tonnes[TOTAL])
    np.testing.assert_allclose(tonnes["B"], [24_000.0, 0.0, 24_000.0, 0.0, 0.0])  # 16 × 500 × 3
    text = build_resources_report(out, resources_config(), DENSITIES, CUTOFF_GPT)
    assert "| B | Clasificado |" in text


def test_report_flags_domains_where_kriging_is_outside_the_band() -> None:
    out = run()
    inside = out.summary.assign(ounces_ok=out.summary["ounces_p50"])
    outside = out.summary.assign(ounces_ok=10 * out.summary["ounces_p90"] + 1)
    for summary, expected in ((inside, "caen dentro de la banda"), (outside, "**fuera**")):
        text = build_resources_report(
            replace(out, summary=summary), resources_config(), DENSITIES, CUTOFF_GPT
        )
        assert expected in text


def test_blocks_without_simulation_are_reported_apart() -> None:
    out = run()
    assert out.excluded.to_dict("records") == [{"domain": "B", "blocks": 16, "tonnes": 24_000.0}]
    text = build_resources_report(out, resources_config(), DENSITIES, CUTOFF_GPT)
    assert "16 bloques del modelo" in text


def test_without_simulated_blocks_tables_are_empty_with_columns() -> None:
    """Un proyecto sin variogramas no rompe el pipeline: igual que kriging, IK y SGS."""
    out = build_resources(
        block_model(),
        np.full_like(sgs_run().values, np.nan),
        composites(),
        config(),
        DENSITIES,
        resources_config(),
        CUTOFF_GPT,
        GROUND,
    )
    assert out.blocks.empty
    assert list(out.blocks.columns) == list(CLASS_COLUMNS)
    assert list(out.summary.columns) == list(SUMMARY_COLUMNS)
    assert out.excluded["blocks"].sum() == len(block_model())
    text = build_resources_report(out, resources_config(), DENSITIES, CUTOFF_GPT)
    assert "No hay bloques simulados" in text


def test_build_resources_rejects_inconsistent_inputs() -> None:
    blocks, sims = block_model(), sgs_run().values
    args = (composites(), config(), DENSITIES, resources_config(), CUTOFF_GPT, GROUND)
    with pytest.raises(ValueError, match="no corresponden"):
        build_resources(blocks, sims[:-1], *args)
    stale = blocks.assign(au_ppb_ok=blocks["au_ppb_ok"].where(blocks.index > 0))
    with pytest.raises(ValueError, match="sin kriging"):
        build_resources(stale, sims, *args)
    only_b = DensitiesConfig(densities={"B": 3.0}, sensitivity=0.1)
    with pytest.raises(ValueError, match="densidad"):
        build_resources(
            blocks, sims, composites(), config(), only_b, resources_config(), CUTOFF_GPT, GROUND
        )


def test_report_states_assumptions_bands_and_limits() -> None:
    text = build_resources_report(run(), resources_config(), DENSITIES, CUTOFF_GPT)
    assert "Ejercicio académico" in text
    assert "sin pit ni economía" in text
    assert "independientes" in text
    assert "**No** es la incertidumbre total" in text
    assert "| TOTAL | Clasificado |" in text
    assert "| Medido | " in text
    assert "±30 %" in text
    assert "±10 %" in text
    assert "en las onzas del total clasificado" in text
    config_5 = resources_config()
    nothing = build_resources_report(run(), config_5, DENSITIES, 5.0)
    assert "sin material en las onzas" in nothing  # sin bloques sobre el corte no hay banda


def _project(tmp_path: Path) -> Path:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    configs = tmp_path / "configs"
    configs.mkdir()
    names = ("project", "composites", "kriging", "resources", "contrast", "economics", "solids")
    for name in names:
        shutil.copy(ROOT / "configs" / f"{name}.yaml", configs / f"{name}.yaml")
    (configs / "densities.yaml").write_text(
        "densities: {A: 2.0, B: 3.0}\nsensitivity: 0.1\n", encoding="utf-8"
    )
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    # Terreno plano, por sobre todos los bloques.
    top = float(block_model()["z"].max()) + 30
    collars = {"hole_id": ["A"], "x_m": [0.0], "y_m": [0.0], "z_msnm": [top]}
    pd.DataFrame(collars).to_parquet(gold / "viewer_collars.parquet")
    samples = {"x_mid": [0.0], "y_mid": [0.0], "z_mid": [top - 50], "for_estimation": [True]}
    pd.DataFrame({"hole_id": ["A"], **samples}).to_parquet(gold / "intervals_merged.parquet")
    return gold


def test_main_writes_tables_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    gold = _project(tmp_path)
    assert main(["--root", str(tmp_path)]) == 1
    assert "make kriging" in capsys.readouterr().err
    block_model().to_parquet(gold / "block_model.parquet")
    composites().to_parquet(gold / "composites_2m.parquet")
    write_zarr(to_dataset(sgs_run(), "au_ppb_sgs"), gold / ZARR_NAME)
    assert main(["--root", str(tmp_path)]) == 0
    assert "Medido" in capsys.readouterr().out
    for name in TABLES:
        assert (gold / f"{name}.parquet").is_file()
    assert len(pd.read_parquet(gold / "block_class.parquet")) == 64
    assert (tmp_path / "reports" / REPORT_NAME).is_file()


def test_main_without_simulated_blocks_still_writes_everything(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gold = _project(tmp_path)
    block_model().to_parquet(gold / "block_model.parquet")
    composites().to_parquet(gold / "composites_2m.parquet")
    nothing = replace(sgs_run(), values=np.full_like(sgs_run().values, np.nan))
    write_zarr(to_dataset(nothing, "au_ppb_sgs"), gold / ZARR_NAME)
    assert main(["--root", str(tmp_path)]) == 0
    assert "sin bloques simulados" in capsys.readouterr().out
    for name in TABLES:
        assert pd.read_parquet(gold / f"{name}.parquet").empty


def test_main_rejects_realizations_of_another_model(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gold = _project(tmp_path)
    block_model().iloc[::-1].to_parquet(gold / "block_model.parquet")
    composites().to_parquet(gold / "composites_2m.parquet")
    write_zarr(to_dataset(sgs_run(), "au_ppb_sgs"), gold / ZARR_NAME)
    assert main(["--root", str(tmp_path)]) == 1
    assert "otro modelo de bloques" in capsys.readouterr().err
