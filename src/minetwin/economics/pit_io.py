"""Rajo óptimo: grilla, escenarios, sensibilidad, tablas y reporte (tarea 6.2).

Entradas (gold): `block_model` (4.2), `block_model_sgs.zarr` (5.1), `block_class` (5.3),
`block_geomet` (6.1) y, para el terreno, `viewer_collars` (2.6) e `intervals_merged` (2.2).

Cada bloque del modelo decide su destino (planta o botadero) y ocho de ellos forman un bloque de
rajo. El límite sale de `minetwin.economics.pit_optimization`. Hay cuatro escenarios: leyes del OK o
media de la SGS, y As con penalidad lineal o invendible sobre el nivel de negociación.

Salidas: gold `block_value`, `pit_scenarios`, `pit_sensitivity`, `pit_surface` y `reports/rajo.md`.
"""

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.block_model.resources import GRAMS_PER_OZ
from minetwin.block_model.resources_io import CLASS_TABLE, load_realizations
from minetwin.config import (
    CostsConfig,
    EconomicsConfig,
    GeometConfig,
    find_project_root,
    load_contrast_config,
    load_densities_config,
    load_economics_config,
    load_geomet_config,
    load_kriging_config,
    load_project_config,
    load_solids_config,
)
from minetwin.drillholes.merged import MERGED_TABLE, estimation_intervals
from minetwin.economics.block_value import (
    fixed_cost,
    grade_value,
    marginal_cutoff,
    mining_cost,
)
from minetwin.economics.pit_optimization import optimal_pit, precedence_offsets
from minetwin.economics.terrain import (
    Terrain,
    pad_conflicts,
    raise_over_samples,
    terrain_errors,
    terrain_from_collars,
)
from minetwin.geomet.geomet_io import BLOCK_TABLE as GEOMET_TABLE
from minetwin.geomet.geomet_io import DISCLAIMER, UNCLASSIFIED
from minetwin.geomet.recovery import arsenic_in_concentrate, arsenic_penalty, gold_recovery
from minetwin.geostats.kriging_io import grade_prefix
from minetwin.geostats.sgs_io import ZARR_NAME
from minetwin.io.parquet import write_parquet_atomic

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
BoolArray = NDArray[np.bool_]

VALUE_TABLE: Final = "block_value"
SCENARIO_TABLE: Final = "pit_scenarios"
SENSITIVITY_TABLE: Final = "pit_sensitivity"
SURFACE_TABLE: Final = "pit_surface"
TABLES: Final = (VALUE_TABLE, SCENARIO_TABLE, SENSITIVITY_TABLE, SURFACE_TABLE)
REPORT_NAME: Final = "rajo.md"
SCENARIOS: Final[dict[str, tuple[str, bool]]] = {
    "ok": ("ok", False),
    "sgs": ("sgs", False),
    "ok_as": ("ok", True),
    "sgs_as": ("sgs", True),
}
"""Escenario → (leyes, el As sobre el nivel de negociación impide vender)."""
SCENARIO_LABELS: Final = {
    "ok": "Kriging",
    "sgs": "Simulación (media)",
    "ok_as": "Kriging, sin vender As alto",
    "sgs_as": "Simulación, sin vender As alto",
}
SCENARIO_COLUMNS: Final = (
    "scenario",
    "grade",
    "arsenic_unsaleable",
    "total_t",
    "ore_t",
    "waste_t",
    "strip_ratio",
    "au_gpt",
    "ounces",
    "recovered_ounces",
    "recovered_ounces_p10",
    "recovered_ounces_p50",
    "recovered_ounces_p90",
    "value_usd",
    "value_ok_usd",
    "value_mean_usd",
    "value_p10_usd",
    "value_p50_usd",
    "value_p90_usd",
    "as_ppm",
    "as_concentrate_pct",
    "high_arsenic_share",
    "floor_msnm",
    "max_depth_m",
    "area_m2",
)
"""Un rajo por fila. `value_usd` y las onzas usan las leyes con que se diseñó; `value_ok_usd`, las
del OK; media y percentiles, las realizaciones, sin cambiar rajo ni destinos. Valor sin descontar ni
restar inversión. `high_arsenic_share`: mineral (fracción de t) cuyo concentrado supera el nivel de
negociación."""
SENSITIVITY_COLUMNS: Final = (
    "grade",
    "parameter",
    "value",
    "current",
    "total_t",
    "ore_t",
    "strip_ratio",
    "recovered_ounces",
    "value_usd",
)
PARAMETERS: Final = (
    "price_usd_oz",
    "slope_deg",
    "cost_factor",
    "density_factor",
    "terrain_shift_m",
)


@dataclass(frozen=True)
class PitInputs:
    """Bloques del modelo con todo lo que decide su valor (mismo orden en todos los arreglos).

    Attributes:
        index: `(i, j, k)` de cada bloque.
        origin: centro del bloque `(0, 0, 0)` (m, m, msnm).
        size_m: tamaño del bloque en x, y, z (m).
        domain: dominio de cada bloque.
        tonnes: toneladas de cada bloque.
        classified: el bloque tiene categoría de recursos.
        as_ppm: As (ppm); NaN sin Au estimado.
        grades: leyes de Au (g/t) por fuente (`ok`, `sgs`); NaN sin estimar.
        realizations: Au de los bloques clasificados `(clasificados, realizaciones)` (g/t).
    """

    index: IntArray
    origin: FloatArray
    size_m: FloatArray
    domain: NDArray[np.object_]
    tonnes: FloatArray
    classified: BoolArray
    as_ppm: FloatArray
    grades: dict[str, FloatArray]
    realizations: NDArray[np.float32]


@dataclass(frozen=True)
class PitGrid:
    """Grilla de bloques de rajo que cubre el depósito y el talud a su alrededor.

    Attributes:
        shape: bloques de rajo en x, y, z.
        corner: esquina inferior de la grilla (m, m, msnm).
        cell_m: tamaño del bloque de rajo (m).
        rock_t: toneladas de roca por bloque de rajo.
        mining_usd: costo de extraer cada bloque de rajo (USD).
        terrain: cota media del terreno por columna (msnm).
        cell: bloque de rajo (índice plano) de cada bloque del modelo.
        in_rock: el bloque del modelo está bajo el terreno.
    """

    shape: tuple[int, int, int]
    corner: FloatArray
    cell_m: FloatArray
    rock_t: FloatArray
    mining_usd: FloatArray
    terrain: FloatArray
    cell: IntArray
    in_rock: BoolArray


@dataclass(frozen=True)
class Pit:
    """Un rajo óptimo.

    Attributes:
        mined: bloques de rajo extraídos.
        inside: bloques del modelo dentro del rajo.
        ore: de ellos, los que van a planta.
        value_usd: valor con las leyes de diseño (USD, sin descontar).
    """

    mined: BoolArray
    inside: BoolArray
    ore: BoolArray
    value_usd: float


@dataclass(frozen=True)
class PitResult:
    """Tablas del rajo y datos para el reporte.

    Attributes:
        blocks: tabla `block_value`.
        scenarios: `SCENARIO_COLUMNS`.
        sensitivity: `SENSITIVITY_COLUMNS`.
        surface: tabla `pit_surface`.
        terrain_mae_m: error absoluto medio del terreno al predecir plataformas (m).
        pads: plataformas usadas para el terreno.
        contacts: muestras de sondaje que obligaron a subirlo.
        conflicts_m: desnivel de las plataformas que contradicen a un sondaje vecino (m).
        selected: por fuente de leyes, onzas clasificadas sobre la ley de corte eligiendo con la
            media de las realizaciones (`mean`) y mediana de elegir en cada una (`each`).
        airborne: por fuente de leyes, onzas clasificadas sobre la ley de corte que quedan sobre el
            terreno, y el total.
    """

    blocks: pd.DataFrame
    scenarios: pd.DataFrame
    sensitivity: pd.DataFrame
    surface: pd.DataFrame
    terrain_mae_m: float
    pads: int
    contacts: int
    conflicts_m: FloatArray
    selected: dict[str, float]
    airborne: dict[str, tuple[float, float]]


def build_pit_grid(inputs: PitInputs, terrain: Terrain, config: EconomicsConfig) -> PitGrid:
    """Arma la grilla de bloques de rajo.

    Un bloque del modelo es roca si su centro está bajo el terreno. Lo que rodea a los bloques del
    modelo, bajo el terreno, es estéril de densidad `waste_density_t_m3`.

    Args:
        inputs: bloques del modelo.
        terrain: superficie del terreno.
        config: `configs/economics.yaml`.

    Returns:
        Grilla con margen lateral para el talud más profundo. Si el terreno queda bajo todo el
        modelo, no tiene roca.
    """
    factor = np.asarray(config.pit.block_factor, dtype=np.int64)
    cell_m = inputs.size_m * factor
    low = inputs.index.min(axis=0) // factor
    high = inputs.index.max(axis=0) // factor
    bottom = float(inputs.origin[2] + (low[2] * factor[2] - 0.5) * inputs.size_m[2])
    height = max(terrain.top - bottom, 0.0)
    margin = np.ceil(height / np.tan(np.radians(config.pit.slope_deg)) / cell_m[:2])
    low[:2] -= margin.astype(np.int64) + 1
    high[:2] += margin.astype(np.int64) + 1
    high[2] = low[2] + max(int(np.ceil(height / cell_m[2])), 1) - 1
    shape = high - low + 1
    nx, ny, nz = (int(n) for n in shape)
    first = low * factor  # primer bloque del modelo de la grilla

    fine_x = inputs.origin[0] + (first[0] + np.arange(nx * factor[0])) * inputs.size_m[0]
    fine_y = inputs.origin[1] + (first[1] + np.arange(ny * factor[1])) * inputs.size_m[1]
    grid_x, grid_y = np.meshgrid(fine_x, fine_y, indexing="ij")
    surface = terrain.elevation(np.column_stack([grid_x.ravel(), grid_y.ravel()]))
    fine = surface.reshape(grid_x.shape)
    base = float(inputs.origin[2] + first[2] * inputs.size_m[2])
    levels = np.clip(np.ceil((fine - base) / inputs.size_m[2]), 0, nz * factor[2]).astype(np.int64)

    def per_column(values: np.ndarray) -> np.ndarray:
        """Suma los bloques del modelo de cada columna de rajo."""
        return np.asarray(values.reshape(nx, int(factor[0]), ny, int(factor[1])).sum(axis=(1, 3)))

    rock = np.stack(
        [per_column(np.clip(levels - k * factor[2], 0, factor[2])) for k in range(nz)], axis=2
    )
    local = inputs.index - first
    inside = local[:, 2] < nz * factor[2]
    in_rock = np.zeros(len(local), dtype=np.bool_)
    in_rock[inside] = local[inside, 2] < levels[local[inside, 0], local[inside, 1]]
    where = local // factor
    where[:, 2] = np.minimum(where[:, 2], nz - 1)
    cell = np.ravel_multi_index((where[:, 0], where[:, 1], where[:, 2]), (nx, ny, nz))
    cells = nx * ny * nz
    modelled = np.bincount(cell[in_rock], minlength=cells).reshape(nx, ny, nz)
    waste_t = (rock - modelled) * float(np.prod(inputs.size_m)) * config.pit.waste_density_t_m3
    rock_t = waste_t + np.bincount(
        cell[in_rock], weights=inputs.tonnes[in_rock], minlength=cells
    ).reshape(nx, ny, nz)
    column = per_column(fine) / float(factor[0] * factor[1])
    corner = inputs.origin + (first - 0.5) * inputs.size_m
    centre_z = corner[2] + (np.arange(nz) + 0.5) * cell_m[2]
    cost = mining_cost(column[:, :, None] - centre_z, config.costs)
    return PitGrid((nx, ny, nz), corner, cell_m, rock_t, rock_t * cost, column, cell, in_rock)


def plant_margins(
    inputs: PitInputs, grade: FloatArray, economics: EconomicsConfig, geomet: GeometConfig
) -> FloatArray:
    """Margen de planta de cada bloque (USD/t); NaN sin ley."""
    return block_margins(inputs.as_ppm, grade, economics, geomet)


def block_margins(
    as_ppm: FloatArray, grade: FloatArray, economics: EconomicsConfig, geomet: GeometConfig
) -> FloatArray:
    """Margen de planta desde las leyes.

    Args:
        as_ppm: As de cada bloque (ppm).
        grade: ley de Au (g/t); NaN sin estimar.
        economics: precio y costos.
        geomet: recuperación y penalidad.

    Returns:
        USD/t de mineral, sin el costo de mina; NaN sin ley.
    """
    recovery = gold_recovery(as_ppm, geomet.recovery)
    fixed = fixed_cost(
        arsenic_penalty(as_ppm, geomet.penalty),
        geomet.penalty.mass_pull,
        economics.revenue,
        economics.costs,
    )
    return np.asarray(grade * grade_value(recovery, economics.revenue) - fixed, dtype=np.float64)


def over_arsenic_limit(inputs: PitInputs, geomet: GeometConfig) -> BoolArray:
    """Bloques cuyo concentrado supera el As que se negocia caso a caso."""
    concentrate = arsenic_in_concentrate(inputs.as_ppm, geomet.penalty)
    return np.asarray(concentrate > geomet.penalty.case_by_case_pct, dtype=np.bool_)


def find_pit(
    inputs: PitInputs,
    grid: PitGrid,
    margin_usd_t: FloatArray,
    saleable: BoolArray,
    offsets: IntArray,
    within: BoolArray | None = None,
) -> Pit:
    """Rajo de mayor valor para un juego de márgenes.

    Args:
        inputs: bloques del modelo.
        grid: grilla de rajo.
        margin_usd_t: margen de planta por bloque del modelo (USD/t; NaN = sin ley).
        saleable: bloques que se pueden vender.
        offsets: precedencias del talud.
        within: rajo que contiene al que se busca, si se conoce. No cambia el resultado; lo
            acelera.

    Returns:
        Rajo óptimo; vacío si nada paga su desmonte.
    """
    ore = grid.in_rock & inputs.classified & saleable & (np.nan_to_num(margin_usd_t) > 0)
    gain = np.bincount(
        grid.cell[ore],
        weights=(margin_usd_t * inputs.tonnes)[ore],
        minlength=int(np.prod(grid.shape)),
    ).reshape(grid.shape)
    value = gain - grid.mining_usd
    rock = grid.rock_t > 0 if within is None else within
    whole = np.where(rock, np.rint(value), 0).astype(np.int64)
    mined = optimal_pit(whole, rock, offsets, margin=True)
    inside = mined.ravel()[grid.cell] & grid.in_rock
    return Pit(mined, inside, ore & inside, float(value[mined].sum()))


def _describe(
    name: str,
    pit: Pit,
    inputs: PitInputs,
    grid: PitGrid,
    economics: EconomicsConfig,
    geomet: GeometConfig,
) -> dict[str, object]:
    """Fila de `pit_scenarios`."""
    source, unsaleable = SCENARIOS[name]
    ore, tonnes = pit.ore, inputs.tonnes[pit.ore]
    total, ore_t = float(grid.rock_t[pit.mined].sum()), float(tonnes.sum())
    recovery = gold_recovery(inputs.as_ppm[ore], geomet.recovery)
    metal = tonnes * inputs.grades[source][ore] / GRAMS_PER_OZ
    ok = np.nan_to_num(plant_margins(inputs, inputs.grades["ok"], economics, geomet)[ore])
    haul = float(grid.mining_usd[pit.mined].sum())
    # Con rajo y destinos fijos, el valor de cada realización es lineal en sus leyes.
    rows = np.flatnonzero(ore[inputs.classified])
    simulated = inputs.realizations[rows].astype(np.float64)
    ounces = (tonnes * recovery / GRAMS_PER_OZ) @ simulated
    per_ounce = float(grade_value(np.ones(1), economics.revenue)[0]) * GRAMS_PER_OZ
    costs = (
        -float(plant_margins(inputs, np.zeros(len(ore)), economics, geomet)[ore] @ tonnes) + haul
    )
    values = ounces * per_ounce - costs
    oz10, oz50, oz90 = np.percentile(ounces, [10, 50, 90])
    v10, v50, v90 = np.percentile(values, [10, 50, 90])
    as_ppm = float(inputs.as_ppm[ore] @ tonnes) / ore_t if ore_t > 0 else np.nan
    bench = np.arange(grid.shape[2]) * grid.cell_m[2] + grid.corner[2]
    depth = np.where(pit.mined, grid.terrain[:, :, None] - bench, -np.inf)
    empty = not pit.mined.any()
    return {
        "scenario": name,
        "grade": source,
        "arsenic_unsaleable": unsaleable,
        "total_t": total,
        "ore_t": ore_t,
        "waste_t": total - ore_t,
        "strip_ratio": (total - ore_t) / ore_t if ore_t > 0 else np.nan,
        "au_gpt": float(metal.sum()) * GRAMS_PER_OZ / ore_t if ore_t > 0 else np.nan,
        "ounces": float(metal.sum()),
        "recovered_ounces": float(metal @ recovery),
        "recovered_ounces_p10": float(oz10),
        "recovered_ounces_p50": float(oz50),
        "recovered_ounces_p90": float(oz90),
        "value_usd": pit.value_usd,
        "value_ok_usd": float(ok @ tonnes) - haul,
        "value_mean_usd": float(values.mean()),
        "value_p10_usd": float(v10),
        "value_p50_usd": float(v50),
        "value_p90_usd": float(v90),
        "as_ppm": as_ppm,
        "as_concentrate_pct": float(arsenic_in_concentrate(np.array([as_ppm]), geomet.penalty)[0]),
        "high_arsenic_share": float(tonnes[over_arsenic_limit(inputs, geomet)[ore]].sum()) / ore_t
        if ore_t > 0
        else np.nan,
        "floor_msnm": np.nan if empty else float(bench[pit.mined.any(axis=(0, 1))].min()),
        "max_depth_m": np.nan if empty else float(depth.max()),
        "area_m2": float(pit.mined.any(axis=2).sum() * np.prod(grid.cell_m[:2])),
    }


def scaled_costs(costs: CostsConfig, factor: float) -> CostsConfig:
    """Todos los costos multiplicados por `factor` (adimensional)."""
    return CostsConfig(**{key: value * factor for key, value in costs.model_dump().items()})


def _variant(
    parameter: str,
    value: float,
    inputs: PitInputs,
    terrain: Terrain,
    economics: EconomicsConfig,
) -> tuple[PitInputs, Terrain, EconomicsConfig]:
    """Entradas con un solo parámetro cambiado."""
    if parameter == "price_usd_oz":
        revenue = economics.revenue.model_copy(update={"price_usd_oz": value})
        return inputs, terrain, economics.model_copy(update={"revenue": revenue})
    if parameter == "slope_deg":
        pit = economics.pit.model_copy(update={"slope_deg": value})
        return inputs, terrain, economics.model_copy(update={"pit": pit})
    if parameter == "cost_factor":
        costs = scaled_costs(economics.costs, value)
        return inputs, terrain, economics.model_copy(update={"costs": costs})
    if parameter == "density_factor":
        scaled = np.isin(inputs.domain.astype(str), economics.sensitivity.density_domains)
        tonnes = np.where(scaled, inputs.tonnes * value, inputs.tonnes)
        return replace(inputs, tonnes=tonnes), terrain, economics
    return inputs, replace(terrain, shift_m=value), economics


def _current(parameter: str, economics: EconomicsConfig) -> float:
    return {
        "price_usd_oz": economics.revenue.price_usd_oz,
        "slope_deg": economics.pit.slope_deg,
        "terrain_shift_m": 0.0,
    }.get(parameter, 1.0)


def slope_offsets(grid: PitGrid, economics: EconomicsConfig) -> IntArray:
    """Precedencias con el cono exacto en toda la altura de la grilla."""
    return precedence_offsets(grid.cell_m.tolist(), economics.pit.slope_deg, grid.shape[2])


def _sensitivity(
    base: dict[str, Pit],
    grid: PitGrid,
    inputs: PitInputs,
    terrain: Terrain,
    economics: EconomicsConfig,
    geomet: GeometConfig,
) -> pd.DataFrame:
    """Rajo óptimo con cada valor alternativo, de a un parámetro."""
    rows: list[dict[str, object]] = []

    def add(
        source: str, parameter: str, value: float, pit: Pit, used: PitInputs, on: PitGrid
    ) -> None:
        tonnes = used.tonnes[pit.ore]
        recovery = gold_recovery(used.as_ppm[pit.ore], geomet.recovery)
        total, ore_t = float(on.rock_t[pit.mined].sum()), float(tonnes.sum())
        rows.append(
            {
                "grade": source,
                "parameter": parameter,
                "value": value,
                "current": value == _current(parameter, economics),
                "total_t": total,
                "ore_t": ore_t,
                "strip_ratio": (total - ore_t) / ore_t if ore_t > 0 else np.nan,
                "recovered_ounces": float(
                    (tonnes * recovery) @ used.grades[source][pit.ore] / GRAMS_PER_OZ
                ),
                "value_usd": pit.value_usd,
            }
        )

    saleable = np.ones(len(inputs.tonnes), dtype=np.bool_)
    for parameter in PARAMETERS:
        for source in base:
            add(source, parameter, _current(parameter, economics), base[source], inputs, grid)
        for value in getattr(economics.sensitivity, parameter):
            used, ground, varied = _variant(parameter, value, inputs, terrain, economics)
            changed = build_pit_grid(used, ground, varied)
            offsets = slope_offsets(changed, varied)
            for source in base:
                margin = plant_margins(used, used.grades[source], varied, geomet)
                pit = find_pit(used, changed, margin, saleable, offsets)
                add(source, parameter, value, pit, used, changed)
    out = pd.DataFrame(rows, columns=list(SENSITIVITY_COLUMNS))
    order = out["parameter"].map({name: k for k, name in enumerate(PARAMETERS)})
    out = out.assign(order=order).sort_values(["order", "grade", "value"])
    return out[list(SENSITIVITY_COLUMNS)].reset_index(drop=True)


def pit_surface(
    mined: dict[str, BoolArray], grid: PitGrid, labels: dict[str, IntArray] | None = None
) -> pd.DataFrame:
    """Terreno y fondo de cada rajo por columna, en la caja que contiene a todos.

    Args:
        mined: bloques extraídos de cada rajo, en la grilla.
        grid: grilla de rajo.
        labels: por rajo, un número por bloque (p. ej. su fase); se toma el del bloque más alto.

    Returns:
        `ix`, `iy`, `x`, `y`, `terrain_m`, `<rajo>_m` y, con `labels`, `<rajo>_phase` (0 = intacto).
    """
    touched = np.any([m.any(axis=2) for m in mined.values()], axis=0)
    names = [f"{name}_m" for name in mined] + [f"{name}_phase" for name in labels or {}]
    if not touched.any():
        return pd.DataFrame(columns=["ix", "iy", "x", "y", "terrain_m", *names])
    where = np.argwhere(touched)
    low = np.maximum(where.min(axis=0) - 6, 0)
    high = np.minimum(where.max(axis=0) + 7, touched.shape)
    box = (slice(low[0], high[0]), slice(low[1], high[1]))
    ix, iy = np.meshgrid(np.arange(low[0], high[0]), np.arange(low[1], high[1]), indexing="ij")
    terrain = grid.terrain[box]
    data = {
        "ix": ix.ravel() - low[0],
        "iy": iy.ravel() - low[1],
        "x": (grid.corner[0] + (ix.ravel() + 0.5) * grid.cell_m[0]),
        "y": (grid.corner[1] + (iy.ravel() + 0.5) * grid.cell_m[1]),
        "terrain_m": terrain.ravel(),
    }
    for name, cells in mined.items():
        inside, lowest = cells[box].any(axis=2), cells[box].argmax(axis=2)
        floor = grid.corner[2] + lowest * grid.cell_m[2]
        # En el borde, un banco con apenas roca puede tener su piso sobre la cota media.
        data[f"{name}_m"] = np.where(inside, np.minimum(floor, terrain), terrain).ravel()
        if labels is not None:
            highest = cells.shape[2] - 1 - cells[box][:, :, ::-1].argmax(axis=2)
            label = np.take_along_axis(labels[name][box], highest[:, :, None], axis=2)[:, :, 0]
            data[f"{name}_phase"] = np.where(inside, label, 0).ravel()
    return pd.DataFrame(data)


def _selected_ounces(inputs: PitInputs, cutoff_gpt: float) -> dict[str, float]:
    """Onzas de la SGS sobre la ley de corte, eligiendo con la media o en cada realización."""
    tonnes = inputs.tonnes[inputs.classified]
    mean = inputs.grades["sgs"][inputs.classified]
    each = [
        float(tonnes @ np.where(grade >= cutoff_gpt, grade, 0.0)) for grade in inputs.realizations.T
    ]
    return {
        "mean": float(tonnes @ np.where(mean >= cutoff_gpt, mean, 0.0)) / GRAMS_PER_OZ,
        "each": float(np.median(each)) / GRAMS_PER_OZ,
    }


def build_pits(
    inputs: PitInputs,
    terrain: Terrain,
    economics: EconomicsConfig,
    geomet: GeometConfig,
    cutoff_gpt: float,
) -> PitResult:
    """Valor de bloque, rajo de cada escenario y sensibilidad.

    Args:
        inputs: bloques del modelo.
        terrain: superficie del terreno.
        economics: `configs/economics.yaml`.
        geomet: `configs/geomet.yaml`.
        cutoff_gpt: ley de corte del proyecto (g/t), solo para informar el recurso sobre el terreno.

    Returns:
        Tablas del rajo.
    """
    grid = build_pit_grid(inputs, terrain, economics)
    offsets = slope_offsets(grid, economics)
    margins = {s: plant_margins(inputs, g, economics, geomet) for s, g in inputs.grades.items()}
    too_high = over_arsenic_limit(inputs, geomet)
    pits: dict[str, Pit] = {}
    for name, (source, unsaleable) in SCENARIOS.items():
        saleable = ~too_high if unsaleable else np.ones(len(too_high), dtype=np.bool_)
        pits[name] = find_pit(inputs, grid, margins[source], saleable, offsets)
    blocks = pd.DataFrame(inputs.index, columns=["i", "j", "k"]).assign(
        domain=inputs.domain,
        above_terrain=~grid.in_rock,
        **{f"margin_{source}_usd_t": margin for source, margin in margins.items()},
        **{f"pit_{name}": pit.inside for name, pit in pits.items()},
        **{f"ore_{name}": pit.ore for name, pit in pits.items()},
    )
    airborne = {}
    for source, grade in inputs.grades.items():
        reported = inputs.classified & (np.nan_to_num(grade) >= cutoff_gpt)
        ounces = inputs.tonnes * np.nan_to_num(grade) / GRAMS_PER_OZ
        airborne[source] = (
            float(ounces[reported & ~grid.in_rock].sum()),
            float(ounces[reported].sum()),
        )
    errors = terrain_errors(terrain) if len(terrain.pads) > 1 else np.array([np.nan])
    return PitResult(
        blocks,
        pd.DataFrame(
            [_describe(name, pit, inputs, grid, economics, geomet) for name, pit in pits.items()],
            columns=list(SCENARIO_COLUMNS),
        ),
        _sensitivity(
            {"ok": pits["ok"], "sgs": pits["sgs"]}, grid, inputs, terrain, economics, geomet
        ),
        pit_surface({name: pit.mined for name, pit in pits.items()}, grid),
        float(np.abs(errors).mean()),
        len(terrain.pads),
        len(terrain.contacts),
        pad_conflicts(terrain, float(grid.cell_m[0])),
        _selected_ounces(inputs, cutoff_gpt),
        airborne,
    )


def pit_inputs(
    blocks: pd.DataFrame,
    simulated: NDArray[np.float32],
    classes: pd.DataFrame,
    geomet: pd.DataFrame,
    densities: dict[str, float],
    size_m: Sequence[float],
    grade_column: str,
) -> PitInputs:
    """Reúne las tablas de las tareas anteriores en `PitInputs`.

    Args:
        blocks: gold `block_model`.
        simulated: Au SGS `(bloques, realizaciones)` (ppb), en el orden de `blocks`.
        classes: gold `block_class` (una fila por bloque simulado, mismo orden).
        geomet: gold `block_geomet` (una fila por bloque con Au del OK, mismo orden).
        densities: densidad por dominio (t/m³).
        size_m: tamaño del bloque (m).
        grade_column: columna de Au del OK (ppb).

    Returns:
        Entradas del rajo.

    Raises:
        ValueError: si las tablas son de modelos de bloques distintos.
    """
    keys = ["i", "j", "k"]
    index = blocks[keys].to_numpy(dtype=np.int64)
    done = np.isfinite(simulated).all(axis=1)
    ok = blocks[grade_column].to_numpy(dtype=np.float64) / 1000
    known = np.isfinite(ok)
    if not np.array_equal(index[done], classes[keys].to_numpy()):
        raise ValueError(
            "block_class no corresponde a los bloques simulados: corre `make resources`"
        )
    if not np.array_equal(index[known], geomet[keys].to_numpy()):
        raise ValueError("block_geomet no corresponde al modelo de bloques: corre `make geomet`")
    classified = np.zeros(len(blocks), dtype=np.bool_)
    classified[done] = (classes["category"] != UNCLASSIFIED).to_numpy(dtype=np.bool_)
    as_ppm = np.full(len(blocks), np.nan)
    as_ppm[known] = geomet["as_ppm"].to_numpy(dtype=np.float64)
    classified &= known
    realizations = simulated[classified] / np.float32(1000)
    mean = np.full(len(blocks), np.nan)
    # Solo los clasificados pueden ser mineral: al resto le basta con no tener ley.
    mean[classified] = realizations.mean(axis=1, dtype=np.float64)
    domain = blocks["domain"].astype(str)
    size = np.asarray(size_m, dtype=np.float64)
    centre = blocks[["x", "y", "z"]].to_numpy(dtype=np.float64)
    return PitInputs(
        index,
        centre[0] - index[0] * size,
        size,
        domain.to_numpy(dtype=object),
        np.asarray(domain.map(densities), dtype=np.float64) * float(np.prod(size)),
        classified,
        as_ppm,
        {"ok": ok, "sgs": mean},
        realizations,
    )


def fmt(value: float, digits: int = 0) -> str:
    """Número con espacio como separador de miles (— si no es finito)."""
    if not np.isfinite(value):
        return "—"
    return f"{value:,.{digits}f}".replace(",", " ")


def markdown_table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """Tabla Markdown con la primera columna a la izquierda."""
    align = ["---", *["---:"] * (len(header) - 1)]
    return "\n".join("| " + " | ".join(r) + " |" for r in (header, align, *rows))


def parameter_label(parameter: str, value: float, economics: EconomicsConfig) -> str:
    """Rótulo de un valor de la sensibilidad, p. ej. `Talud 40°`.

    Args:
        parameter: uno de `PARAMETERS`.
        value: valor del parámetro.
        economics: `configs/economics.yaml` (dominios cuya densidad se varía).

    Returns:
        Texto para tablas y figuras.
    """
    if parameter == "price_usd_oz":
        return f"Precio {fmt(value)} USD/oz"
    if parameter == "slope_deg":
        return f"Talud {value:g}°"
    if parameter == "terrain_shift_m":
        return f"Terreno {value:+g} m" if value else "Terreno base"
    change = f"{100 * (value - 1):+.0f} %" if value != 1 else "base"
    if parameter == "cost_factor":
        return f"Costos {change}"
    return f"Densidad {' y '.join(economics.sensitivity.density_domains)} {change}"


def build_pit_report(
    result: PitResult, economics: EconomicsConfig, geomet: GeometConfig, cutoff_gpt: float
) -> str:
    """Reporte Markdown del rajo.

    Args:
        result: salida de `build_pits`.
        economics: `configs/economics.yaml`.
        geomet: `configs/geomet.yaml`.
        cutoff_gpt: ley de corte del proyecto (g/t).

    Returns:
        Texto de `reports/rajo.md`.
    """
    r, c, p = economics.revenue, economics.costs, economics.pit
    rows = {str(x["scenario"]): x for x in result.scenarios.to_dict("records")}

    def f(name: str, column: str, scale: float = 1.0, digits: int = 0) -> str:
        return fmt(float(rows[name][column]) / scale, digits)

    table = [
        [
            SCENARIO_LABELS[name],
            f(name, "total_t", 1e6, 1),
            f(name, "ore_t", 1e6, 1),
            f(name, "strip_ratio", 1, 2),
            f(name, "au_gpt", 1, 2),
            f(name, "ounces", 1e3),
            f(name, "recovered_ounces", 1e3),
            f(name, "value_usd", 1e6),
            f(name, "as_concentrate_pct", 1, 2),
            f(name, "max_depth_m"),
        ]
        for name in rows
    ]
    checks = [
        [
            SCENARIO_LABELS[name],
            f(name, "value_ok_usd", 1e6),
            f(name, "value_mean_usd", 1e6),
            f"{f(name, 'value_p50_usd', 1e6)} ({f(name, 'value_p10_usd', 1e6)}–"
            f"{f(name, 'value_p90_usd', 1e6)})",
            f"{f(name, 'recovered_ounces_p50', 1e3)} ({f(name, 'recovered_ounces_p10', 1e3)}–"
            f"{f(name, 'recovered_ounces_p90', 1e3)})",
        ]
        for name in rows
    ]
    pairs = result.sensitivity.pivot(index=["parameter", "value"], columns="grade")
    varied = [
        [
            parameter_label(parameter, float(value), economics)
            + (" (vigente)" if value == _current(parameter, economics) else ""),
            *(
                fmt(float(pairs.loc[(parameter, value), (column, source)]) / scale, digits)
                for source in ("ok", "sgs")
                for column, scale, digits in (
                    ("ore_t", 1e6, 1),
                    ("strip_ratio", 1.0, 2),
                    ("recovered_ounces", 1e3, 0),
                    ("value_usd", 1e6, 0),
                )
            ),
        ]
        for parameter in PARAMETERS
        for value in sorted(pairs.loc[parameter].index)
    ]
    clean, dirty = np.zeros(1), np.array([1000.0])
    cutoffs = [
        float(
            marginal_cutoff(
                gold_recovery(a, geomet.recovery),
                arsenic_penalty(a, geomet.penalty),
                geomet.penalty.mass_pull,
                r,
                c,
            )[0]
        )
        for a in (clean, dirty)
    ]
    lost, total = result.airborne["ok"]
    lost_sgs, total_sgs = result.airborne["sgs"]
    conflicts = (
        f"En {len(result.conflicts_m)} plataformas los datos se contradicen: un sondaje vecino "
        f"cortó roca hasta {fmt(float(result.conflicts_m.max()))} m más arriba, casi encima; puede "
        "ser un error de collar o de desviación. "
        if len(result.conflicts_m)
        else ""
    )

    def share(part: float, whole: float) -> str:
        return fmt(100 * part / whole, 1) if whole > 0 else "—"

    sections = [
        "# Valor de bloque y rajo óptimo (tarea 6.2)",
        f"> **{DISCLAIMER}.** No hay topografía, ensayos metalúrgicos, geotecnia ni costos del "
        "proyecto: todo eso está supuesto. El valor del rajo **no es el valor del proyecto**: no "
        "descuenta el tiempo ni resta la inversión.",
        "## Método\n\n"
        "**Valor de bloque.** Cada bloque clasificado de 10 × 10 × 5 m va a planta si su margen es "
        f"positivo: `[Au × rec × {r.payable:g} × ({fmt(r.price_usd_oz)} − {r.refining_usd_oz:g}) − "
        f"{geomet.penalty.mass_pull:g} × {r.concentrate_usd_t:g} − penalidad As] × "
        f"(1 − {r.royalty:g}) − {c.processing_usd_t:g} − {c.ga_usd_t:g}` (USD/t). Si no, va a "
        f"botadero. Extraer cuesta {c.mining_usd_t:g} USD/t más {c.mining_depth_usd_t_m:g} por "
        "metro bajo el terreno.\n\n"
        f"**Ley de corte marginal:** {cutoffs[0]:.2f} g/t sin As y {cutoffs[1]:.2f} g/t con 1 000 "
        f"ppm. La del proyecto en las tareas anteriores es {cutoff_gpt:g} g/t.\n\n"
        f"**Rajo.** Cierre de valor máximo por pseudoflow (ADR-029), talud de {p.slope_deg:g}°, "
        "bloques de 20 × 20 × 10 m que suman el valor de sus ocho bloques. Lo que está fuera de "
        f"los sólidos es estéril de {p.waste_density_t_m3:g} t/m³.\n\n"
        f"**Terreno.** Interpolado desde {result.pads} plataformas de sondajes. Al predecir cada "
        f"una con las demás, el error absoluto medio es {fmt(result.terrain_mae_m)} m. Donde un "
        "sondaje cortó roca sobre esa superficie, se sube hasta la muestra "
        f"({fmt(result.contacts)} puntos): es la superficie más suave que respeta los datos, no el "
        f"terreno real. {conflicts}Los "
        "bloques del modelo que quedan sobre esa superficie son aire: "
        f"{fmt(lost / 1e3)} koz del OK ({share(lost, total)} % del recurso sobre {cutoff_gpt:g} "
        f"g/t) y {fmt(lost_sgs / 1e3)} koz de la SGS ({share(lost_sgs, total_sgs)} %).",
        "## Rajos\n\n"
        + markdown_table(
            [
                "Escenario",
                "Total (Mt)",
                "Mineral (Mt)",
                "Estéril/mineral",
                "Au (g/t)",
                "koz",
                "koz recuperables",
                "Valor (MUSD)",
                "As del concentrado (%)",
                "Profundidad máx. (m)",
            ],
            table,
        )
        + "\n\nLeyes, onzas y valor con las leyes de diseño de cada escenario. *Sin vender As "
        f"alto*: el material cuyo concentrado supera {geomet.penalty.case_by_case_pct:g} % de As "
        "va a botadero. Es un extremo, porque mezclar podría salvar una parte. En los rajos que "
        f"sí lo venden es el {fmt(100 * float(rows['ok']['high_arsenic_share']))} % del mineral "
        f"(OK) y el {fmt(100 * float(rows['sgs']['high_arsenic_share']))} % (SGS).",
        "## Cada rajo con las otras leyes\n\n"
        + markdown_table(
            [
                "Rajo diseñado con",
                "Valor OK (MUSD)",
                "Valor medio SGS (MUSD)",
                "Valor P50 (P10–P90)",
                "koz recuperables P50 (P10–P90)",
            ],
            checks,
        )
        + "\n\nRajo y destino de cada bloque quedan fijos; solo cambian las leyes. La banda mide "
        "la variabilidad del Au con el resto conocido: no incluye precio, terreno, densidad ni As."
        "\n\n**Por qué el recurso de la SGS no se ve aquí.** `reports/recursos.md` elige los "
        f"bloques sobre {cutoff_gpt:g} g/t en cada realización, como si se conociera su ley: "
        f"{fmt(result.selected['each'] / 1e3)} koz (P50). Un rajo fija el destino una sola vez, "
        f"con la media, y sobre el mismo corte quedan {fmt(result.selected['mean'] / 1e3)} koz. "
        "El control de leyes durante la operación recuperaría parte de esa diferencia.",
        "## Sensibilidad\n\nUn parámetro a la vez, volviendo a optimizar el rajo (As con "
        "penalidad).\n\n"
        + markdown_table(
            [
                "Caso",
                *(
                    f"{title} {source}"
                    for source in ("OK", "SGS")
                    for title in ("Mineral (Mt)", "E/M", "koz rec.", "Valor (MUSD)")
                ),
            ],
            varied,
        ),
        "## Qué no incluye\n\n"
        "- Inversión, capital de trabajo, cierre, impuestos y tiempo: el VAN es de la 6.3. Al no "
        "descontar, el rajo sale más grande que el que se elegiría.\n"
        "- Rampas, bermas y ancho mínimo de minado. Con rampas el talud global sería más tendido.\n"
        "- Dilución y pérdidas de minado (3 % cada una en Fenix).\n"
        "- Todo el recurso es Inferido: en un estudio real no podría sustentar reservas.\n"
        "- El As no varía entre realizaciones, así que la SGS sale algo optimista (ver "
        "`reports/geometalurgia.md`).",
    ]
    return "\n\n".join(sections) + "\n"


@dataclass(frozen=True)
class PitProject:
    """Todo lo que se lee del repositorio para optimizar el rajo.

    Attributes:
        inputs: bloques del modelo.
        terrain: superficie del terreno.
        economics: `configs/economics.yaml`.
        geomet: `configs/geomet.yaml`.
        cutoff_gpt: ley de corte del proyecto (g/t).
        gold: carpeta gold.
        reports: carpeta de reportes.
        seed: semilla global.
    """

    inputs: PitInputs
    terrain: Terrain
    economics: EconomicsConfig
    geomet: GeometConfig
    cutoff_gpt: float
    gold: Path
    reports: Path
    seed: int


def terrain_points(collars: pd.DataFrame, merged: pd.DataFrame) -> tuple[FloatArray, FloatArray]:
    """Collares y muestras que fijan el terreno, sin los sondajes de posición dudosa (Q12).

    Args:
        collars: `viewer_collars` (`hole_id`; m, m, msnm).
        merged: gold `intervals_merged`. Un collar sin tramos se conserva.

    Returns:
        `(x, y, z)` de los collares y de los puntos medios de las muestras (m, m, msnm).

    Raises:
        ValueError: si `merged` es anterior a la columna `for_estimation`.
    """
    samples = estimation_intervals(merged)[["x_mid", "y_mid", "z_mid"]].dropna()
    excluded = merged.loc[~merged["for_estimation"], "hole_id"]
    good = collars[~collars["hole_id"].isin(excluded)]
    return (
        good[["x_m", "y_m", "z_msnm"]].to_numpy(dtype=np.float64),
        samples.to_numpy(dtype=np.float64),
    )


def load_pit_project(root: Path) -> PitProject:
    """Lee configuraciones y tablas gold.

    Args:
        root: raíz del repositorio.

    Returns:
        Entradas del rajo.

    Raises:
        FileNotFoundError: si falta alguna entrada.
        ValueError: si las entradas son de modelos de bloques distintos.
    """
    configs = root / "configs"
    project = load_project_config(configs / "project.yaml")
    kriging = load_kriging_config(configs / "kriging.yaml")
    economics = load_economics_config(configs / "economics.yaml")
    geomet = load_geomet_config(configs / "geomet.yaml")
    cutoff_gpt = load_contrast_config(configs / "contrast.yaml").cutoff_gpt
    gold = project.paths.resolve("gold", root)
    for name, command in (
        ("viewer_collars.parquet", "make viewer"),
        (f"{MERGED_TABLE}.parquet", "make pipeline"),
        ("block_model.parquet", "make kriging"),
        (ZARR_NAME, "make sgs"),
        (f"{CLASS_TABLE}.parquet", "make resources"),
        (f"{GEOMET_TABLE}.parquet", "make geomet"),
    ):
        if not (gold / name).exists():
            raise FileNotFoundError(f"falta {gold / name}: corre antes `{command}`")
    blocks = pd.read_parquet(gold / "block_model.parquet")
    inputs = pit_inputs(
        blocks,
        load_realizations(gold, blocks, kriging.variable),
        pd.read_parquet(gold / f"{CLASS_TABLE}.parquet"),
        pd.read_parquet(gold / f"{GEOMET_TABLE}.parquet"),
        load_densities_config(configs / "densities.yaml").densities,
        kriging.block_size_m,
        f"{grade_prefix(kriging.variable)}_ok",
    )
    collars, samples = terrain_points(
        pd.read_parquet(gold / "viewer_collars.parquet"),
        pd.read_parquet(gold / f"{MERGED_TABLE}.parquet"),
    )
    terrain = terrain_from_collars(collars, load_solids_config(configs / "solids.yaml").pad_m)
    spacing_m = float(inputs.size_m[0] * economics.pit.block_factor[0])
    terrain = raise_over_samples(terrain, samples, spacing_m)
    return PitProject(
        inputs,
        terrain,
        economics,
        geomet,
        cutoff_gpt,
        gold,
        project.paths.resolve("reports", root),
        project.seed,
    )


def write_pits(root: Path) -> PitResult:
    """Lee las entradas gold, optimiza los rajos y escribe tablas y reporte.

    Args:
        root: raíz del repositorio.

    Returns:
        Tablas del rajo.

    Raises:
        FileNotFoundError: si falta alguna entrada.
        ValueError: si las entradas son de modelos de bloques distintos.
    """
    p = load_pit_project(root)
    result = build_pits(p.inputs, p.terrain, p.economics, p.geomet, p.cutoff_gpt)
    for table_name, frame in zip(TABLES, result_frames(result), strict=True):
        write_parquet_atomic(frame, p.gold / f"{table_name}.parquet")
    p.reports.mkdir(parents=True, exist_ok=True)
    (p.reports / REPORT_NAME).write_text(
        build_pit_report(result, p.economics, p.geomet, p.cutoff_gpt),
        encoding="utf-8",
        newline="\n",
    )
    return result


def result_frames(result: PitResult) -> tuple[pd.DataFrame, ...]:
    """Tablas gold de un resultado, en el orden de `TABLES`."""
    return result.blocks, result.scenarios, result.sensitivity, result.surface


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make pit`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una entrada o no corresponde.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.economics.pit_io",
        description="Valor de bloque y rajo óptimo → reports/rajo.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        result = write_pits(root)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for row in result.scenarios.to_dict("records"):
        print(
            f"rajo {row['scenario']}: {fmt(float(row['ore_t']) / 1e6, 1)} Mt de mineral, "
            f"E/M {fmt(float(row['strip_ratio']), 2)}, "
            f"{fmt(float(row['recovered_ounces']) / 1e3)} koz recuperables, "
            f"{fmt(float(row['value_usd']) / 1e6)} MUSD"
        )
    print(f"reporte en reports/{REPORT_NAME}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
