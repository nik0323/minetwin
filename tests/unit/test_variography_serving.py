"""Variografía que explora la web (tarea 9.3)."""

import numpy as np
import pandas as pd

from minetwin.geostats.variography_io import build_variography, tables
from minetwin.geostats.variography_views import build_views
from minetwin.serving.variography import TABLES, build_variography_views
from minetwin.serving.web_store import TableKey
from tests.unit.test_variography_io import composites, config


def variography_tables() -> dict[TableKey, pd.DataFrame]:
    """Las tablas de `TABLES`, calculadas sobre los compósitos sintéticos."""
    settings = config()
    experimental, maps, models, azimuths = tables(
        build_variography(composites(), settings, 7), settings.min_pairs
    )
    fan, sections = build_views(composites(), {"A": 0.0}, settings, 7)
    return {
        ("variography", "experimental"): experimental,
        ("variography", "maps"): maps,
        ("variography", "models"): models,
        ("variography_views", "fan"): fan,
        ("variography_views", "sections"): sections,
        ("variography_views", "azimuths"): azimuths,
        ("estimation", "composites"): composites(),
    }


def test_the_tables_are_the_declared_ones() -> None:
    assert set(variography_tables()) == set(TABLES)


def test_each_domain_brings_its_model_directions_and_maps() -> None:
    source = variography_tables()
    (found,) = build_variography_views(source, config())["items"]
    model = source[("variography", "models")].query("variable == 'au_ppb_cap_ns'").iloc[0]
    assert found["domain"] == "A"
    assert found["azimuth_deg"] == model["azimuth_deg"]
    reach = max(s["range_major_m"] for s in found["structures"])
    assert reach == model["range_major_m"]
    assert set(found["maps"]) == {"horizontal", "mayor", "menor"}
    assert set(found["directions"]) == {f"{a:g}" for a in np.arange(0, 180, 15)}
    points = composites().query("domain == 'A'")[["x_mid", "y_mid", "z_mid"]]
    np.testing.assert_allclose(found["center"], points.median())


def test_the_chosen_direction_has_the_lowest_score() -> None:
    (found,) = build_variography_views(variography_tables(), config())["items"]
    best = min(found["scores"], key=found["scores"].__getitem__)
    assert float(best) == found["azimuth_deg"]


def test_only_well_supported_classes_are_sent() -> None:
    (found,) = build_variography_views(variography_tables(), config())["items"]
    rows = [r for part in found["directions"].values() for r in part]
    rows += [r for part in found["maps"].values() for r in part]
    assert rows
    assert min(r[-1] for r in rows) >= found["min_pairs"] == config().min_pairs


def test_the_limits_of_the_fit_and_the_model_of_the_grade_are_sent() -> None:
    source = variography_tables()
    found = build_variography_views(source, config())
    assert found["covered_m"] == config().max_lag_m
    assert found["range_limit_m"] == 1.5 * config().max_lag_m
    grade = source[("variography", "models")].query("variable == 'au_ppb_cap'").iloc[0]
    assert found["items"][0]["grade"]["nugget"] == grade["nugget"]
