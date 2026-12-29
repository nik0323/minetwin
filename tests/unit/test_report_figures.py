"""Figuras de impresión: lo que se dibuja es lo que dicen las tablas (tarea 11.1)."""

import json
from collections.abc import Iterator

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure

from minetwin.geostats.variography import Structure, VariogramModel
from minetwin.reporting import figures
from minetwin.reporting.key_figures import _Book, _by


@pytest.fixture(autouse=True)
def _close() -> Iterator[None]:
    yield
    plt.close("all")


def texts(figure: Figure) -> list[str]:
    figure.canvas.draw()
    found = [t.get_text() for ax in figure.axes for t in ax.texts]
    return [t for t in found if t]


def sensitivity(rows: list[tuple[str, float, bool, float]]) -> pd.DataFrame:
    table = pd.DataFrame(rows, columns=["parameter", "value", "current", "npv_usd"])
    return table.assign(npv_usd=table["npv_usd"] * 1e6)


def test_tornado_sorts_by_effect_and_skips_a_side_without_cases() -> None:
    table = sensitivity(
        [
            ("price_usd_oz", 2100, False, -50),
            ("price_usd_oz", 2750, True, 100),
            ("price_usd_oz", 4400, False, 900),
            ("mining_mt_y", 35, False, 60),
            ("mining_mt_y", 50, True, 100),
            ("mining_mt_y", 65, False, 80),
        ]
    )
    figure = figures.tornado(table)
    (ax,) = figure.axes
    labels = texts(figure)
    assert labels.index("Mina") < labels.index("Precio del oro")  # el de más efecto, arriba
    assert "35 Mt/año" in labels
    assert "65 Mt/año" not in labels  # también baja el VAN: se nombra solo el peor
    ends = sorted(round(b.get_x() + b.get_width()) for b in ax.patches)  # type: ignore[attr-defined]
    assert ends == [-50, 60, 900]


def test_npv_colors_split_at_zero() -> None:
    distribution = pd.DataFrame(
        {
            "scenario": "sgs",
            "risk": ["total"] * 2 + ["grade"] * 2,
            "low_usd": [-1e8, 0.0] * 2,
            "high_usd": [0.0, 1e8] * 2,
            "share": [0.4, 0.6, 0.0, 1.0],
        }
    )
    summary = pd.DataFrame({"scenario": ["sgs"], "npv_usd": [5e7]})
    ax = figures.npv_risk(distribution, summary).axes[0]
    colors = [plt.matplotlib.colors.to_hex(p.get_facecolor()) for p in ax.patches]  # type: ignore[attr-defined]
    assert colors == [figures.ORANGE, figures.BLUE]
    assert [round(p.get_height()) for p in ax.patches] == [40, 60]  # type: ignore[attr-defined]


def test_nested_pits_marks_the_best_plan() -> None:
    table = pd.DataFrame(
        {
            "scenario": "sgs",
            "revenue_factor": [0.5, 0.7, 1.0],
            "value_usd": [1e8, 2e8, 3e8],
            "npv_plan_usd": [1e7, 9e7, 5e7],
        }
    )
    assert "elegido: 90" in texts(figures.nested_pits(table))


def test_ml_bars_average_the_repeats() -> None:
    rows = [
        (repeat, scheme, model, "TOTAL", 0.4 + 0.2 * repeat)
        for repeat in (0, 1)
        for scheme in ("random", "hole", "pad", "block")
        for model in ("kriging", "domain_mean", "geochem")
    ]
    metrics = pd.DataFrame(rows, columns=["repeat", "scheme", "model", "domain", "r2"])
    assert texts(figures.ml_schemes(metrics)) == ["0.50"] * 12


def test_section_cuts_where_most_rock_is_dug() -> None:
    xs, ys = np.arange(5.0, 100.0, 10.0), (5.0, 25.0)
    blocks = pd.DataFrame(
        [(x, y, z, 1000.0 if y == 25.0 else 10.0) for x in xs for y in ys for z in (2.5, 7.5)],
        columns=["x", "y", "z", "au_ppb_ok"],
    )
    surface = pd.DataFrame(
        [(x, y, 10.0, 10.0 - (8.0 if y == 25.0 else 1.0)) for x in xs for y in ys],
        columns=["x", "y", "terrain_m", "sgs_m"],
    )
    ax = figures.section(blocks, surface).axes[0]
    drawn = np.ma.compressed(np.ma.asarray(ax.collections[0].get_array()))
    assert drawn == pytest.approx(np.full(len(drawn), 1.0))  # la fila rica, en g/t


def test_variogram_model_line_reaches_its_sill() -> None:
    model = VariogramModel(0.2, (Structure(0.8, 50.0, 50.0, 50.0),), 0.0, 0.0)
    models = pd.DataFrame(
        [(d, "au_ppb_cap_ns", json.dumps(model.to_dict())) for d in ("BX", "MB")],
        columns=["domain", "variable", "model_json"],
    )
    experimental = pd.DataFrame(
        [
            ("BX", "au_ppb_cap_ns", "mayor", 10.0, 0.5, 100),
            ("BX", "au_ppb_cap_ns", "mayor", 20.0, 9.0, 5),
        ],
        columns=["domain", "variable", "direction", "mean_distance_m", "gamma", "n_pairs"],
    )
    ax = figures.variograms(experimental, models).axes[0]
    assert float(np.asarray(ax.lines[0].get_ydata())[-1]) == pytest.approx(1.0)
    assert len(np.asarray(ax.collections[0].get_offsets())) == 1  # la clase con 5 pares no va


def test_figures_table_lookup_and_repeated_names() -> None:
    frame = pd.DataFrame({"domain": ["BX", "MB"], "case": ["a", "b"], "value": [1.0, 2.0]})
    assert _by(frame, "domain")["MB"]["value"] == 2.0
    assert _by(frame, "domain", "case")[("BX", "a")]["value"] == 1.0
    book = _Book()
    book.add("a.b", 0.1234, "prueba (%)", 1, 100)
    assert book.figures["a.b"].text == "12.3"
    with pytest.raises(ValueError, match=r"a\.b"):
        book.add("a.b", 1, "otra")


def test_variograms_need_the_model_of_each_domain() -> None:
    models = pd.DataFrame({"domain": ["BX"], "variable": ["au_ppb_cap"], "model_json": ["{}"]})
    with pytest.raises(KeyError, match="BX / au_ppb_cap_ns"):
        figures.variograms(pd.DataFrame(), models)
