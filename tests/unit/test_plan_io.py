"""Rajos anidados, plan y riesgo sobre un cuerpo sintético (`minetwin.economics.plan_io`)."""

import functools
import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.config import MinePlanConfig, load_mine_plan_config
from minetwin.economics import plan_io
from minetwin.economics.npv import discount_factors, initial_capex
from minetwin.economics.pit_io import (
    SCENARIOS,
    PitInputs,
    PitProject,
    build_pit_grid,
    plant_margins,
)
from minetwin.economics.plan import (
    CaseInputs,
    MinePlan,
    PlanTerms,
    UnitTable,
    base_case,
    best_plans,
    case_years,
    evaluate_plan,
    plan_terms,
    solve_case,
)
from minetwin.economics.plan_io import (
    PARAMETERS,
    REPORT_NAME,
    RISKS,
    SENSITIVITY_SCENARIO,
    TABLES,
    PlanResult,
    build_plan_report,
    build_plans,
    main,
    nested_shells,
    plan_label,
    result_frames,
    unit_table,
)
from minetwin.economics.taxes import depreciation, tax_rules, yearly_taxes
from tests.unit.test_pit_io import FLAT, ROOT, economics, geomet, inputs, row
from tests.unit.test_pit_io import result as pit_result

FACTORS = (0.05, 0.1, 0.2, 0.5, 1.0, 1.3)


def config(copper_usd_t: float = 50.0) -> MinePlanConfig:
    """Capacidades e inversión a la escala de las 42 kt de mineral del caso sintético."""
    base = load_mine_plan_config(ROOT / "configs" / "mine_plan.yaml")
    return base.model_copy(
        update={
            "nested": base.nested.model_copy(update={"revenue_factors": FACTORS}),
            "schedule": base.schedule.model_copy(
                update={
                    "plant_mt_y": 0.01,
                    "mining_mt_y": 0.3,
                    "max_benches_y": 2,
                    "max_phases": 2,
                    "lag_benches": (0, 10),
                    "min_margin_usd_t": (0.0, 10.0),
                }
            ),
            "finance": base.finance.model_copy(
                update={"plant_capex_usd": 5e6, "plant_capex_mt_y": 0.01}
            ),
            "price_risk": base.price_risk.model_copy(update={"paths": 4000}),
            # Con el cobre casi regalado, las pocas ventas del caso alcanzan los tramos del royalty.
            "tax": base.tax.model_copy(
                update={
                    "royalty": base.tax.royalty.model_copy(update={"copper_usd_t": copper_usd_t})
                }
            ),
            "sensitivity": base.sensitivity.model_copy(
                update={"plant_mt_y": (0.005,), "mining_mt_y": (0.2,), "max_benches_y": (1, 4)}
            ),
        }
    )


def terms(untaxed: bool = False) -> PlanTerms:
    """Supuestos del caso sintético; `untaxed` quita impuestos y costos fijos."""
    base = plan_terms(economics(), config())
    if not untaxed:
        return base
    none = base.fixed.model_copy(update={"processing_share": 0.0, "ga_share": 0.0})
    rules = replace(base.rules, scalars=(0.0, 1e12, *base.rules.scalars[2:]))
    return replace(base, fixed=none, rules=rules)


def prices() -> pd.Series:
    steps = np.random.default_rng(3).normal(0, 0.04, 300)
    index = pd.date_range("2000-01-01", periods=300, freq="MS")
    return pd.Series(2000 * np.exp(np.cumsum(steps)), index=index)


def graded() -> PitInputs:
    """Como `inputs()`, con la ley bajando hacia el fondo: así hay rajos anidados distintos."""
    base = inputs()
    factor = np.array([0.02, 0.05, 0.3, 1.0])[base.index[:, 2]]
    grades = {name: grade * factor for name, grade in base.grades.items()}
    simulated = (base.realizations * factor[:, None]).astype(np.float32)
    return replace(base, grades=grades, realizations=simulated)


def plans(data: PitInputs, setup: MinePlanConfig | None = None) -> PlanResult:
    grid = build_pit_grid(data, FLAT, economics())
    return build_plans(data, grid, economics(), geomet(), setup or config(), prices(), 7)


@functools.cache
def result() -> PlanResult:
    return plans(graded())


def summary(out: PlanResult, name: str) -> dict[str, float]:
    records = out.summary.set_index("scenario").to_dict("index")
    return {str(k): v for k, v in records[name].items()}


def test_nested_pits_grow_and_the_base_one_is_the_optimal_pit() -> None:
    out = plans(inputs()).nested
    base = out[(out["scenario"] == "ok") & (out["revenue_factor"] == 1.0)]
    # Con un solo valor de ley el rajo de factor 1 puede coincidir con el de un factor menor.
    same = out[(out["scenario"] == "ok") & (out["revenue_factor"] <= 1.0)].iloc[-1]
    expected = row(pit_result(), "ok")
    assert len(base) <= 1
    for column in ("total_t", "ore_t", "recovered_ounces", "value_usd", "strip_ratio"):
        assert same[column] == pytest.approx(expected[column])
    nested = result().nested
    for _, group in nested.groupby("scenario"):
        assert (np.diff(group["total_t"]) > 0).all()
        assert (np.diff(group["ore_t"]) > 0).all()
        assert (group["npv_plan_usd"] >= group["npv_level_usd"] - 1).all()
        # Sin descontar, ningún rajo vale más que el de factor 1.
        assert group["value_usd"].idxmax() == group[group["revenue_factor"] <= 1].index[-1]


def test_shells_do_not_depend_on_the_shortcut() -> None:
    data, grid = graded(), build_pit_grid(graded(), FLAT, economics())
    saleable = np.ones(64, dtype=np.bool_)
    together = nested_shells(data, grid, economics(), geomet(), "ok", saleable, FACTORS)
    for k, factor in enumerate(FACTORS):
        alone = nested_shells(data, grid, economics(), geomet(), "ok", saleable, (factor,))
        np.testing.assert_array_equal(together <= k, alone == 0)


def test_plan_conserves_mass_and_adds_up_to_its_npv() -> None:
    out = result()
    for name in SCENARIOS:
        years, total = out.plan[out.plan["scenario"] == name], summary(out, name)
        final = out.nested[
            (out.nested["scenario"] == name)
            & (out.nested["revenue_factor"] == total["revenue_factor"])
        ].iloc[0]
        assert years["rock_t"].sum() == pytest.approx(final["total_t"])
        assert years["ore_t"].sum() == pytest.approx(total["ore_t"])
        assert years["rock_t"].max() <= 0.3e6 * (1 + 1e-6)
        assert years["ore_t"].max() <= 0.01e6 * (1 + 1e-6)
        npv = years["cash_usd"].to_numpy() @ discount_factors(0.05, len(years))
        assert npv == pytest.approx(total["npv_usd"])
        assert years["cumulative_npv_usd"].iloc[-1] == pytest.approx(total["npv_usd"])
        assert list(years["stage"].unique()) == ["preproduccion", "operacion", "cierre"]
        assert 0 < total["plant_use"] <= 1
        assert total["last_price_usd_oz"] == prices().iloc[-1]
        assert total["npv_usd"] == pytest.approx(final["npv_plan_usd"])


def test_the_plant_is_built_while_the_mine_strips() -> None:
    """Dos bancos de estéril y uno rico: con un banco al año, la planta parte el año 3 de mina."""
    base = config()
    table = UnitTable(
        rock_t=np.full((1, 3), 1e3),
        haul_usd=np.full((1, 3), 1e4),
        ore_t=np.array([0.0, 0.0, 1e3]).reshape(1, 3, 1),
        gain_usd=np.array([0.0, 0.0, 1e8]).reshape(1, 3, 1),
    )
    schedule = base.schedule.model_copy(update={"max_benches_y": 1})
    simple = replace(terms(untaxed=True), schedule=schedule)
    plan = evaluate_plan(table, (0,), 0, False, 0, simple)
    plant, mine = initial_capex(0.01, 0.3, base.finance)
    assert (plan.wait, plan.plant_start) == (1, 2)
    strip = 1e4 + 1e3 * base.finance.sustaining_usd_t
    np.testing.assert_allclose(
        plan.cash_usd,
        [-mine, -strip - plant / 2, -strip - plant / 2, 1e8 - strip, -3e3 * 0.18],
    )
    # Si el mineral aflora, la mina espera a la planta; y un primer año pobre no la adelanta.
    outcrop = replace(table, gain_usd=table.gain_usd[:, ::-1], ore_t=table.ore_t[:, ::-1])
    assert evaluate_plan(outcrop, (0,), 0, False, 0, simple).wait == 2
    poor = replace(table, gain_usd=np.array([0.0, 1.0, 1e8]).reshape(1, 3, 1))
    assert evaluate_plan(poor, (0,), 0, False, 0, simple).plant_start == 2


@pytest.mark.parametrize(
    ("ore_kt", "benches", "idle_kt", "years"),
    [
        # Un banco al año: el último, de 5 kt, toma el año completo aunque sobre planta.
        ((10.0, 4.0, 5.0), 1, (0.0, 6.0, 5.0), 3.0),
        # Dos bancos al año: el último ocupa medio año, con la planta llena.
        ((10.0, 10.0, 5.0), 2, (0.0, 0.0, 0.0), 2.5),
    ],
)
def test_idle_capacity_pays_the_fixed_costs(
    ore_kt: tuple[float, ...], benches: int, idle_kt: tuple[float, ...], years: float
) -> None:
    """Planta de 10 kt/año."""
    ore = 1e3 * np.array(ore_kt)
    table = UnitTable(
        rock_t=ore.reshape(1, 3),
        haul_usd=np.zeros((1, 3)),
        ore_t=ore.reshape(1, 3, 1),
        gain_usd=(1e4 * ore).reshape(1, 3, 1),
    )
    schedule = config().schedule.model_copy(update={"max_benches_y": benches})
    t = replace(terms(), schedule=schedule)
    free = evaluate_plan(table, (0,), 0, False, 0, replace(t, fixed=terms(untaxed=True).fixed))
    plan = evaluate_plan(table, (0,), 0, False, 0, t)
    assert (plan.wait, plan.plant_start) == (2, 0)
    assert plan.operating_years == pytest.approx(years)
    extra = 1e3 * np.array(idle_kt) * (0.3 * t.processing_usd_t + t.ga_usd_t)
    np.testing.assert_allclose(
        plan.costs_usd - free.costs_usd, [0, 0, *extra, 0], rtol=1e-6, atol=1e-6
    )
    np.testing.assert_allclose(plan.sales_usd, free.sales_usd)


def test_the_general_costs_start_with_the_mine() -> None:
    table = UnitTable(
        rock_t=np.full((1, 3), 1e3),
        haul_usd=np.zeros((1, 3)),
        ore_t=np.array([0.0, 0.0, 10e3]).reshape(1, 3, 1),
        gain_usd=np.array([0.0, 0.0, 1e8]).reshape(1, 3, 1),
    )
    schedule = config().schedule.model_copy(update={"max_benches_y": 1})
    t = replace(terms(), schedule=schedule)
    plan = evaluate_plan(table, (0,), 0, False, 0, t)
    strip = 1e3 * t.finance.sustaining_usd_t + 10e3 * t.ga_usd_t
    np.testing.assert_allclose(plan.costs_usd[1:3], strip)


def test_the_cash_of_each_year_closes_with_its_parts() -> None:
    out = result()
    years = out.plan
    parts = years["sales_usd"] - years[
        ["costs_usd", "capex_usd", "private_royalty_usd", "mining_royalty_usd", "income_tax_usd"]
    ].sum(axis=1)
    np.testing.assert_allclose(years["cash_usd"], parts, atol=1e-3)
    assert (years[["mining_royalty_usd", "income_tax_usd"]] >= 0).all().all()
    for name in SCENARIOS:
        total = summary(out, name)
        group = years[years["scenario"] == name]
        pretax = group["cash_usd"] + group["mining_royalty_usd"] + group["income_tax_usd"]
        assert pretax.to_numpy() @ discount_factors(0.05, len(group)) == pytest.approx(
            total["npv_pretax_usd"]
        )
        assert total["income_tax_usd"] == pytest.approx(group["income_tax_usd"].sum())
        assert total["npv_usd"] < total["npv_pretax_usd"]
        assert total["irr"] < total["irr_pretax"]


def test_the_taxes_of_the_plan_follow_from_its_own_columns() -> None:
    """Depreciación normal para el royalty y acelerada para la renta, desde que parte la planta."""
    out = result()
    for name in SCENARIOS:
        years, total = out.plan[out.plan["scenario"] == name], summary(out, name)
        n, start = len(years), int(total["plant_start_year"]) - 1
        capex = years["capex_usd"].sum()
        royalty, income = yearly_taxes(
            years["sales_usd"].to_numpy(),
            years["costs_usd"].to_numpy(),
            0.015,
            depreciation(capex, start, 9, n - 2, n),
            depreciation(capex, start, 3, n - 2, n),
            tax_rules(config().tax),
        )
        np.testing.assert_allclose(years["mining_royalty_usd"], royalty)
        np.testing.assert_allclose(years["income_tax_usd"], income)
        assert total["mining_royalty_usd"] > 0


def test_cash_adds_up_to_the_pit_value_minus_investment() -> None:
    """Dos cuentas independientes: años del plan y suma directa de los bloques del rajo."""
    out, finance = result(), config().finance
    checked = 0
    for name in SCENARIOS:
        years, total = out.plan[out.plan["scenario"] == name], summary(out, name)
        nested = out.nested[out.nested["scenario"] == name].set_index("revenue_factor")
        final = nested.loc[total["revenue_factor"]]
        if total["ore_t"] < final["ore_t"] * (1 - 1e-9):  # mineral perdido por margen o partida
            continue
        moved = (finance.sustaining_usd_t + finance.closure_usd_t) * total["total_t"]
        # Lo fijo que se paga sin mineral: gastos generales desde la mina y 30 % de la planta.
        t, runs = terms(), years[years["rock_t"] > 0]
        full = np.full(len(runs), 0.01e6)
        full[-1] *= total["operating_years"] % 1 or 1
        idle = np.maximum(full - runs["ore_t"], 0)
        plant = runs["year"] >= total["plant_start_year"]
        fixed = (idle * (t.ga_usd_t + 0.3 * t.processing_usd_t * plant)).sum()
        taxes = total["mining_royalty_usd"] + total["income_tax_usd"]
        assert years["cash_usd"].sum() == pytest.approx(
            final["value_usd"] - total["capex_usd"] - moved - fixed - taxes
        )
        assert years["recovered_ounces"].sum() == pytest.approx(final["recovered_ounces"])
        checked += 1
    assert checked


def test_risk_is_centred_on_the_base_case() -> None:
    # Las dos realizaciones promedian la ley de diseño y el precio promedia el base. El impuesto
    # recorta las ganancias y no devuelve pérdidas: el promedio queda algo bajo el caso base. Es sin
    # royalty minero, cuyos tramos dan saltos.
    total = summary(plans(graded(), config(copper_usd_t=1e4)), "sgs")
    assert total["mining_royalty_usd"] == 0
    assert total["npv_grade_p50_usd"] == pytest.approx(total["npv_usd"], rel=0.01)
    assert total["npv_grade_p50_usd"] < total["npv_usd"]
    assert total["npv_mean_usd"] == pytest.approx(total["npv_usd"], rel=0.1)
    assert total["npv_grade_p10_usd"] < total["npv_usd"] < total["npv_grade_p90_usd"]
    assert total["npv_price_p10_usd"] < total["npv_price_p50_usd"] < total["npv_price_p90_usd"]
    assert 0.9 < total["grade_share"] + total["price_share"] <= 1


def test_the_risk_model_repeats_the_plan_with_its_own_grades() -> None:
    """Con las onzas de diseño y el precio base, el riesgo da el mismo VAN que el plan."""
    data = graded()
    same = np.repeat(data.grades["ok"][:, None], 2, axis=1).astype(np.float32)
    out = plans(replace(data, realizations=same))
    total = summary(out, "ok")
    assert total["npv_grade_p50_usd"] == pytest.approx(total["npv_usd"], rel=1e-5)


def test_minimum_margin_raises_the_cutoff_and_drops_ore() -> None:
    data = graded()
    grid = build_pit_grid(data, FLAT, economics())
    saleable = np.ones(64, dtype=np.bool_)
    shell = nested_shells(data, grid, economics(), geomet(), "ok", saleable, FACTORS)
    margin = plant_margins(data, data.grades["ok"], economics(), geomet())
    table = unit_table(data, grid, shell, len(FACTORS), margin, saleable, (0.0, 10.0, 1e6))
    ore = table.ore_t.sum(axis=(0, 1))
    assert ore[0] >= ore[1] > ore[2] == 0
    schedule = config().schedule
    found = best_plans(table, terms())
    final = max(found)
    # Ningún plan probado supera al elegido.
    for lag in schedule.lag_benches:
        for level in range(2):
            other = evaluate_plan(table, (final,), lag, False, level, terms())
            assert other.npv_usd <= found[final].npv_usd + 1e-6
    assert summary(result(), "ok")["cutoff_gpt"] >= 0.269


def test_distribution_adds_up_to_one() -> None:
    table = result().distribution
    sums = table.groupby(["scenario", "risk"])["share"].sum()
    assert len(sums) == len(SCENARIOS) * len(RISKS)
    np.testing.assert_allclose(sums, 1)


def test_sensitivity_moves_in_the_expected_direction() -> None:
    table = result().sensitivity
    base = summary(result(), SENSITIVITY_SCENARIO)["npv_usd"]
    assert (table.loc[table["current"], "npv_usd"] == base).all()
    assert table["current"].sum() == len(PARAMETERS)

    def values(parameter: str) -> np.ndarray:
        return table[table["parameter"] == parameter]["npv_usd"].to_numpy()

    assert (np.diff(values("price_usd_oz")) > 0).all()
    for parameter in ("cost_factor", "capex_factor", "discount_rate"):
        assert (np.diff(values(parameter)) < 0).all()


def case_inputs() -> CaseInputs:
    return CaseInputs(result().case_blocks, result().case_benches)


def solve(**changes: float) -> MinePlan | None:
    case = replace(base_case(economics(), config()), **changes)
    return solve_case(case_inputs(), case, economics(), geomet(), config())


def test_a_case_reproduces_the_plan_and_its_sensitivity() -> None:
    """Las tablas de casos bastan para llegar a los mismos planes que el modelo completo."""
    base = solve()
    assert base is not None
    assert base.npv_usd == pytest.approx(summary(result(), SENSITIVITY_SCENARIO)["npv_usd"])
    others = result().sensitivity[~result().sensitivity["current"]]
    assert len(others) >= len(PARAMETERS)
    for r in others.to_dict("records"):
        found = solve(**{r["parameter"]: r["value"]})
        assert found is not None
        assert found.npv_usd == pytest.approx(r["npv_usd"])
        assert found.operating_years == pytest.approx(r["years"])


def test_case_years_add_up_to_the_plan() -> None:
    case = base_case(economics(), config())
    plan = solve()
    assert plan is not None
    years = case_years(case_inputs(), case, plan, economics(), geomet(), config())
    expected = result().plan[result().plan["scenario"] == SENSITIVITY_SCENARIO]
    for column in ("year", "rock_t", "ore_t", "cash_usd", "cumulative_npv_usd"):
        np.testing.assert_allclose(years[column], expected[column], err_msg=column)


def test_a_case_that_pays_nothing_has_no_plan() -> None:
    assert solve(price_usd_oz=11.0) is None


def test_several_changes_in_one_case() -> None:
    better, worse = solve(price_usd_oz=4400.0), solve(price_usd_oz=4400.0, cost_factor=1.2)
    assert better is not None
    assert worse is not None
    assert worse.npv_usd < better.npv_usd


def test_surface_has_the_phase_at_the_bottom() -> None:
    surface = result().surface
    dug = surface["sgs_m"] < surface["terrain_m"]
    assert (surface.loc[dug, "sgs_phase"] >= 1).all()
    assert surface["sgs_phase"].max() == summary(result(), "sgs")["phases"]
    # Un borde con apenas roca puede tener fase y quedar a la cota del terreno.
    intact = surface[surface["sgs_phase"] == 0]
    assert (intact["sgs_m"] == intact["terrain_m"]).all()


def test_the_pit_deepens_each_year_until_the_final_one() -> None:
    surface = result().surface.set_index(["ix", "iy"])
    floors = result().yearly_surface.pivot(index=["ix", "iy"], columns="year", values="floor_m")
    plan = result().plan[result().plan["scenario"] == SENSITIVITY_SCENARIO].set_index("year")
    moving = plan.index[plan["rock_t"] > 0]
    assert floors.columns.tolist() == moving.tolist()
    dug = surface[surface["sgs_m"] < surface["terrain_m"]]
    assert set(floors.index) == set(dug.index)
    steps = np.column_stack([dug["terrain_m"].reindex(floors.index), floors.to_numpy()])
    assert (np.diff(steps, axis=1) <= 1e-9).all()
    np.testing.assert_allclose(floors.iloc[:, -1], dug["sgs_m"].reindex(floors.index))
    # Lo que se ve salir es la roca del plan: el volumen de cada año sigue a sus toneladas.
    volume = -np.diff(steps, axis=1).sum(axis=0)
    np.testing.assert_allclose(
        np.cumsum(volume) / volume.sum(),
        plan["rock_t"].cumsum()[moving] / plan["rock_t"].sum(),
        atol=0.03,
    )


def test_report() -> None:
    text = build_plan_report(result(), economics(), config())
    assert "no es un reporte conforme a JORC" in text
    assert "VAN después de impuestos" in text
    assert "## Adónde va el dinero" in text
    assert "Precio 2 750 USD/oz (vigente)" in text
    assert "no un óptimo demostrado" in text
    assert " nan " not in text


def test_scenarios_without_a_pit_are_left_out() -> None:
    unsold = plans(inputs(as_ppm=1000.0))  # todo el mineral supera el límite de As
    assert set(unsold.summary["scenario"]) == {"ok", "sgs"}
    assert "sin vender As alto" not in build_plan_report(unsold, economics(), config())
    barren = replace(inputs(), classified=np.zeros(64, dtype=np.bool_))
    out = plans(replace(barren, realizations=np.zeros((0, 2), dtype=np.float32)))
    assert all(frame.empty for frame in result_frames(out))
    assert "Ningún rajo paga su desmonte" in build_plan_report(out, economics(), config())


@pytest.mark.parametrize(
    ("parameter", "value", "label"),
    [
        ("price_usd_oz", 2100.0, "Precio 2 100 USD/oz"),
        ("discount_rate", 0.08, "Descuento 8 %"),
        ("plant_mt_y", 3.5, "Planta 3.5 Mt/año"),
        ("mining_mt_y", 35.0, "Mina 35 Mt/año"),
        ("max_benches_y", 6, "6 bancos por fase y año"),
        ("cost_factor", 1.2, "Costos +20 %"),
        ("capex_factor", 1.0, "Inversión base"),
    ],
)
def test_labels(parameter: str, value: float, label: str) -> None:
    assert plan_label(parameter, value) == label


def test_main_writes_tables_and_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copytree(ROOT / "configs", tmp_path / "configs")
    (tmp_path / "pyproject.toml").touch()
    assert main(["--root", str(tmp_path)]) == 1
    assert "make viewer" in capsys.readouterr().err
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    project = PitProject(graded(), FLAT, economics(), geomet(), 0.5, gold, tmp_path / "reports", 7)
    monkeypatch.setattr(plan_io, "load_pit_project", lambda root: project)
    monkeypatch.setattr(plan_io, "load_mine_plan_config", lambda path: config())
    assert main(["--root", str(tmp_path)]) == 1
    assert "make prices" in capsys.readouterr().err
    prices().rename("gold_usd_oz").rename_axis("month").reset_index().to_parquet(
        gold / "gold_price_monthly.parquet"
    )
    assert main(["--root", str(tmp_path)]) == 0
    assert "reports/plan_minero.md" in capsys.readouterr().out
    for name, frame in zip(TABLES, result_frames(result()), strict=True):
        assert list(pd.read_parquet(gold / f"{name}.parquet").columns) == list(frame.columns)
    assert (tmp_path / "reports" / REPORT_NAME).is_file()
