"""Rajo: grilla, escenarios, sensibilidad y reporte (`minetwin.economics.pit_io`)."""

import functools
import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.block_model.resources import GRAMS_PER_OZ
from minetwin.config import (
    EconomicsConfig,
    GeometConfig,
    find_project_root,
    load_economics_config,
    load_geomet_config,
)
from minetwin.economics.pit_io import (
    PARAMETERS,
    REPORT_NAME,
    SCENARIO_COLUMNS,
    SCENARIOS,
    SENSITIVITY_COLUMNS,
    TABLES,
    PitInputs,
    PitResult,
    build_pit_grid,
    build_pit_report,
    build_pits,
    load_pit_project,
    main,
    parameter_label,
    pit_inputs,
)
from minetwin.economics.terrain import Terrain
from minetwin.geostats.sgs_io import ZARR_NAME, to_dataset, write_zarr
from tests.unit.test_geomet_io import block_model, resources_run, sgs_run
from tests.unit.test_geomet_io import run as geomet_run

ROOT = find_project_root(Path(__file__).parent)
FLAT = Terrain(np.array([[0.0, 0.0, 100.0]]))
CUTOFF_GPT = 0.5


def economics() -> EconomicsConfig:
    return load_economics_config(ROOT / "configs" / "economics.yaml")


def geomet() -> GeometConfig:
    return load_geomet_config(ROOT / "configs" / "geomet.yaml")


def inputs(as_ppm: float = 50.0, top_level: int = 0) -> PitInputs:
    """Cuerpo de 40 × 40 × 20 m (4 × 4 × 4 bloques), con techo a 20 m bajo un terreno a 100 m.

    La mitad oeste tiene 10 g/t y la este nada. Dos realizaciones: 5 y 15 g/t en el mineral.
    """
    index = np.stack(np.meshgrid(*[np.arange(4)] * 3, indexing="ij"), axis=-1).reshape(-1, 3)
    grade = np.where(index[:, 0] < 2, 10.0, 0.0)
    realizations = (grade[:, None] * np.array([0.5, 1.5])).astype(np.float32)
    n = len(index)
    return PitInputs(
        index=index,
        origin=np.array([5.0, 5.0, 62.5 + top_level * 5.0]),
        size_m=np.array([10.0, 10.0, 5.0]),
        domain=np.full(n, "BX", dtype=object),
        tonnes=np.full(n, 500 * 2.65),
        classified=np.ones(n, dtype=np.bool_),
        as_ppm=np.full(n, as_ppm),
        grades={"ok": grade, "sgs": realizations.mean(axis=1, dtype=np.float64)},
        realizations=realizations,
    )


@functools.cache
def result() -> PitResult:
    return build_pits(inputs(), FLAT, economics(), geomet(), CUTOFF_GPT)


def row(out: PitResult, name: str) -> dict[str, float]:
    records = out.scenarios.set_index("scenario").to_dict("index")
    return {str(k): v for k, v in records[name].items()}


def test_grid_conserves_the_rock_under_the_terrain() -> None:
    grid = build_pit_grid(inputs(), FLAT, economics())
    nx, ny, nz = grid.shape
    assert grid.corner[2] == 60
    assert nz * grid.cell_m[2] == 40  # del fondo del modelo al terreno
    # Todo tiene 2.65 t/m³, dentro y fuera del sólido.
    assert grid.rock_t.sum() == pytest.approx(nx * 20 * ny * 20 * 40 * 2.65)
    assert grid.in_rock.all()
    # Banco superior: centro a 5 m de profundidad.
    np.testing.assert_allclose(
        grid.mining_usd[0, 0, -1], 4000 * 2.65 * (2.75 + 0.0021 * 5), rtol=1e-9
    )


def test_blocks_above_the_terrain_are_air() -> None:
    raised = inputs(top_level=6)  # de 90 a 110 m: la mitad de arriba queda en el aire
    out = build_pits(raised, FLAT, economics(), geomet(), CUTOFF_GPT)
    above = raised.index[:, 2] >= 2
    np.testing.assert_array_equal(out.blocks["above_terrain"], above)
    assert not out.blocks.loc[above, "pit_ok"].any()
    lost, total = out.airborne["ok"]
    assert lost == pytest.approx(total / 2)
    assert row(out, "ok")["ounces"] == pytest.approx(total / 2)
    # Las onzas que se comparan con los recursos tampoco cuentan el aire.
    whole = build_pits(inputs(), FLAT, economics(), geomet(), CUTOFF_GPT).selected
    assert out.selected["mean"] == pytest.approx(whole["mean"] / 2)
    assert out.selected["each"] == pytest.approx(whole["each"] / 2)
    text = build_pit_report(out, economics(), geomet(), CUTOFF_GPT)
    assert "tampoco se cuentan en los recursos" in text


def test_terrain_below_the_model_leaves_no_rock_and_no_pit() -> None:
    low = Terrain(np.array([[0.0, 0.0, 10.0]]))
    assert build_pit_grid(inputs(), low, economics()).rock_t.sum() == 0
    out = build_pits(inputs(), low, economics(), geomet(), CUTOFF_GPT)
    assert (out.scenarios["value_usd"] == 0).all()
    assert out.blocks["above_terrain"].all()


def test_pit_value_matches_a_hand_calculation() -> None:
    config, out = economics(), result()
    base = row(out, "ok")
    ore_t = 32 * 500 * 2.65
    assert base["ore_t"] == pytest.approx(ore_t)
    assert base["au_gpt"] == pytest.approx(10.0)
    assert base["recovered_ounces"] == pytest.approx(ore_t * 10 * 0.92 / GRAMS_PER_OZ)
    # As de 50 ppm: 0.09 % en el concentrado, sin penalidad.
    ounces = 10 * 0.92 / GRAMS_PER_OZ
    margin = (ounces * 0.9 * (2750 - 10) - 0.05 * 150) * (1 - 0.015) - 12
    haul = base["total_t"] * config.costs.mining_usd_t
    deepest = base["total_t"] * (config.costs.mining_usd_t + 0.0021 * 40)
    assert ore_t * margin - deepest < base["value_usd"] < ore_t * margin - haul
    assert base["floor_msnm"] == 60
    assert base["max_depth_m"] == 40


def test_pit_walls_respect_the_slope() -> None:
    surface = result().surface
    depth = (surface["terrain_m"] - surface["ok_m"]).to_numpy()
    xy = surface[["x", "y"]].to_numpy()
    deep = depth == 40
    assert deep.any()
    assert (surface["ok_m"] <= surface["terrain_m"]).all()
    # A 45° con bancos de 10 m: a d metros del fondo hay que bajar al menos 40 − d − 10.
    distance = np.hypot(*(xy[:, None] - xy[None, deep]).transpose(2, 0, 1)).min(axis=1)
    assert (depth >= 40 - distance - 10).all()


def test_realizations_are_evaluated_with_fixed_destinations() -> None:
    base, simulated = row(result(), "ok"), row(result(), "sgs")
    # El OK y la media de las realizaciones coinciden: mismo rajo y mismo valor.
    for a in (base, simulated):
        assert a["value_usd"] == pytest.approx(a["value_ok_usd"])
        assert a["value_usd"] == pytest.approx(a["value_mean_usd"])
        assert a["value_p10_usd"] < a["value_p50_usd"] < a["value_p90_usd"]
        # Realizaciones de 5 y 15 g/t: P10 y P90 a 0.6 y 1.4 veces la media.
        assert a["recovered_ounces_p10"] == pytest.approx(0.6 * a["recovered_ounces"])
        assert a["recovered_ounces_p90"] == pytest.approx(1.4 * a["recovered_ounces"])


def test_high_arsenic_is_a_penalty_or_cannot_be_sold() -> None:
    # 1 000 ppm → 1.8 % en el concentrado: sobre el 1 % que se negocia.
    out = build_pits(inputs(as_ppm=1000.0), FLAT, economics(), geomet(), CUTOFF_GPT)
    base, unsold = row(out, "ok"), row(out, "ok_as")
    assert base["value_usd"] < row(result(), "ok")["value_usd"]
    assert base["as_concentrate_pct"] == pytest.approx(1.8)
    assert base["high_arsenic_share"] == 1
    assert unsold["ore_t"] == unsold["value_usd"] == unsold["total_t"] == 0
    assert np.isnan(unsold["strip_ratio"])
    assert np.isnan(unsold["max_depth_m"])


def test_unclassified_blocks_are_waste() -> None:
    out = build_pits(
        replace(
            inputs(),
            classified=np.zeros(64, dtype=np.bool_),
            realizations=np.zeros((0, 2), dtype=np.float32),
        ),
        FLAT,
        economics(),
        geomet(),
        CUTOFF_GPT,
    )
    assert (out.scenarios["total_t"] == 0).all()
    assert out.surface.empty
    assert out.airborne["ok"] == (0.0, 0.0)
    assert "—" in build_pit_report(out, economics(), geomet(), CUTOFF_GPT)


def test_sensitivity_moves_in_the_expected_direction() -> None:
    table = result().sensitivity
    assert list(table.columns) == list(SENSITIVITY_COLUMNS)
    assert set(table["parameter"]) == set(PARAMETERS)
    ok = table[table["grade"] == "ok"]
    current = ok[ok["current"]]
    assert len(current) == len(PARAMETERS)
    assert (current["value_usd"] == row(result(), "ok")["value_usd"]).all()

    def values(parameter: str) -> np.ndarray:
        return ok[ok["parameter"] == parameter].sort_values("value")["value_usd"].to_numpy()

    assert (np.diff(values("price_usd_oz")) > 0).all()
    assert (np.diff(values("slope_deg")) >= 0).all()
    assert (np.diff(values("cost_factor")) < 0).all()
    assert (np.diff(values("density_factor")) > 0).all()


def test_density_sensitivity_only_touches_its_domains() -> None:
    other = replace(inputs(), domain=np.full(64, "MB", dtype=object))
    table = build_pits(other, FLAT, economics(), geomet(), CUTOFF_GPT).sensitivity
    density = table[(table["parameter"] == "density_factor") & (table["grade"] == "ok")]
    assert density["value_usd"].nunique() == 1


def test_tables_and_report() -> None:
    out = result()
    assert list(out.scenarios.columns) == list(SCENARIO_COLUMNS)
    assert list(out.scenarios["scenario"]) == list(SCENARIOS)
    assert out.blocks["ore_ok"].sum() == 32
    assert not (out.blocks["ore_ok"] & ~out.blocks["pit_ok"]).any()
    text = build_pit_report(out, economics(), geomet(), CUTOFF_GPT)
    assert "no es un reporte conforme a JORC" in text
    assert "no es el valor del proyecto" in text
    assert "Ley de corte marginal:** 0.27 g/t" in text
    assert "se contradicen" not in text


def test_report_warns_about_contradictory_collars() -> None:
    text = build_pit_report(
        replace(result(), conflicts_m=np.array([35.0, 72.0])), economics(), geomet(), CUTOFF_GPT
    )
    assert "En 2 plataformas los datos se contradicen" in text
    assert "hasta 72 m" in text


def test_choosing_with_the_mean_yields_fewer_ounces_than_in_each_realization() -> None:
    # Dos bloques que se turnan entre 0.1 y 0.8 g/t: la media, 0.45, no pasa el corte.
    data = replace(
        inputs(),
        classified=np.arange(64) < 2,
        grades={"ok": np.full(64, 0.45), "sgs": np.full(64, 0.45)},
        realizations=np.array([[0.1, 0.8], [0.8, 0.1]], dtype=np.float32),
    )
    selected = build_pits(data, FLAT, economics(), geomet(), CUTOFF_GPT).selected
    assert selected["mean"] == 0
    assert selected["each"] == pytest.approx(500 * 2.65 * 0.8 / GRAMS_PER_OZ)


def test_pit_floor_never_rises_over_the_terrain() -> None:
    slope = Terrain(np.array([[0.0, 20.0, 100.0], [200.0, 20.0, 180.0]]))
    surface = build_pits(inputs(), slope, economics(), geomet(), CUTOFF_GPT).surface
    assert (surface["ok_m"] < surface["terrain_m"]).any()
    assert (surface["ok_m"] <= surface["terrain_m"]).all()


@pytest.mark.parametrize(
    ("parameter", "value", "label"),
    [
        ("price_usd_oz", 2100.0, "Precio 2 100 USD/oz"),
        ("slope_deg", 40.0, "Talud 40°"),
        ("cost_factor", 1.2, "Costos +20 %"),
        ("density_factor", 0.9, "Densidad BX y SK -10 %"),
        ("density_factor", 1.0, "Densidad BX y SK base"),
        ("terrain_shift_m", -40.0, "Terreno -40 m"),
        ("terrain_shift_m", 0.0, "Terreno base"),
    ],
)
def test_parameter_labels(parameter: str, value: float, label: str) -> None:
    assert parameter_label(parameter, value, economics()) == label


def test_inputs_from_other_block_models_are_rejected() -> None:
    blocks, values = block_model(), sgs_run().values
    classes, metallurgy = resources_run().blocks, geomet_run().blocks
    densities = {"A": 2.7, "B": 2.5}

    def join(c: pd.DataFrame, g: pd.DataFrame) -> PitInputs:
        return pit_inputs(blocks, values, c, g, densities, (10.0, 10.0, 5.0), "au_ppb_ok")

    out = join(classes, metallurgy)
    assert out.realizations.shape == (out.classified.sum(), values.shape[1])
    np.testing.assert_allclose(
        out.origin + out.index[-1] * out.size_m, blocks[["x", "y", "z"]].iloc[-1]
    )
    with pytest.raises(ValueError, match="make resources"):
        join(classes.iloc[1:], metallurgy)
    with pytest.raises(ValueError, match="make geomet"):
        join(classes, metallurgy.iloc[1:])


def test_main_writes_tables_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    shutil.copytree(ROOT / "configs", tmp_path / "configs")
    text = (ROOT / "configs" / "densities.yaml").read_text(encoding="utf-8")
    (tmp_path / "configs" / "densities.yaml").write_text(
        text.replace("  BX: 2.65", "  A: 2.7\n  B: 2.5\n  BX: 2.65"), encoding="utf-8"
    )
    (tmp_path / "pyproject.toml").touch()
    assert main(["--root", str(tmp_path)]) == 1
    assert "make viewer" in capsys.readouterr().err
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    blocks = block_model()
    top = float(blocks["z"].max())
    pd.DataFrame(
        {
            "hole_id": ["A", "B", "Q12"],
            "x_m": [0.0, 400.0, 200.0],
            "y_m": [0.0, 0.0, 200.0],
            "z_msnm": [top + 30, top + 40, top + 900],
        }
    ).to_parquet(gold / "viewer_collars.parquet")
    samples = pd.DataFrame(
        {
            "hole_id": ["A", "Q12"],
            "x_mid": [200.0, 200.0],
            "y_mid": [0.0, 200.0],
            "z_mid": [top + 38, top + 800],
            "for_estimation": [True, False],
        }
    )
    samples.to_parquet(gold / "intervals_merged.parquet")
    blocks.to_parquet(gold / "block_model.parquet")
    write_zarr(to_dataset(sgs_run(), "au_ppb_sgs"), gold / ZARR_NAME)
    resources_run().blocks.to_parquet(gold / "block_class.parquet")
    geomet_run().blocks.to_parquet(gold / "block_geomet.parquet")
    assert main(["--root", str(tmp_path)]) == 0
    assert "reports/rajo.md" in capsys.readouterr().out
    for name in TABLES:
        assert (gold / f"{name}.parquet").is_file()
    assert (tmp_path / "reports" / REPORT_NAME).is_file()
    terrain = load_pit_project(tmp_path).terrain  # sin el collar ni la muestra de Q12
    assert len(terrain.pads) == 2
    assert np.concatenate([terrain.pads, terrain.contacts])[:, 2].max() == top + 40
