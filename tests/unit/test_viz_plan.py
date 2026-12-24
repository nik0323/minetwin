"""Pruebas de las figuras del plan minero (`minetwin.viz.plan`)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.economics.plan_io import (
    CASE_BENCHES_TABLE,
    CASE_BLOCKS_TABLE,
    TABLES,
    result_frames,
)
from minetwin.viz.plan import (
    GAIN_COLOR,
    LOSS_COLOR,
    PHASE_RAMP,
    case_figure,
    load_plan,
    money_figure,
    near_ties,
    nested_figure,
    npv_figure,
    phase_colors,
    phase_scene_figure,
    pit_layer,
    plan_sensitivity_figure,
    years_figure,
)
from tests.unit.test_plan_io import result


def test_load_plan_requires_tables(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make plan"):
        load_plan(tmp_path)
    for name, frame in zip(TABLES, result_frames(result()), strict=True):
        frame.to_parquet(tmp_path / f"{name}.parquet")
    # Las tablas de casos son para la API: la web no las lee.
    assert len(load_plan(tmp_path)) == len(set(TABLES) - {CASE_BLOCKS_TABLE, CASE_BENCHES_TABLE})


def test_npv_figure_splits_losses_from_gains() -> None:
    out = result()
    fig = npv_figure(out.distribution, out.summary, "sgs")
    loses, gains = fig.data[:2]
    assert loses.marker.color == LOSS_COLOR
    assert gains.marker.color == GAIN_COLOR
    assert (np.asarray(loses.x) < 0).all()
    assert (np.asarray(gains.x) > 0).all()
    assert np.sum(loses.y) + np.sum(gains.y) == pytest.approx(100)
    # El rótulo sale del resumen y las barras, del histograma: deben contar lo mismo.
    share = out.summary.set_index("scenario")["negative_share"]["sgs"]
    assert np.sum(loses.y) == pytest.approx(100 * share, abs=0.01)
    assert [t.y[0] for t in fig.data[2:]] == ["Solo ley", "Solo precio", "Ley y precio"]


def test_years_figure_stacks_all_the_rock() -> None:
    years = result().plan
    fig = years_figure(years, "sgs")
    rock = years[years["scenario"] == "sgs"]["rock_t"] / 1e6
    np.testing.assert_allclose(np.asarray(fig.data[0].y) + np.asarray(fig.data[1].y), rock)
    assert (np.asarray(fig.data[2].error_y.array) >= 0).all()
    design = years[(years["scenario"] == "sgs") & (years["recovered_ounces"] > 0)]
    np.testing.assert_allclose(fig.data[3].y, design["recovered_ounces"] / 1e3)
    assert fig.data[4].marker.color[0] == LOSS_COLOR


def test_money_figure_ends_in_the_cash_of_the_plan() -> None:
    out = result()
    row = out.summary.set_index("scenario").loc["sgs"].to_dict()
    bars = money_figure(row).data[0]
    cash = out.plan.loc[out.plan["scenario"] == "sgs", "cash_usd"].sum() / 1e6
    assert bars.y[-1] == "Queda"
    assert bars.x[-1] == pytest.approx(cash)
    # Cada descuento termina donde parte el siguiente; el último termina en lo que queda.
    ends = np.asarray(bars.base[1:-1]) + np.asarray(bars.x[1:-1])
    np.testing.assert_allclose(ends, [bars.x[0], *bars.base[1:-2]])
    assert bars.base[-2] == pytest.approx(cash)
    assert bars.marker.color[-1] == (LOSS_COLOR if cash < 0 else GAIN_COLOR)


def test_case_figure_compares_both_plans_in_millions() -> None:
    years = result().plan
    plan = years[years["scenario"] == "sgs"]
    case = plan.assign(cumulative_npv_usd=plan["cumulative_npv_usd"] + 5e6)
    current, own = case_figure(case, plan).data
    assert (current.name, own.name) == ("Plan vigente", "Con tus supuestos")
    np.testing.assert_allclose(np.asarray(own.y) - np.asarray(current.y), 5.0)


def test_phase_colours_go_from_light_to_dark() -> None:
    assert phase_colors(1) == [PHASE_RAMP[2]]
    assert phase_colors(2) == [PHASE_RAMP[0], PHASE_RAMP[-1]]
    assert phase_colors(4) == list(PHASE_RAMP)
    assert phase_colors(6) == [*PHASE_RAMP, PHASE_RAMP[-1], PHASE_RAMP[-1]]


def test_phases_in_3d() -> None:
    surface = result().surface
    (scene,) = phase_scene_figure(surface, "sgs").data
    phases = int(surface["sgs_phase"].max())
    assert scene.cmax == phases + 1.5
    assert np.asarray(scene.surfacecolor).max() == phases + 1
    assert len(scene.colorbar.ticktext) == phases + 1
    layer = pit_layer(surface, "sgs")
    assert np.isnan(np.asarray(layer.z, dtype=float)).sum() == (surface["sgs_phase"] == 0).sum()


def test_nested_figure_marks_the_phases() -> None:
    out = result()
    fig = nested_figure(out.nested, "sgs")
    assert len(fig.data) == 4
    assert len(fig.data[3].x) == out.summary.set_index("scenario").loc["sgs", "phases"]


def test_near_ties_are_the_pits_next_to_the_best_one() -> None:
    nested = pd.DataFrame(
        {
            "scenario": "sgs",
            "revenue_factor": [0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
            "npv_plan_usd": [95.0, 60.0, 91.0, 100.0, 92.0, 80.0],
        }
    )
    # El de 0.5 también vale 95, pero hay uno peor entremedio.
    assert list(near_ties(nested, "sgs", 0.1)["revenue_factor"]) == [0.7, 0.8, 0.9]
    assert near_ties(nested.assign(npv_plan_usd=-1.0), "sgs", 0.1).empty
    assert near_ties(nested, "ok", 0.1).empty


def test_sensitivity_figure_leaves_out_the_current_values() -> None:
    table = result().sensitivity
    (bars,) = plan_sensitivity_figure(table).data
    assert len(bars.x) == (~table["current"]).sum()
    assert "Descuento 8 %" in list(bars.y)
