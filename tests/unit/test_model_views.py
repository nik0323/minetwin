"""Resúmenes de las páginas de rocas, estimación, recursos, mina y precio (tarea 9.7)."""

import pandas as pd
import pytest
from api.schemas_data import MineView, PricesView, ResourcesView, RocksView, ValidationView

from minetwin.serving.model_views import (
    build_mine,
    build_prices,
    build_resources,
    build_rocks,
    build_validation,
)


def test_only_known_contacts_of_the_estimation_are_sent_with_their_profile() -> None:
    grades = {"near_a_gpt": 1.0, "near_b_gpt": 0.5, "far_a_gpt": 1.5, "far_b_gpt": 0.2}
    pair = {"domain_a": "BX", "domain_b": "MB", **grades}
    classes = pd.DataFrame(
        [
            {"level": "estimación", "pair": "BX|MB", "n_contacts": 9, "kind": "duro", **pair},
            {"level": "estimación", "pair": "BX|NR", "n_contacts": 1, "kind": "sin datos", **pair},
            {"level": "litológico", "pair": "BX|MB", "n_contacts": 7, "kind": "blando", **pair},
        ]
    )
    point = {"domain": "BX", "au_gpt": 1.0, "metres": 3.0, "pair": "BX|MB"}
    profiles = pd.DataFrame(
        [
            {"level": "estimación", "distance_m": 1.0, **point},
            {"level": "estimación", "distance_m": -1.0, **point},
            {"level": "litológico", "distance_m": 5.0, **point},
        ]
    )
    percentiles = dict.fromkeys(("p10_gpt", "p25_gpt", "p50_gpt", "p75_gpt", "p90_gpt"), 0.1)
    row = {"domain": "BX", "n": 3, "metres": 6.0, "mean_gpt": 1.0, "cv": 2.0, "max_gpt": 9.0}
    stats = pd.DataFrame([{"level": lv, **row, **percentiles} for lv in ("estimación", "otro")])
    found = build_rocks(
        {
            ("domains", "domain_grade_stats"): stats,
            ("domains", "contact_classes"): classes,
            ("domains", "contact_profiles"): profiles,
        }
    )
    view = RocksView.model_validate({"disclaimer": "x", **found})
    assert [c.kind for c in view.contacts] == ["duro"]
    assert [p.distance_m for p in view.contacts[0].profile] == [-1.0, 1.0]
    assert len(view.rocks) == 1


def test_validation_is_in_grams_and_missing_composites_are_null() -> None:
    whole = pd.DataFrame(
        {
            "domain": ["BX"],
            "ok_mean": [930.0],
            "nn_mean": [743.0],
            "difference": [0.25],
            "difference_low": [0.11],
            "difference_high": [0.44],
        }
    )
    crossval = pd.DataFrame({"domain": ["BX"], "scheme": ["pad"], "n": [10.0], "skill": [0.15]})
    swaths = pd.DataFrame(
        {
            "domain": ["BX"],
            "axis": ["z"],
            "band_center": [2005.0],
            "blocks": [4],
            "ok_mean": [500.0],
            "nn_mean": [400.0],
            "composite_mean": [float("nan")],
        }
    )
    simulation = pd.DataFrame(
        {
            "domain": ["BX"],
            "realizations": [10],
            "ns_mean": [0.01],
            "ns_variance": [0.99],
            "variogram_error": [0.1],
        }
    )
    found = build_validation(
        {
            ("validation", "global"): whole,
            ("validation", "summary"): crossval,
            ("validation", "swaths"): swaths,
            ("simulation", "summary"): simulation,
        }
    )
    view = ValidationView.model_validate({"disclaimer": "x", **found})
    assert view.bias[0].ok_mean == pytest.approx(0.93)
    assert view.swaths[0].ok_mean == pytest.approx(0.5)
    assert view.swaths[0].composite_mean is None


def test_resources_say_how_much_gold_lies_above_the_terrain() -> None:
    ix, iy = [0, 0, 1, 1], [0, 1, 0, 1]
    surface = pd.DataFrame({"ix": ix, "iy": iy, "x": ix, "y": iy, "terrain_m": 100.0})
    cells = pd.DataFrame(
        {
            # Bajo el terreno; sobre él; pobre; sin clasificar. Solo cuentan las dos primeras.
            "x": 0.0,
            "y": 0.0,
            "z": [90.0, 110.0, 110.0, 110.0],
            "ok": [3.0, 1.0, 0.1, 9.0],
            "blocks": [16, 16, 16, 16],
            "category": ["Inferido", "Indicado", "Inferido", "Sin clasificar"],
        }
    )
    cases = [
        f"{n}_{c}" for n in ("tonnes", "grade_gpt", "ounces") for c in ("p10", "p50", "p90", "ok")
    ]
    row = {"domain": "TOTAL", "cutoff_gpt": 0.5}
    summary = pd.DataFrame(
        [{**row, "category": c, **dict.fromkeys(cases, 1.0)} for c in ("Clasificado", "Inferido")]
    )
    metal = pd.DataFrame([{**row, "recovered_ounces_ok": 0.8, "recovery_ok": 0.8}])
    limits = {"as_from_ppm": 0.0, "as_to_ppm": float("inf")}
    bins = pd.DataFrame([{**row, **limits, "ounces": 1.0, "recovered_ounces": 0.8}])
    slopes = pd.DataFrame(
        {"slope_per_decade": [0.1], "current": [True], "recovered_ounces_ok": [0.8]}
    )
    found = build_resources(
        {
            ("resources", "summary"): summary,
            ("geomet", "summary"): metal,
            ("geomet", "bins"): bins,
            ("geomet", "sensitivity"): slopes,
            ("estimation", "cells"): cells,
            ("plan", "surface"): surface,
        },
        0.5,
    )
    view = ResourcesView.model_validate({"disclaimer": "x", **found})
    assert view.above_terrain == pytest.approx(0.25)
    assert view.arsenic[0].as_to_ppm is None
    assert view.recovery[0].recovery_ok == 0.8


def test_the_mine_joins_the_pit_and_the_plan_of_each_scenario() -> None:
    pits = pd.DataFrame(
        {
            "scenario": ["ok", "sgs"],
            "total_t": [9.0, 8.0],
            "ore_t": [3.0, 2.0],
            "value_usd": 1.0,
            "max_depth_m": 200.0,
        }
    )
    plans = pd.DataFrame(
        {
            "scenario": ["sgs", "ok"],
            "ore_t": [1.0, 1.5],
            "recovered_ounces": 1.0,
            "npv_usd": 1.0,
            "irr": [None, 0.1],
            "negative_share": 0.4,
            "npv_grade_p50_usd": 0.5,
        }
    )
    pit = {"total_t": 1.0, "ore_t": 1.0, "strip_ratio": 1.0, "recovered_ounces": 1.0}
    money = {"value_usd": 1.0, "npv_plan_usd": 1.0, "price_usd_oz": 1.0, "phase": 0}
    nested = pd.DataFrame(
        [
            {"scenario": s, "revenue_factor": f, **pit, **money}
            for s in ("ok", "sgs")
            for f in (2, 1)
        ]
    )
    year = {"stage": "operacion", "rock_t": 1.0, "ore_t": 1.0, "au_gpt": None}
    gold = dict.fromkeys(("recovered_ounces", "recovered_ounces_p10", "recovered_ounces_p90"), 1.0)
    years = pd.DataFrame([{"scenario": "sgs", "year": y, **year, **gold} for y in (2, 1)])
    found = build_mine(
        {
            ("pit", "scenarios"): pits,
            ("plan", "nested"): nested,
            ("plan", "years"): years,
            ("plan", "summary"): plans,
        }
    )
    view = MineView.model_validate({"disclaimer": "x", **found})
    assert [p.revenue_factor for p in view.nested] == [1, 2]
    assert [y.year for y in view.years] == [1, 2]
    sgs = next(s for s in view.scenarios if s.scenario == "sgs")
    assert (sgs.ore_t_pit, sgs.ore_t_plan, sgs.irr) == (2.0, 1.0, None)


def test_prices_compare_only_gold() -> None:
    months = pd.to_datetime(["2026-10-01", "2026-11-01"])
    found = build_prices(
        {
            ("prices", "prices"): pd.DataFrame(
                {"month": months, "gold_usd_oz": [4105.0, 3821.0], "silver_usd_oz": 50.0}
            ),
            ("prices", "summary"): pd.DataFrame(
                {"metal": ["gold", "silver"], "statistic": "last", "value_usd_oz": [3821.0, 47.0]}
            ),
            ("prices", "crosscheck"): pd.DataFrame(
                {
                    "metal": ["gold", "gold", "silver"],
                    "month": pd.to_datetime(["1980-12-01", "2024-12-01", "2025-01-01"]),
                    "relative_difference": [-0.02, 0.01, 0.9],
                }
            ),
            ("prices", "sources"): pd.DataFrame(
                {"name": ["pink", "cochilco_silver"], "role": "r", "citation": "c", "url": "u"}
            ),
        },
        2750.0,
    )
    view = PricesView.model_validate({"disclaimer": "x", **found})
    assert view.months[-1] == ("2026-11", 3821.0)
    assert view.means == {"last": 3821.0}
    assert (view.check.months, view.check.worst, view.check.worst_month) == (2, 0.02, "1980-12")
    assert (view.check.first, view.check.last) == ("1980-12", "2024-12")
    assert [s.name for s in view.sources] == ["pink"]
