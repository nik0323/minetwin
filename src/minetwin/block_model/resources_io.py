"""Clasificación y curvas tonelaje-ley: tablas gold y reporte (tarea 5.3).

Entradas (gold): `block_model` (4.2), `block_model_sgs.zarr` (5.1), `composites_<L>m` del largo
principal y, para el terreno, `viewer_collars` (2.6) e `intervals_merged` (2.2). Cada bloque
simulado recibe densidad, toneladas y categoría (`minetwin.block_model.resources`); por realización
se calculan toneladas, ley y onzas sobre cada ley de corte.

Los bloques con el centro sobre el terreno no se cuentan (ADR-048). Quedan en `block_class`, con
`above_terrain`, porque el rajo prueba otros terrenos.

El total de una realización suma la misma realización de cada dominio: los dominios se simularon
por separado, así que supone independencia entre ellos.

Salidas: gold `block_class`, `grade_tonnage`, `grade_tonnage_summary`, `probability_tonnage` y
`reports/recursos.md`.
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

from minetwin.block_model.resources import (
    CATEGORIES,
    GRAMS_PER_OZ,
    classify,
    grade_tonnage,
    hole_distances,
    meets,
    moving_panel_error,
)
from minetwin.config import (
    DensitiesConfig,
    KrigingConfig,
    ResourcesConfig,
    find_project_root,
    load_composites_config,
    load_contrast_config,
    load_densities_config,
    load_kriging_config,
    load_project_config,
    load_resources_config,
)
from minetwin.economics.terrain_io import above_terrain, load_terrain
from minetwin.geostats.kriging_io import COORDS, grade_prefix
from minetwin.geostats.sgs_io import ZARR_NAME
from minetwin.io.parquet import write_parquet_atomic

CLASS_TABLE: Final = "block_class"
CURVES_TABLE: Final = "grade_tonnage"
SUMMARY_TABLE: Final = "grade_tonnage_summary"
PROBABILITY_TABLE: Final = "probability_tonnage"
TABLES: Final = (CLASS_TABLE, CURVES_TABLE, SUMMARY_TABLE, PROBABILITY_TABLE)
REPORT_NAME: Final = "recursos.md"
DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"
TOTAL: Final = "TOTAL"
"""Dominio que suma todos los dominios."""
CLASS_GROUPS: Final = {
    "Medido": ("Medido",),
    "Indicado": ("Indicado",),
    "Medido + Indicado": ("Medido", "Indicado"),
    "Inferido": ("Inferido",),
    "Clasificado": ("Medido", "Indicado", "Inferido"),
    "Sin clasificar": ("Sin clasificar",),
}
"""Agrupaciones de categorías que se reportan (los percentiles no se pueden sumar después)."""
CLASS_COLUMNS: Final = (
    "i",
    "j",
    "k",
    "x",
    "y",
    "z",
    "domain",
    "density_t_m3",
    "tonnes",
    "nearest_hole_m",
    "spacing_m",
    "n_holes",
    "error_quarter",
    "error_year",
    "category",
    "above_terrain",
)
"""Por bloque simulado: densidad, toneladas, distancia al sondaje más cercano y media a los más
cercanos (m; ∞ si faltan), sondajes del OK, error relativo de los paneles trimestral y anual
(NaN sobre el terreno), categoría y si está sobre el terreno, donde no cuenta como recurso."""
CURVES_COLUMNS: Final = (
    "domain",
    "category",
    "cutoff_gpt",
    "realization",
    "tonnes",
    "grade_gpt",
    "ounces",
)
METRICS: Final = ("tonnes", "grade_gpt", "ounces")
SUMMARY_COLUMNS: Final = (
    "domain",
    "category",
    "cutoff_gpt",
    *(f"{m}_{s}" for m in METRICS for s in ("p10", "p50", "p90", "mean", "ok")),
)
"""Por dominio, agrupación y corte: P10 (valor bajo), P50, P90 y media entre realizaciones, y el
valor del OK, de toneladas, ley (g/t; NaN sin material) y onzas troy."""

PROBABILITIES: Final = tuple(round(0.05 * k, 2) for k in range(1, 21))
"""Probabilidades (≥) de la curva de tonelaje por certeza de superar la ley de corte."""
PROBABILITY_COLUMNS: Final = ("domain", "category", "probability", "tonnes")


@dataclass(frozen=True)
class ResourcesResult:
    """Tablas de recursos.

    Attributes:
        blocks: `CLASS_COLUMNS`, un bloque simulado por fila.
        curves: `CURVES_COLUMNS` (dominio × agrupación × corte × realización).
        summary: `SUMMARY_COLUMNS`.
        probability: `PROBABILITY_COLUMNS`: toneladas de los bloques cuya probabilidad de superar
            la ley de corte del proyecto es al menos la indicada.
        criteria: bloques (fracción del tonelaje) que pasan cada criterio de Medido e Indicado.
        sensitivity: toneladas sobre la ley de corte por categoría según la tolerancia de error.
        excluded: bloques del modelo sin simular (`domain`, `blocks`, `tonnes`): fuera de todo.
        airborne: bloques simulados sobre el terreno por dominio (`domain`, `blocks`, `tonnes`) y
            onzas del OK sobre la ley de corte de los clasificados (`ounces_ok`): fuera de las
            curvas.
    """

    blocks: pd.DataFrame
    curves: pd.DataFrame
    summary: pd.DataFrame
    probability: pd.DataFrame
    criteria: pd.DataFrame
    sensitivity: pd.DataFrame
    excluded: pd.DataFrame
    airborne: pd.DataFrame


def _spacing(distances: np.ndarray) -> np.ndarray:
    """Distancia media a los sondajes más cercanos (∞ si no hay tantos)."""
    return np.asarray(distances.mean(axis=1), dtype=np.float64)


def _grade(tonnes: np.ndarray, ounces: np.ndarray) -> np.ndarray:
    """Ley media (g/t) de unas toneladas y onzas; NaN sin toneladas."""
    out = np.full(tonnes.shape, np.nan)
    some = tonnes > 0
    out[some] = ounces[some] * GRAMS_PER_OZ / tonnes[some]
    return out


def build_resources(
    blocks: pd.DataFrame,
    simulated: np.ndarray,
    composites: pd.DataFrame,
    kriging: KrigingConfig,
    densities: DensitiesConfig,
    config: ResourcesConfig,
    cutoff_gpt: float,
    airborne: NDArray[np.bool_],
) -> ResourcesResult:
    """Clasifica los bloques simulados y calcula las curvas tonelaje-ley.

    Args:
        blocks: gold `block_model`.
        simulated: ley SGS de los bloques `(bloques, realizaciones)` en ppb, en el orden de
            `blocks`; NaN donde no se simuló.
        composites: compósitos del largo principal (se usan los estimables con ley).
        kriging: `configs/kriging.yaml` (variable y tamaño del bloque).
        densities: `configs/densities.yaml`.
        config: `configs/resources.yaml`.
        cutoff_gpt: ley de corte del proyecto (g/t), para la sensibilidad.
        airborne: bloques sobre el terreno, en el orden de `blocks`: no son recurso.

    Returns:
        Tablas de recursos; sin bloques simulados bajo el terreno, vacías con sus columnas (salvo
        `excluded`, `airborne` y `blocks`).

    Raises:
        ValueError: si las realizaciones no corresponden a los bloques, alguno simulado no tiene
            kriging o falta la densidad de un dominio.
    """
    if not len(simulated) == len(blocks) == len(airborne):
        raise ValueError("las realizaciones no corresponden a block_model: corre `make sgs`")
    done = np.isfinite(simulated).all(axis=1)
    names = blocks["domain"].astype(str)
    missing = sorted(set(names) - set(densities.densities))
    if missing:
        raise ValueError(f"falta la densidad de {missing} en configs/densities.yaml")
    ok_column = f"{grade_prefix(kriging.variable)}_ok"
    if blocks.loc[done, ok_column].isna().any():
        raise ValueError("hay bloques simulados sin kriging: corre `make sgs` tras `make kriging`")
    block_m3 = float(np.prod(kriging.block_size_m))
    excluded = names[~done].value_counts().sort_index().rename("blocks").reset_index()
    excluded["tonnes"] = [
        n * block_m3 * densities.densities[d]
        for d, n in zip(excluded["domain"], excluded["blocks"], strict=True)
    ]
    if not done.any():
        return _empty(excluded)
    b = blocks[done].reset_index(drop=True)
    rock = ~airborne[done]
    values = simulated[done][rock]
    domains = sorted(names[done].unique())
    c = config.classification
    variable = kriging.variable
    usable = composites[composites["estimable"] & composites[variable].notna()]
    distances = np.full((len(b), c.neighbor_holes), np.inf)
    centres = b[["x", "y", "z"]].to_numpy(dtype=np.float64)
    domain_code = np.array([domains.index(d) for d in b["domain"].astype(str)], dtype=np.int64)
    for code, domain in enumerate(domains):
        mine = domain_code == code
        data = usable[usable["domain"] == domain]
        distances[mine] = hole_distances(
            centres[mine],
            data[list(COORDS)].to_numpy(dtype=np.float64),
            pd.factorize(data["hole_id"])[0].astype(np.int64),
            c.neighbor_holes,
            c.search_m,
        )
    density = np.array([densities.densities[d] for d in domains])[domain_code]
    tonnes = density * block_m3
    ijk = b[["i", "j", "k"]].to_numpy(dtype=np.int64)
    # Un panel solo tiene la roca que hay bajo el terreno.
    errors = {name: np.full(len(b), np.nan) for name in ("measured", "indicated")}
    if rock.any():
        for name, rule in (("measured", c.measured), ("indicated", c.indicated)):
            errors[name][rock] = moving_panel_error(
                values, tonnes[rock], ijk[rock], kriging.block_size_m, rule.panel_m, c.confidence
            )
    spacing, nearest = _spacing(distances), distances[:, 0]
    holes = b["n_holes"].to_numpy(dtype=np.int64)
    category = classify(spacing, nearest, holes, errors["measured"], errors["indicated"], c)

    ok_gpt = b[ok_column].to_numpy(dtype=np.float64)[:, None] / 1000.0
    cutoffs = np.asarray(config.cutoffs_gpt, dtype=np.float64)
    n_cat = len(CATEGORIES)
    groups = domain_code * n_cat + category
    n_groups = len(domains) * n_cat
    gpt = values / np.float32(1000)  # float32: 100 realizaciones de ~760 mil bloques
    table = b[["i", "j", "k", "x", "y", "z", "domain"]].assign(
        density_t_m3=density,
        tonnes=tonnes,
        nearest_hole_m=nearest,
        spacing_m=spacing,
        n_holes=holes,
        error_quarter=errors["measured"],
        error_year=errors["indicated"],
        category=np.asarray(CATEGORIES, dtype=object)[category],
        above_terrain=~rock,
    )[list(CLASS_COLUMNS)]
    air = _airborne(table, ok_gpt[:, 0], cutoff_gpt)
    if not rock.any():
        return replace(_empty(excluded), blocks=table, airborne=air)
    # Desde aquí, solo lo que está bajo el terreno.
    groups, tonnes, ok_gpt = groups[rock], tonnes[rock], ok_gpt[rock]
    spacing, nearest, holes = spacing[rock], nearest[rock], holes[rock]
    errors = {name: v[rock] for name, v in errors.items()}
    curves, summary = _tables(
        domains,
        cutoffs,
        grade_tonnage(gpt, tonnes, groups, n_groups, cutoffs),
        grade_tonnage(ok_gpt, tonnes, groups, n_groups, cutoffs),
    )
    return ResourcesResult(
        table,
        curves,
        summary,
        _probability(domains, groups, tonnes, (gpt >= cutoff_gpt).mean(axis=1)),
        _criteria(spacing, holes, errors, tonnes, config),
        _sensitivity(spacing, nearest, holes, errors, tonnes, gpt, cutoff_gpt, config),
        excluded,
        air,
    )


def _airborne(table: pd.DataFrame, ok_gpt: np.ndarray, cutoff_gpt: float) -> pd.DataFrame:
    """Lo que se descuenta por estar sobre el terreno, por dominio."""
    counted = (ok_gpt >= cutoff_gpt) & (table["category"] != CATEGORIES[-1]).to_numpy()
    ounces = np.where(counted, table["tonnes"] * ok_gpt / GRAMS_PER_OZ, 0.0)
    up = table.assign(ounces_ok=ounces, blocks=1)[table["above_terrain"]]
    sums = up.groupby("domain", observed=True)[["blocks", "tonnes", "ounces_ok"]].sum()
    return sums.sort_index().reset_index()


def _empty(excluded: pd.DataFrame) -> ResourcesResult:
    """Resultado sin bloques simulados (p. ej. ningún dominio con variograma)."""
    return ResourcesResult(
        pd.DataFrame(columns=list(CLASS_COLUMNS)),
        pd.DataFrame(columns=list(CURVES_COLUMNS)),
        pd.DataFrame(columns=list(SUMMARY_COLUMNS)),
        pd.DataFrame(columns=list(PROBABILITY_COLUMNS)),
        pd.DataFrame(columns=["category", "criterion", "fraction"]),
        pd.DataFrame(columns=["max_error", "category", "tonnes"]),
        excluded,
        pd.DataFrame(columns=["domain", "blocks", "tonnes", "ounces_ok"]),
    )


def _members(domains: Sequence[str]) -> dict[str, list[int]]:
    """Códigos de dominio que suma cada fila del reporte: cada dominio y el total."""
    return {d: [i] for i, d in enumerate(domains)} | {TOTAL: list(range(len(domains)))}


def _group_rows(codes: Sequence[int], names: Sequence[str]) -> list[int]:
    """Grupos (dominio × categoría) que suma una combinación de dominios y categorías."""
    return [d * len(CATEGORIES) + CATEGORIES.index(name) for d in codes for name in names]


def _probability(
    domains: Sequence[str], groups: np.ndarray, tonnes: np.ndarray, probability: np.ndarray
) -> pd.DataFrame:
    """Toneladas con probabilidad de superar el corte de al menos cada valor de la curva."""
    levels = np.asarray(PROBABILITIES)
    # 1e-9: una probabilidad de k/R no debe caer bajo su propio nivel por redondeo.
    tons, _ = grade_tonnage(
        probability[:, None] + 1e-9, tonnes, groups, len(domains) * len(CATEGORIES), levels
    )
    frames = [
        pd.DataFrame(
            {
                "domain": domain,
                "category": label,
                "probability": levels,
                "tonnes": tons[_group_rows(codes, names), :, 0].sum(axis=0),
            }
        )
        for domain, codes in _members(domains).items()
        for label, names in CLASS_GROUPS.items()
    ]
    return pd.concat(frames, ignore_index=True)[list(PROBABILITY_COLUMNS)]


def _tables(
    domains: Sequence[str],
    cutoffs: np.ndarray,
    simulated: tuple[np.ndarray, np.ndarray],
    ok: tuple[np.ndarray, np.ndarray],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Curvas por realización y su resumen, por dominio (y total) y agrupación de categorías."""
    n_cut = len(cutoffs)
    n_real = simulated[0].shape[2]
    curve_frames, summary_rows = [], []
    for domain, codes in _members(domains).items():
        for label, names in CLASS_GROUPS.items():
            rows = _group_rows(codes, names)
            tons, ounces = (v[rows].sum(axis=0) for v in simulated)
            metrics = {"tonnes": tons, "grade_gpt": _grade(tons, ounces), "ounces": ounces}
            ok_t, ok_oz = (v[rows].sum(axis=0)[:, 0] for v in ok)
            reference = {"tonnes": ok_t, "grade_gpt": _grade(ok_t, ok_oz), "ounces": ok_oz}
            curve_frames.append(
                pd.DataFrame(
                    {
                        "domain": domain,
                        "category": label,
                        "cutoff_gpt": np.repeat(cutoffs, n_real),
                        "realization": np.tile(np.arange(n_real), n_cut),
                        **{m: v.ravel() for m, v in metrics.items()},
                    }
                )
            )
            for c, cutoff in enumerate(cutoffs):
                row: dict[str, object] = {
                    "domain": domain,
                    "category": label,
                    "cutoff_gpt": float(cutoff),
                }
                for m, v in metrics.items():
                    finite = v[c][np.isfinite(v[c])]
                    p10, p50, p90 = (
                        np.percentile(finite, [10, 50, 90]) if finite.size else [np.nan] * 3
                    )
                    row |= {
                        f"{m}_p10": float(p10),
                        f"{m}_p50": float(p50),
                        f"{m}_p90": float(p90),
                        f"{m}_mean": float(finite.mean()) if finite.size else np.nan,
                        f"{m}_ok": float(reference[m][c]),
                    }
                summary_rows.append(row)
    curves = pd.concat(curve_frames, ignore_index=True)[list(CURVES_COLUMNS)]
    return curves, pd.DataFrame(summary_rows, columns=list(SUMMARY_COLUMNS))


def _criteria(
    spacing: np.ndarray,
    holes: np.ndarray,
    errors: dict[str, np.ndarray],
    tonnes: np.ndarray,
    config: ResourcesConfig,
) -> pd.DataFrame:
    """Fracción del tonelaje que pasa cada criterio, por separado y todos juntos."""
    c = config.classification
    total = float(tonnes.sum())
    rows = []
    for name, key, rule in (
        ("Medido", "measured", c.measured),
        ("Indicado", "indicated", c.indicated),
    ):
        checks = {
            "distancia": spacing <= rule.max_spacing_m,
            "sondajes": holes >= rule.min_holes,
            "error del panel": errors[key] <= rule.max_error,
            "todos": meets(spacing, holes, errors[key], rule),
        }
        rows += [
            {"category": name, "criterion": k, "fraction": float(tonnes[v].sum()) / total}
            for k, v in checks.items()
        ]
    return pd.DataFrame(rows)


def _sensitivity(
    spacing: np.ndarray,
    nearest: np.ndarray,
    holes: np.ndarray,
    errors: dict[str, np.ndarray],
    tonnes: np.ndarray,
    gpt: np.ndarray,
    cutoff_gpt: float,
    config: ResourcesConfig,
) -> pd.DataFrame:
    """Toneladas (media entre realizaciones) sobre el corte por categoría y tolerancia de error."""
    c = config.classification
    above = tonnes * (gpt >= cutoff_gpt).mean(axis=1)
    rows = []
    for tolerance in c.error_sensitivity:
        update = {"max_error": tolerance}
        variant = c.model_copy(
            update={
                "measured": c.measured.model_copy(update=update),
                "indicated": c.indicated.model_copy(update=update),
            }
        )
        code = classify(spacing, nearest, holes, errors["measured"], errors["indicated"], variant)
        rows += [
            {
                "max_error": tolerance,
                "category": name,
                "tonnes": float(above[code == k].sum()),
            }
            for k, name in enumerate(CATEGORIES)
        ]
    return pd.DataFrame(rows)


def _n(value: float, digits: int = 0) -> str:
    """Número con espacio como separador de miles (— si no es finito)."""
    if not np.isfinite(value):
        return "—"
    return f"{value:,.{digits}f}".replace(",", " ")


def _band(row: dict[str, object], metric: str, scale: float, digits: int) -> str:
    """`P50 (P10–P90)` de una métrica del resumen."""
    p10, p50, p90 = (float(str(row[f"{metric}_{p}"])) * scale for p in ("p10", "p50", "p90"))
    if not np.isfinite(p50):
        return "—"
    return f"{_n(p50, digits)} ({_n(p10, digits)}–{_n(p90, digits)})"


def _statement(summary: pd.DataFrame) -> list[str]:
    """Filas Markdown del inventario: toneladas, ley y onzas con bandas y el OK."""
    rows = []
    for r in summary.to_dict("records"):
        row = {str(k): v for k, v in r.items()}
        rows.append(
            f"| {row['domain']} | {row['category']} | {_band(row, 'tonnes', 1e-6, 1)} | "
            f"{_band(row, 'grade_gpt', 1.0, 2)} | {_band(row, 'ounces', 1e-3, 0)} | "
            f"{_n(float(row['tonnes_ok']) / 1e6, 1)} | {_n(float(row['grade_gpt_ok']), 2)} | "
            f"{_n(float(row['ounces_ok']) / 1e3)} |"
        )
    return rows


def _kriging_note(by_domain: pd.DataFrame) -> str:
    """Dominios donde las onzas del OK caen fuera de la banda de la SGS."""
    outside = [
        f"{r['domain']} (OK {_n(float(r['ounces_ok']) / 1e3)} koz; banda "
        f"{_n(float(r['ounces_p10']) / 1e3)}–{_n(float(r['ounces_p90']) / 1e3)})"
        for r in by_domain.to_dict("records")
        if not float(r["ounces_p10"]) <= float(r["ounces_ok"]) <= float(r["ounces_p90"])
    ]
    if not outside:
        return "Las onzas del OK caen dentro de la banda P10–P90 en todos los dominios."
    return (
        f"Las onzas del OK caen **fuera** de la banda P10–P90 en {', '.join(outside)}. No es solo "
        "suavizado: el OK promedia los datos de alrededor y la SGS parte de la distribución "
        "desagrupada del dominio, y esas dos referencias difieren. Que los totales se parezcan "
        "no valida cada dominio."
    )


STATEMENT_HEADER: Final = (
    "| Dominio | Categoría | Mt P50 (P10–P90) | Au g/t P50 (P10–P90) | koz P50 (P10–P90) | "
    "Mt OK | Au g/t OK | koz OK |\n|---|---|---:|---:|---:|---:|---:|---:|\n"
)


def build_resources_report(
    result: ResourcesResult,
    config: ResourcesConfig,
    densities: DensitiesConfig,
    cutoff_gpt: float,
) -> str:
    """Reporte Markdown de recursos.

    Args:
        result: salida de `build_resources`.
        config: `configs/resources.yaml`.
        densities: `configs/densities.yaml`.
        cutoff_gpt: ley de corte del proyecto (g/t).

    Returns:
        Texto de `reports/recursos.md`.
    """
    if result.summary.empty:
        return (
            "# Clasificación y curvas tonelaje-ley (tarea 5.3)\n\n"
            f"> {DISCLAIMER}.\n\n"
            "No hay bloques simulados bajo el terreno: ningún dominio tiene variograma y "
            "muestras suficientes.\n"
        )
    c = config.classification
    at_cutoff = result.summary[np.isclose(result.summary["cutoff_gpt"], cutoff_gpt)]
    total = at_cutoff[at_cutoff["domain"] == TOTAL]
    by_domain = at_cutoff[(at_cutoff["domain"] != TOTAL) & (at_cutoff["category"] == "Clasificado")]
    density_rows = "\n".join(f"| {d} | {v:.2f} |" for d, v in densities.densities.items())
    criteria = {
        (str(r["category"]), str(r["criterion"])): float(r["fraction"])
        for r in result.criteria.to_dict("records")
    }
    criteria_rows = "\n".join(
        f"| {name} | "
        + " | ".join(
            f"{100 * criteria[(name, k)]:.1f} %"
            for k in ("distancia", "sondajes", "error del panel", "todos")
        )
        + " |"
        for name in ("Medido", "Indicado")
    )
    moved = {
        (float(r["max_error"]), str(r["category"])): float(r["tonnes"])
        for r in result.sensitivity.to_dict("records")
    }
    sensitivity_rows = "\n".join(
        f"| ±{100 * tolerance:.0f} % | "
        + " | ".join(_n(moved[(tolerance, name)] / 1e6, 1) for name in CATEGORIES)
        + " |"
        for tolerance in c.error_sensitivity
    )
    rules = "\n".join(
        f"- **{name}:** distancia media a los {c.neighbor_holes} sondajes más cercanos con "
        f"compósitos del dominio ≤ "
        f"{r.max_spacing_m:g} m, al menos {r.min_holes} sondajes en el kriging y error relativo "
        f"≤ ±{100 * r.max_error:.0f} % al {100 * c.confidence:.0f} % de confianza en paneles de "
        f"{' × '.join(f'{v:g}' for v in r.panel_m)} m."
        for name, r in (("Medido", c.measured), ("Indicado", c.indicated))
    )
    ounces = total[total["category"] == "Clasificado"].to_dict("records")[0]
    half = (float(ounces["ounces_p90"]) - float(ounces["ounces_p10"])) / 2
    middle = float(ounces["ounces_p50"])
    band = f"±{100 * half / middle:.0f} %" if middle > 0 else "sin material"
    swing = f"±{100 * densities.sensitivity:.0f} %"

    sections = [
        "# Clasificación y curvas tonelaje-ley (tarea 5.3)",
        f"> **{DISCLAIMER}.** Inventario clasificado sin pit ni economía: no hay prueba de "
        "perspectivas razonables de extracción (Fase 6). Las densidades son supuestos.",
        "## Método\n\n"
        "Toneladas = volumen del bloque × densidad del dominio. Por realización de la SGS (5.1) "
        "se suman toneladas, ley y onzas de los bloques sobre cada ley de corte; P10, P50 y P90 "
        "son percentiles entre realizaciones (P10 = valor bajo), cada uno por separado. El OK va "
        "al lado. El total suma la misma realización de cada dominio: supone que los dominios "
        "son independientes, lo que angosta su banda.\n\n"
        "Categorías `[SUPUESTO]` (configs/resources.yaml); un bloque debe cumplir todos los "
        "criterios:\n\n"
        + rules
        + f"\n- **Inferido:** a ≤ {c.inferred_max_distance_m:g} m del sondaje más cercano con "
        "compósitos del dominio. Más lejos, sin clasificar.\n\n"
        "Medido exige cumplir también Indicado. El error de cada bloque es la mediana de 8 "
        "grillas de paneles corridas medio panel, para que no dependa del origen.\n\n"
        "La regla del ±15 % al 90 % por trimestre (Medido) y por año (Indicado) es la habitual; "
        "los paneles suponen ~2.2 Mt/año.",
        "Fuera de las tablas quedan "
        f"{_n(float(result.excluded['blocks'].sum()))} bloques del modelo "
        f"({_n(float(result.excluded['tonnes'].sum()) / 1e6, 1)} Mt) que no se pudieron simular "
        "(sin variograma o sin muestras suficientes).\n\n"
        "Tampoco se cuentan los bloques con el centro sobre el terreno: "
        f"{_n(float(result.airborne['blocks'].sum()))} "
        f"({_n(float(result.airborne['tonnes'].sum()) / 1e6, 1)} Mt), con "
        f"{_n(float(result.airborne['ounces_ok'].sum()) / 1e3)} koz clasificadas del OK sobre "
        f"{cutoff_gpt:g} g/t. El terreno se interpola desde los collares, con decenas de metros de "
        "error (reports/rajo.md), así que ese descuento también es aproximado.",
        "## Densidades [SUPUESTO]\n\n| Dominio | t/m³ |\n|---|---:|\n"
        + density_rows
        + f"\n\nToneladas y onzas son proporcionales a la densidad: {swing} de error en ella "
        f"mueve ambas {swing}.",
        f"## Inventario sobre {cutoff_gpt:g} g/t\n\n"
        + STATEMENT_HEADER
        + "\n".join(_statement(total)),
        "### Clasificado, por dominio\n\n"
        + STATEMENT_HEADER
        + "\n".join(_statement(by_domain))
        + "\n\n"
        + _kriging_note(by_domain),
        "## Qué no incluye la banda\n\n"
        f"La banda P10–P90 ({band} en las onzas del total clasificado) mide solo la variabilidad "
        "de la ley entre realizaciones, con todo lo demás fijo, y se angosta mucho al sumar "
        "cientos de miles de bloques. **No** es la incertidumbre total del inventario, que es "
        f"mayor: faltan la densidad ({swing} supuesto), la forma de los sólidos (la validación "
        "por plataformas está en reports/solidos.md), el variograma, la distribución "
        "desagrupada de referencia y la dependencia entre dominios.",
        "## Qué limita la clasificación\n\n"
        "Porcentaje del tonelaje (sin ley de corte) que cumple cada criterio por separado.\n\n"
        "| Categoría | Distancia | Sondajes | Error del panel | Todos |\n"
        "|---|---:|---:|---:|---:|\n" + criteria_rows,
        "## Sensibilidad a la tolerancia de error\n\n"
        f"Mt sobre {cutoff_gpt:g} g/t (media entre realizaciones) si se aceptara más error en "
        "los paneles, con los demás criterios iguales.\n\n"
        "| Tolerancia | "
        + " | ".join(CATEGORIES)
        + " |\n|---|---:|---:|---:|---:|\n"
        + sensitivity_rows,
    ]
    return "\n\n".join(sections) + "\n"


def counted_category(classes: pd.DataFrame) -> pd.DataFrame:
    """Categoría con que se muestra cada bloque.

    Args:
        classes: gold `block_class`, con `category` y `above_terrain`.

    Returns:
        Sin `above_terrain`; lo que está sobre el terreno pasa a «Sin clasificar», porque no cuenta.
    """
    shown = classes["category"].mask(classes["above_terrain"], CATEGORIES[-1])
    return classes.assign(category=shown).drop(columns="above_terrain")


def load_realizations(gold: Path, blocks: pd.DataFrame, variable: str) -> np.ndarray:
    """Realizaciones de la SGS alineadas con el modelo de bloques.

    Args:
        gold: `data/03_gold/`.
        blocks: gold `block_model`.
        variable: variable estimada (p. ej. `au_ppb_cap`).

    Returns:
        Ley `(bloques, realizaciones)` en la unidad de la variable; NaN donde no se simuló.

    Raises:
        ValueError: si las realizaciones son de otro modelo de bloques.
    """
    import xarray as xr

    with xr.open_zarr(gold / ZARR_NAME, chunks=None, consolidated=False) as dataset:
        simulated = np.asarray(dataset[f"{grade_prefix(variable)}_sgs"].to_numpy())
        same = len(dataset["i"]) == len(blocks) and all(
            np.array_equal(dataset[axis].to_numpy(), blocks[axis].to_numpy()) for axis in "ijk"
        )
    if not same:
        raise ValueError("block_model_sgs.zarr es de otro modelo de bloques: corre `make sgs`")
    return simulated


def write_resources(root: Path) -> ResourcesResult:
    """Lee las entradas gold, clasifica, calcula curvas y escribe tablas y reporte.

    Args:
        root: raíz del repositorio.

    Returns:
        Tablas de recursos.

    Raises:
        FileNotFoundError: si falta alguna entrada.
        ValueError: si las realizaciones no corresponden al modelo de bloques actual.
    """
    project = load_project_config(root / "configs" / "project.yaml")
    composites_config = load_composites_config(root / "configs" / "composites.yaml")
    kriging = load_kriging_config(root / "configs" / "kriging.yaml")
    densities = load_densities_config(root / "configs" / "densities.yaml")
    config = load_resources_config(root / "configs" / "resources.yaml")
    cutoff_gpt = load_contrast_config(root / "configs" / "contrast.yaml").cutoff_gpt
    gold = project.paths.resolve("gold", root)
    name = composites_config.table_name(composites_config.default_length_m)
    zarr = gold / ZARR_NAME
    for path, command in (
        (gold / "block_model.parquet", "make kriging"),
        (gold / f"{name}.parquet", "make composites"),
        (zarr, "make sgs"),
    ):
        if not path.exists():
            raise FileNotFoundError(f"falta {path}: corre antes `{command}`")
    blocks = pd.read_parquet(gold / "block_model.parquet")
    simulated = load_realizations(gold, blocks, kriging.variable)
    result = build_resources(
        blocks,
        simulated,
        pd.read_parquet(gold / f"{name}.parquet"),
        kriging,
        densities,
        config,
        cutoff_gpt,
        above_terrain(load_terrain(root), blocks),
    )
    for table_name, frame in zip(
        TABLES,
        (result.blocks, result.curves, result.summary, result.probability),
        strict=True,
    ):
        write_parquet_atomic(frame, gold / f"{table_name}.parquet")
    reports = project.paths.resolve("reports", root)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_resources_report(result, config, densities, cutoff_gpt),
        encoding="utf-8",
        newline="\n",
    )
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make resources`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una entrada o no corresponde.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.block_model.resources_io",
        description="Clasificación y curvas tonelaje-ley → grade_tonnage + reports/recursos.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        result = write_resources(root)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if result.summary.empty:
        print(f"recursos: sin bloques simulados; reporte en reports/{REPORT_NAME}")
        return 0
    counted = result.blocks[~result.blocks["above_terrain"]]
    share = counted.groupby("category")["tonnes"].sum() / counted["tonnes"].sum()
    listed = ", ".join(f"{c} {100 * float(share.get(c, 0.0)):.1f} %" for c in CATEGORIES)
    print(f"recursos: {listed} del tonelaje; reporte en reports/{REPORT_NAME}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
