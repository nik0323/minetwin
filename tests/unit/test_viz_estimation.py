"""Pruebas de las figuras del modelo de bloques (`minetwin.viz.estimation`)."""

import os
from pathlib import Path

import numpy as np
import pytest

from minetwin.block_model.grid import blocks_from_cells
from minetwin.geostats.kriging_io import estimate_domains
from minetwin.viz.estimation import (
    GEOMET_LAYERS,
    IK_LAYERS,
    LAYERS,
    SGS_LAYERS,
    VIEWS,
    available_layers,
    estimation_stamp,
    grade_color,
    layer_values,
    load_estimation,
    slice_figure,
    slice_levels,
)
from minetwin.viz.theme import CATEGORY_COLORS
from tests.unit.test_geomet_io import run as geomet_run
from tests.unit.test_ik_io import run as ik_run
from tests.unit.test_kriging_io import cells, composites, config, declustering, models
from tests.unit.test_resources_io import run as resources_run
from tests.unit.test_sgs_io import run as sgs_run

SIZE = (10.0, 10.0, 5.0)


@pytest.fixture(scope="module")
def gold(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("gold")
    _, blocks = blocks_from_cells(cells(), 20.0, SIZE)
    block_model, summary = estimate_domains(
        composites(), models(), blocks, config(), declustering()
    )
    block_model.to_parquet(folder / "block_model.parquet")
    summary.to_parquet(folder / "block_model_summary.parquet")
    composites().to_parquet(folder / "composites_2m.parquet")
    ik_run().blocks.to_parquet(folder / "block_model_ik.parquet")
    sgs_run().block_stats.to_parquet(folder / "block_model_sgs_summary.parquet")
    resources_run().blocks.to_parquet(folder / "block_class.parquet")
    geomet_run().blocks.to_parquet(folder / "block_geomet.parquet")
    return folder


def test_load_estimation_requires_tables_and_keeps_estimable_composites(
    gold: Path, tmp_path: Path
) -> None:
    with pytest.raises(FileNotFoundError, match="make kriging"):
        load_estimation(tmp_path, "composites_2m", "au_ppb_cap")
    assert estimation_stamp(tmp_path) == 0.0
    assert estimation_stamp(gold) > 0
    data = load_estimation(gold, "composites_2m", "au_ppb_cap")
    assert len(data["composites"]) == 510  # sin el no estimable ni el sin ley
    assert data["composites"]["grade"].notna().all()


def test_ik_layers_appear_only_with_the_ik_table(gold: Path, tmp_path: Path) -> None:
    data = load_estimation(gold, "composites_2m", "au_ppb_cap")
    assert available_layers(data["blocks"]) == list(LAYERS)
    a = data["blocks"][data["blocks"]["domain"] == "A"]
    np.testing.assert_allclose(
        layer_values(a, "etype"), grade_color(a["au_ppb_ik_etype"].to_numpy() / 1000)
    )
    np.testing.assert_allclose(layer_values(a, "prob"), a["prob_above_cutoff"])
    for name in ("block_model", "block_model_summary", "composites_2m"):
        (tmp_path / f"{name}.parquet").write_bytes((gold / f"{name}.parquet").read_bytes())
    plain = load_estimation(tmp_path, "composites_2m", "au_ppb_cap")["blocks"]
    assert not set(IK_LAYERS) & set(available_layers(plain))
    assert not set(SGS_LAYERS) & set(available_layers(plain))
    span = (a["sgs_p90"] - a["sgs_p10"]).to_numpy() / 1000
    np.testing.assert_allclose(layer_values(a, "sgs_range"), span)
    np.testing.assert_allclose(layer_values(a, "sgs_prob"), a["sgs_prob_above_cutoff"])
    np.testing.assert_allclose(
        layer_values(a, "sgs_p50"), grade_color(a["sgs_p50"].to_numpy() / 1000)
    )


def test_category_layer_uses_one_flat_color_per_category(gold: Path) -> None:
    data = load_estimation(gold, "composites_2m", "au_ppb_cap")
    a = data["blocks"][data["blocks"]["domain"] == "A"]
    codes = layer_values(a, "category")
    names = list(CATEGORY_COLORS)
    assert [names[int(c)] for c in codes] == list(a["category"])
    index = int(slice_levels(data["blocks"], "plan")["index"].iloc[0])
    fig = slice_figure(data["blocks"], data["composites"], "plan", index, "category", SIZE)
    assert list(fig.data[0].colorbar.ticktext) == names
    assert fig.data[0].zmin == -0.5
    assert len(fig.data[0].colorscale) == 2 * len(names)


def test_geomet_layers_convert_units_and_describe_the_block(gold: Path) -> None:
    data = load_estimation(gold, "composites_2m", "au_ppb_cap")
    blocks = data["blocks"]
    a = blocks[blocks["domain"] == "A"]
    np.testing.assert_allclose(layer_values(a, "arsenic"), np.log10(a["as_ppm"]))
    np.testing.assert_allclose(layer_values(a, "recovery"), a["recovery"])
    np.testing.assert_allclose(layer_values(a, "penalty"), a["penalty_usd_t"])
    levels = slice_levels(blocks, "plan")["index"]
    figs = [
        slice_figure(
            blocks, data["composites"], "plan", int(i), "recovery", SIZE, show_composites=False
        )
        for i in (levels.iloc[0], levels.iloc[-1])
    ]
    assert "Recuperación" in figs[0].data[0].hovertemplate
    assert len(figs[0].data[1].x) == 0
    assert figs[0].data[0].zmin == figs[1].data[0].zmin  # misma escala en todos los cortes
    ok = slice_figure(blocks, data["composites"], "plan", int(levels.iloc[0]), "ok", SIZE)
    assert "Recuperación" not in ok.data[0].hovertemplate
    plain = blocks.drop(columns=["as_ppm", "recovery", "penalty_usd_t"])
    assert not set(GEOMET_LAYERS) & set(available_layers(plain))
    flat = blocks.assign(recovery=0.92, penalty_usd_t=0.0)
    for layer in ("recovery", "penalty"):  # capa constante: la escala no degenera
        heat = slice_figure(flat, data["composites"], "plan", 15, layer, SIZE).data[0]
        assert heat.zmax > heat.zmin


def test_stamp_changes_when_an_optional_layer_is_rebuilt(gold: Path, tmp_path: Path) -> None:
    for name in ("block_model", "block_class"):
        (tmp_path / f"{name}.parquet").write_bytes((gold / f"{name}.parquet").read_bytes())
    before = estimation_stamp(tmp_path)
    os.utime(tmp_path / "block_class.parquet", (before + 60, before + 60))
    assert estimation_stamp(tmp_path) == pytest.approx(before + 60)


def test_slice_levels_list_only_slices_with_estimates(gold: Path) -> None:
    blocks = load_estimation(gold, "composites_2m", "au_ppb_cap")["blocks"]
    plan = slice_levels(blocks, "plan")
    assert list(plan.columns) == ["index", "coord", "estimated"]
    assert len(plan) == 4  # 4 bloques de 5 m por celda de 20 m
    assert plan["estimated"].sum() == 64
    ns = slice_levels(blocks, "ns")
    assert ns["index"].between(2, 5).all()  # B (índice 20–21) no tiene estimaciones


def test_layer_values_convert_units(gold: Path) -> None:
    blocks = load_estimation(gold, "composites_2m", "au_ppb_cap")["blocks"]
    a = blocks[blocks["domain"] == "A"]
    np.testing.assert_allclose(layer_values(a, "ok"), grade_color(a["au_ppb_ok"].to_numpy() / 1000))
    np.testing.assert_allclose(layer_values(a, "std"), np.sqrt(a["au_ppb_ok_var"]) / 1000)
    np.testing.assert_allclose(layer_values(a, "efficiency"), a["efficiency"])
    np.testing.assert_allclose(grade_color(np.array([0.001, 50.0])), [-2.0, 1.0])


@pytest.mark.parametrize("view", list(VIEWS))
@pytest.mark.parametrize("layer", list(LAYERS))
def test_slice_figure_draws_blocks_and_nearby_composites(gold: Path, view, layer) -> None:
    data = load_estimation(gold, "composites_2m", "au_ppb_cap")
    blocks = data["blocks"]
    index = int(slice_levels(blocks, view)["index"].iloc[0])
    fig = slice_figure(blocks, data["composites"], view, index, layer, SIZE)
    heat, dots = fig.data
    assert heat.type == "heatmap"
    z = np.asarray(heat.z, dtype=float)
    assert np.isfinite(z).all()  # encuadre ajustado a los bloques estimados del corte
    assert dots.mode == "markers"
    assert fig.layout.yaxis.scaleanchor == "x"
    if view == "plan":
        assert fig.layout.xaxis.title.text == "Este (m)"


def test_slice_figure_filters_domains(gold: Path) -> None:
    data = load_estimation(gold, "composites_2m", "au_ppb_cap")
    blocks = data["blocks"]
    fig = slice_figure(blocks, data["composites"], "plan", 15, "ok", SIZE, domains=["B"])
    # B no tiene estimaciones: el encuadre es el de todo el modelo y solo se ve su sondaje.
    assert not np.isfinite(np.asarray(fig.data[0].z, dtype=float)).any()
    assert np.asarray(fig.data[0].z).shape == (6, 20)  # i de 2 a 21, j de 0 a 5
    assert set(np.asarray(fig.data[1].x)) == {200.0}
    only_a = slice_figure(blocks, data["composites"], "plan", 15, "ok", SIZE, domains=["A"])
    assert np.asarray(only_a.data[0].z).shape == (4, 4)
    assert 200.0 not in set(np.asarray(only_a.data[1].x))  # fuera del encuadre de A
