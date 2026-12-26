"""Geometalurgia: As por bloque, onzas recuperables y penalidad (tarea 6.1).

Entradas (gold): `composites_<L>m` del largo principal (3.3), `block_model` (4.2),
`block_model_sgs.zarr` (5.1) y `block_class` (5.3). El As se estima con la misma variografía y el
mismo kriging del Au; la recuperación y la penalidad (`minetwin.geomet.recovery`) se aplican a cada
bloque y se combinan con el OK y con cada realización de Au.

El As de un bloque es el mismo en todas las realizaciones: la banda de las onzas recuperables no
incluye su incertidumbre.

Salidas: gold `arsenic_models`, `block_geomet`, `geomet_summary`, `geomet_arsenic_bins`,
`geomet_sensitivity` y `reports/geometalurgia.md`.
"""

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

from minetwin.block_model.resources import GRAMS_PER_OZ, grade_tonnage
from minetwin.block_model.resources_io import CLASS_TABLE, TOTAL, load_realizations
from minetwin.config import (
    DeclusteringConfig,
    GeometConfig,
    KrigingConfig,
    VariographyConfig,
    find_project_root,
    load_composites_config,
    load_contrast_config,
    load_eda_config,
    load_geomet_config,
    load_kriging_config,
    load_project_config,
    load_resources_config,
    load_variography_config,
)
from minetwin.geomet.recovery import arsenic_in_concentrate, arsenic_penalty, gold_recovery
from minetwin.geostats.kriging_io import estimate_domains, grade_prefix
from minetwin.geostats.sgs_io import ZARR_NAME
from minetwin.geostats.variography_io import build_variography
from minetwin.geostats.variography_io import tables as variography_tables
from minetwin.io.parquet import write_parquet_atomic

MODELS_TABLE: Final = "arsenic_models"
BLOCK_TABLE: Final = "block_geomet"
SUMMARY_TABLE: Final = "geomet_summary"
BINS_TABLE: Final = "geomet_arsenic_bins"
SENSITIVITY_TABLE: Final = "geomet_sensitivity"
TABLES: Final = (MODELS_TABLE, BLOCK_TABLE, SUMMARY_TABLE, BINS_TABLE, SENSITIVITY_TABLE)
REPORT_NAME: Final = "geometalurgia.md"
DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"
UNCLASSIFIED: Final = "Sin clasificar"
KRIGED: Final = "kriging"
DOMAIN_MEAN: Final = "media"
BLOCK_COLUMNS: Final = (
    "i",
    "j",
    "k",
    "domain",
    "as_ppm",
    "as_source",
    "as_concentrate_pct",
    "recovery",
    "penalty_usd_t",
)
"""Por bloque con Au estimado: As (ppm) y su origen (`kriging` o `media` del dominio), As del
concentrado (%), recuperación de Au (fracción) y penalidad (USD/t de mineral)."""
METRICS: Final = (
    "tonnes",
    "as_ppm",
    "ounces",
    "recovered_ounces",
    "recovery",
    "penalty_usd_t",
)
SUMMARY_COLUMNS: Final = (
    "domain",
    "cutoff_gpt",
    *(f"{m}_{s}" for m in METRICS for s in ("p10", "p50", "p90", "mean", "ok")),
)
"""Bloques clasificados sobre cada corte: toneladas, As medio (ppm), onzas contenidas y
recuperables, recuperación del metal (fracción) y penalidad media (USD/t); P10, P50, P90 y media
entre realizaciones, y el valor del OK. NaN en los cocientes sin material."""
BINS_COLUMNS: Final = (
    "domain",
    "as_from_ppm",
    "as_to_ppm",
    "tonnes",
    "ounces",
    "recovered_ounces",
    "penalty_usd",
)
"""Bloques clasificados sobre la ley de corte del proyecto (OK), por clase de As (la última, ∞)."""
SENSITIVITY_COLUMNS: Final = (
    "slope_per_decade",
    "current",
    "recovered_ounces_p10",
    "recovered_ounces_p50",
    "recovered_ounces_p90",
    "recovered_ounces_ok",
    "recovery_ok",
)
"""Total sobre la ley de corte del proyecto según la pendiente de la curva."""


@dataclass(frozen=True)
class ArsenicModel:
    """As estimado en los bloques.

    Attributes:
        as_ppm: As de cada bloque de `block_model` (ppm); NaN en dominios sin datos de As.
        source: `KRIGED` o `DOMAIN_MEAN` por bloque.
        models: variogramas del As (columnas de `variogram_models`).
        summary: resumen del kriging del As por dominio.
    """

    as_ppm: np.ndarray
    source: np.ndarray
    models: pd.DataFrame
    summary: pd.DataFrame


@dataclass(frozen=True)
class GeometResult:
    """Tablas geometalúrgicas y el modelo de As.

    Attributes:
        arsenic: As estimado.
        blocks: `BLOCK_COLUMNS`, un bloque con Au estimado por fila.
        summary: `SUMMARY_COLUMNS`, por dominio (y total) y ley de corte.
        bins: `BINS_COLUMNS`, por dominio (y total) y clase de As.
        sensitivity: `SENSITIVITY_COLUMNS`, onzas recuperables según la pendiente.
        negotiated: fracciones de las toneladas y de las onzas clasificadas sobre el corte (OK)
            cuyo concentrado supera el As de negociación caso a caso; NaN sin material.
    """

    arsenic: ArsenicModel
    blocks: pd.DataFrame
    summary: pd.DataFrame
    bins: pd.DataFrame
    sensitivity: pd.DataFrame
    negotiated: tuple[float, float]


def estimate_arsenic(
    composites: pd.DataFrame,
    blocks: pd.DataFrame,
    variable: str,
    variography: VariographyConfig,
    kriging: KrigingConfig,
    declustering: DeclusteringConfig,
    seed: int,
) -> ArsenicModel:
    """Estima el As de los bloques por OK con bordes duros.

    Los bloques que el kriging no alcanza toman la media desagrupada de su dominio; las
    estimaciones negativas (pesos negativos) se recortan en 0.

    Args:
        composites: compósitos del largo principal.
        blocks: gold `block_model` (se usan índices, centros y dominio).
        variable: columna de As (ppm).
        variography: `configs/variography.yaml`.
        kriging: `configs/kriging.yaml`.
        declustering: desagrupamiento de `configs/eda.yaml`.
        seed: semilla del proyecto.

    Returns:
        As por bloque, en el orden de `blocks`.
    """
    # Un As constante (p. ej. todo bajo el límite de detección) no tiene variograma que ajustar: el
    # dominio usa su media.
    varies = composites.groupby("domain")[variable].transform("nunique") > 1
    results = build_variography(
        composites[varies], variography.model_copy(update={"variable": variable}), seed
    )
    models = variography_tables(results, variography.min_pairs)[2]
    estimated, summary = estimate_domains(
        composites,
        models,
        blocks.reset_index(drop=True),
        kriging.model_copy(update={"variable": variable}),
        declustering,
    )
    kriged = estimated[f"{grade_prefix(variable)}_ok"].to_numpy(dtype=np.float64)
    means = summary.set_index("domain")["declustered_mean"]
    fallback = blocks["domain"].astype(str).map(means).to_numpy(dtype=np.float64)
    known = np.isfinite(kriged)
    return ArsenicModel(
        np.where(known, np.maximum(kriged, 0.0), fallback),
        np.where(known, KRIGED, DOMAIN_MEAN).astype(object),
        models,
        summary,
    )


def _ratio(numerator: np.ndarray, denominator: np.ndarray) -> np.ndarray:
    """Cociente; NaN donde el denominador es 0."""
    out = np.full(numerator.shape, np.nan)
    np.divide(numerator, denominator, out=out, where=denominator > 0)
    return out


def _metrics(
    gpt: np.ndarray,
    tonnes: np.ndarray,
    table: pd.DataFrame,
    groups: np.ndarray,
    n_domains: int,
    cutoffs: np.ndarray,
) -> dict[str, np.ndarray]:
    """`METRICS` por dominio (el último es el total), corte y realización."""

    def add(weight: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        sums = grade_tonnage(gpt, weight, groups, n_domains, cutoffs)
        mass, metal = (np.concatenate([v, v.sum(axis=0, keepdims=True)]) for v in sums)
        return mass, metal

    # Σ w·t y Σ w·t·ley / 31.1 sobre cada corte: con w = recuperación, la segunda son las onzas
    # recuperables; con w = As o penalidad, la primera da la media por tonelada.
    tons, ounces = add(tonnes)
    _, recovered = add(tonnes * table["recovery"].to_numpy(dtype=np.float64))
    arsenic, _ = add(tonnes * table["as_ppm"].to_numpy(dtype=np.float64))
    penalty, _ = add(tonnes * table["penalty_usd_t"].to_numpy(dtype=np.float64))
    return {
        "tonnes": tons,
        "as_ppm": _ratio(arsenic, tons),
        "ounces": ounces,
        "recovered_ounces": recovered,
        "recovery": _ratio(recovered, ounces),
        "penalty_usd_t": _ratio(penalty, tons),
    }


def _summary(
    domains: Sequence[str],
    cutoffs: np.ndarray,
    simulated: dict[str, np.ndarray],
    ok: dict[str, np.ndarray],
) -> pd.DataFrame:
    rows = []
    for d, domain in enumerate([*domains, TOTAL]):
        for c, cutoff in enumerate(cutoffs):
            row: dict[str, object] = {"domain": domain, "cutoff_gpt": float(cutoff)}
            for metric in METRICS:
                values = simulated[metric][d, c]
                finite = values[np.isfinite(values)]
                p10, p50, p90 = np.percentile(finite, [10, 50, 90]) if finite.size else [np.nan] * 3
                row |= {
                    f"{metric}_p10": float(p10),
                    f"{metric}_p50": float(p50),
                    f"{metric}_p90": float(p90),
                    f"{metric}_mean": float(finite.mean()) if finite.size else np.nan,
                    f"{metric}_ok": float(ok[metric][d, c, 0]),
                }
            rows.append(row)
    return pd.DataFrame(rows, columns=list(SUMMARY_COLUMNS))


def _bins(
    domains: Sequence[str],
    table: pd.DataFrame,
    tonnes: np.ndarray,
    ok_gpt: np.ndarray,
    config: GeometConfig,
) -> pd.DataFrame:
    """Material (OK) por clase de As; `table` ya viene filtrada sobre el corte."""
    edges = np.asarray(config.arsenic_bins_ppm)
    ounces = tonnes * ok_gpt / GRAMS_PER_OZ
    frame = pd.DataFrame(
        {
            "domain": table["domain"].astype(str).to_numpy(),
            "bin": np.searchsorted(edges, table["as_ppm"].to_numpy(dtype=np.float64), "right") - 1,
            "tonnes": tonnes,
            "ounces": ounces,
            "recovered_ounces": ounces * table["recovery"].to_numpy(dtype=np.float64),
            "penalty_usd": tonnes * table["penalty_usd_t"].to_numpy(dtype=np.float64),
        }
    )
    frame = pd.concat([frame, frame.assign(domain=TOTAL)], ignore_index=True)
    index = pd.MultiIndex.from_product(
        [[*domains, TOTAL], range(len(edges))], names=["domain", "bin"]
    )
    out = frame.groupby(["domain", "bin"]).sum().reindex(index, fill_value=0.0).reset_index()
    upper = np.append(edges[1:], np.inf)
    out["as_from_ppm"], out["as_to_ppm"] = edges[out["bin"]], upper[out["bin"]]
    return out[list(BINS_COLUMNS)]


def _sensitivity(
    gpt: np.ndarray,
    ok_gpt: np.ndarray,
    tonnes: np.ndarray,
    as_ppm: np.ndarray,
    cutoff_gpt: float,
    config: GeometConfig,
) -> pd.DataFrame:
    """Onzas recuperables totales sobre el corte para cada pendiente alternativa."""
    curves = np.stack(
        [
            gold_recovery(as_ppm, config.recovery.model_copy(update={"slope_per_decade": s}))
            for s in config.slope_sensitivity
        ]
    )
    weights = curves * tonnes / GRAMS_PER_OZ
    simulated = np.stack(
        [
            weights @ np.where(gpt[:, r] >= cutoff_gpt, gpt[:, r], 0.0).astype(np.float64)
            for r in range(gpt.shape[1])
        ],
        axis=1,
    )
    above = np.where(ok_gpt >= cutoff_gpt, ok_gpt, 0.0)
    ok = weights @ above
    contained = float(tonnes @ above) / GRAMS_PER_OZ
    p10, p50, p90 = np.percentile(simulated, [10, 50, 90], axis=1)
    return pd.DataFrame(
        {
            "slope_per_decade": config.slope_sensitivity,
            "current": [s == config.recovery.slope_per_decade for s in config.slope_sensitivity],
            "recovered_ounces_p10": p10,
            "recovered_ounces_p50": p50,
            "recovered_ounces_p90": p90,
            "recovered_ounces_ok": ok,
            "recovery_ok": ok / contained if contained > 0 else np.nan,
        }
    )[list(SENSITIVITY_COLUMNS)]


def build_geomet(
    blocks: pd.DataFrame,
    simulated: np.ndarray,
    classes: pd.DataFrame,
    arsenic: ArsenicModel,
    config: GeometConfig,
    grade_column: str,
    cutoffs_gpt: Sequence[float],
    cutoff_gpt: float,
) -> GeometResult:
    """Recuperación y penalidad por bloque, y su agregado sobre las leyes de corte.

    Args:
        blocks: gold `block_model`.
        simulated: Au SGS `(bloques, realizaciones)` en ppb, en el orden de `blocks`; NaN donde
            no se simuló.
        classes: gold `block_class` (una fila por bloque simulado, mismo orden).
        arsenic: As de los bloques, en el orden de `blocks`.
        config: `configs/geomet.yaml`.
        grade_column: columna de Au del OK (ppb), p. ej. `au_ppb_ok`.
        cutoffs_gpt: leyes de corte del resumen (g/t).
        cutoff_gpt: ley de corte del proyecto (g/t).

    Returns:
        Tablas geometalúrgicas; sin bloques clasificados, resumen, clases y sensibilidad vacías.

    Raises:
        ValueError: si la ley de corte del proyecto no está entre las del resumen, si
            `block_class` no corresponde a los bloques simulados o si un bloque con Au queda sin
            As.
    """
    if not np.isclose(cutoffs_gpt, cutoff_gpt).any():
        raise ValueError(
            f"la ley de corte del proyecto ({cutoff_gpt:g} g/t) no está en cutoffs_gpt de "
            "configs/resources.yaml"
        )
    done = np.isfinite(simulated).all(axis=1)
    keys = ["i", "j", "k"]
    if not np.array_equal(blocks.loc[done, keys].to_numpy(), classes[keys].to_numpy()):
        raise ValueError(
            "block_class no corresponde a los bloques simulados: corre `make resources`"
        )
    ok_ppb = blocks[grade_column].to_numpy(dtype=np.float64)
    has_gold = np.isfinite(ok_ppb)
    if np.isnan(arsenic.as_ppm[has_gold]).any():
        raise ValueError("hay bloques con Au en dominios sin ningún dato de As")
    as_ppm = arsenic.as_ppm
    everything = blocks[["i", "j", "k", "domain"]].assign(
        as_ppm=as_ppm,
        as_source=arsenic.source,
        as_concentrate_pct=arsenic_in_concentrate(as_ppm, config.penalty),
        recovery=gold_recovery(as_ppm, config.recovery),
        penalty_usd_t=arsenic_penalty(as_ppm, config.penalty),
    )[list(BLOCK_COLUMNS)]
    table = everything[has_gold].reset_index(drop=True)
    counted = (classes["category"] != UNCLASSIFIED) & ~classes["above_terrain"]
    classified = counted.to_numpy(dtype=np.bool_)
    rows = np.flatnonzero(done)[classified]
    if not rows.size:
        return GeometResult(
            arsenic,
            table,
            pd.DataFrame(columns=list(SUMMARY_COLUMNS)),
            pd.DataFrame(columns=list(BINS_COLUMNS)),
            pd.DataFrame(columns=list(SENSITIVITY_COLUMNS)),
            (float("nan"), float("nan")),
        )
    part = everything.iloc[rows]
    tonnes = classes.loc[classified, "tonnes"].to_numpy(dtype=np.float64)
    gpt = simulated[rows] / np.float32(1000)
    ok_gpt = ok_ppb[rows] / 1000.0
    names = part["domain"].astype(str)
    domains = sorted(names.unique())
    groups = names.map({d: k for k, d in enumerate(domains)}).to_numpy(dtype=np.int64)
    cutoffs = np.asarray(cutoffs_gpt, dtype=np.float64)
    above = ok_gpt >= cutoff_gpt
    hard = part["as_concentrate_pct"].to_numpy() > config.penalty.case_by_case_pct
    metal = tonnes * ok_gpt

    def share(weight: np.ndarray) -> float:
        total = float(weight[above].sum())
        return float(weight[above & hard].sum()) / total if total > 0 else float("nan")

    return GeometResult(
        arsenic,
        table,
        _summary(
            domains,
            cutoffs,
            _metrics(gpt, tonnes, part, groups, len(domains), cutoffs),
            _metrics(ok_gpt[:, None], tonnes, part, groups, len(domains), cutoffs),
        ),
        _bins(domains, part[above], tonnes[above], ok_gpt[above], config),
        _sensitivity(gpt, ok_gpt, tonnes, part["as_ppm"].to_numpy(), cutoff_gpt, config),
        (share(tonnes), share(metal)),
    )


def _n(value: float, digits: int = 0) -> str:
    """Número con espacio como separador de miles (— si no es finito)."""
    if not np.isfinite(value):
        return "—"
    return f"{value:,.{digits}f}".replace(",", " ")


def _markdown(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """Tabla Markdown con la primera columna a la izquierda."""
    align = ["---", *["---:"] * (len(header) - 1)]
    return "\n".join("| " + " | ".join(r) + " |" for r in (header, align, *rows))


def build_geomet_report(result: GeometResult, config: GeometConfig, cutoff_gpt: float) -> str:
    """Reporte Markdown de la geometalurgia.

    Args:
        result: salida de `build_geomet`.
        config: `configs/geomet.yaml`.
        cutoff_gpt: ley de corte del proyecto (g/t).

    Returns:
        Texto de `reports/geometalurgia.md`.
    """
    title = "# Geometalurgia: recuperación y penalidad por As (tarea 6.1)"
    if result.summary.empty:
        return f"{title}\n\n> {DISCLAIMER}.\n\nNo hay bloques clasificados con Au y As.\n"
    r, p = config.recovery, config.penalty
    at_cutoff = result.summary[np.isclose(result.summary["cutoff_gpt"], cutoff_gpt)]
    records = [{str(k): v for k, v in x.items()} for x in at_cutoff.to_dict("records")]
    results = [
        [
            str(x["domain"]),
            _n(float(x["as_ppm_ok"])),
            _n(100 * float(x["recovery_ok"]), 1),
            _n(float(x["as_ppm_p50"])),
            _n(100 * float(x["recovery_p50"]), 1),
            f"{_n(float(x['ounces_p50']) / 1e3)}",
            f"{_n(float(x['recovered_ounces_p50']) / 1e3)} "
            f"({_n(float(x['recovered_ounces_p10']) / 1e3)}–"
            f"{_n(float(x['recovered_ounces_p90']) / 1e3)})",
            _n(float(x["ounces_ok"]) / 1e3),
            _n(float(x["recovered_ounces_ok"]) / 1e3),
            _n(float(x["penalty_usd_t_ok"]), 2),
            _n(float(x["penalty_usd_t_p50"]), 2),
            _n(float(arsenic_in_concentrate(np.array([float(x["as_ppm_ok"])]), p)[0]), 2),
        ]
        for x in records
    ]
    source = result.blocks.groupby("domain")["as_source"].agg(
        lambda s: float((s == DOMAIN_MEAN).mean())
    )
    estimates = [
        [
            str(x["domain"]),
            _n(float(x["composites"])),
            _n(float(x["composite_mean"])),
            _n(float(x["declustered_mean"])),
            _n(float(x["ok_mean"])),
            _n(float(x["ok_negative"])),
            f"{100 * float(source[str(x['domain'])]):.1f} %",
        ]
        for x in result.arsenic.summary.to_dict("records")
        if str(x["domain"]) in source.index
    ]
    total_bins = result.bins[result.bins["domain"] == TOTAL]
    bins = [
        [
            f"{x['as_from_ppm']:g}–{x['as_to_ppm']:g}"
            if np.isfinite(float(x["as_to_ppm"]))
            else f"≥ {x['as_from_ppm']:g}",
            _n(float(x["tonnes"]) / 1e6, 1),
            _n(float(x["ounces"]) / 1e3),
            _n(float(x["recovered_ounces"]) / 1e3),
            _n(float(x["penalty_usd"]) / 1e6, 1),
        ]
        for x in total_bins.to_dict("records")
    ]
    slopes = [
        [
            f"{100 * float(x['slope_per_decade']):g}" + (" (vigente)" if x["current"] else ""),
            _n(100 * float(x["recovery_ok"]), 1),
            _n(float(x["recovered_ounces_ok"]) / 1e3),
            f"{_n(float(x['recovered_ounces_p50']) / 1e3)} "
            f"({_n(float(x['recovered_ounces_p10']) / 1e3)}–"
            f"{_n(float(x['recovered_ounces_p90']) / 1e3)})",
        ]
        for x in result.sensitivity.to_dict("records")
    ]
    sections = [
        title,
        f"> **{DISCLAIMER}.** No hay ensayos metalúrgicos: la curva de recuperación y el "
        "balance del concentrado son supuestos, no mediciones.",
        "## Método\n\n"
        f"**As por bloque.** Kriging ordinario de `{config.variable}` con bordes duros, los "
        "parámetros de búsqueda del Au (4.2) y variogramas propios (`arsenic_models`). Las "
        "estimaciones negativas se llevan a 0. Donde el kriging no llega, el bloque toma la media "
        "desagrupada de su dominio.\n\n"
        f"**Recuperación de Au.** `Rec = {r.maximum:g} − {r.slope_per_decade:g} · "
        f"log10(As / {r.as_ref_ppm:g} ppm)`, entre {r.minimum:g} y {r.maximum:g}; bajo "
        f"{r.as_ref_ppm:g} ppm no hay castigo `[SUPUESTO]`.\n\n"
        f"**Penalidad.** Se vende un concentrado con el {100 * p.mass_pull:g} % de la masa y el "
        f"{100 * p.arsenic_recovery:g} % del As. Se cobran {p.usd_per_step:.2f} USD por tonelada "
        f"de concentrado por cada {p.step_pct:g} % de As sobre {p.threshold_pct:g} % (tarifa y "
        "umbral de reportes públicos citados en configs/geomet.yaml), y se reparten en el "
        "mineral tratado.",
        "## As estimado (ppm)\n\n"
        + _markdown(
            ["Dominio", "Compósitos", "Media comp.", "Desagr.", "Media OK", "OK < 0", "Con media"],
            estimates,
        )
        + "\n\n*Con media*: bloques con Au que usan la media desagrupada del dominio.",
        f"## Sobre {cutoff_gpt:g} g/t, bloques clasificados\n\n"
        + _markdown(
            [
                "Dominio",
                "As OK (ppm)",
                "Rec. del metal OK (%)",
                "As SGS P50 (ppm)",
                "Rec. del metal SGS P50 (%)",
                "koz P50",
                "koz recuperables P50 (P10–P90)",
                "koz OK",
                "koz recuperables OK",
                "Penalidad OK (USD/t)",
                "Penalidad SGS P50 (USD/t)",
                "As del concentrado mezclado OK (%)",
            ],
            results,
        )
        + "\n\nLa recuperación es la del metal (onzas recuperadas / contenidas).",
        f"## Por contenido de As (OK, sobre {cutoff_gpt:g} g/t)\n\n"
        + _markdown(["As (ppm)", "Mt", "koz", "koz recuperables", "Penalidad (MUSD)"], bins)
        + f"\n\nEl {_n(100 * result.negotiated[0])} % de esas toneladas, con el "
        f"{_n(100 * result.negotiated[1])} % de las onzas, daría por separado un concentrado con "
        f"más de {p.case_by_case_pct:g} % As. Sobre ese nivel la penalidad se negocia caso a caso "
        "o el concentrado se rechaza, y la tarifa lineal ya no sirve. Mezclar no lo resuelve por "
        "sí solo: la tabla anterior muestra el As del concentrado si se mezclara todo el material "
        "del dominio.",
        "## Sensibilidad a la pendiente\n\nPuntos de recuperación que se pierden por cada década "
        "de As (total). El máximo tampoco tiene ensayos detrás: cada punto que baja quita un "
        "punto a la recuperación.\n\n"
        + _markdown(["Pendiente", "Rec. OK (%)", "koz rec. OK", "koz rec. P50 (P10–P90)"], slopes),
        "## Qué no incluye\n\n"
        "- La banda P10–P90 mide solo la variabilidad del Au. El As de cada bloque es el mismo en "
        "todas las realizaciones, aunque en los datos sube con el Au. Falta su incertidumbre y, "
        "además, donde una realización sube el Au el As no lo acompaña: el material elegido con la "
        "SGS tiene menos As que con el OK y su recuperación y su penalidad salen optimistas. Lo "
        "corregiría una cosimulación Au–As.\n"
        "- La penalidad se suma bloque a bloque. Con la tarifa lineal es una cota superior de la "
        "que pagaría la mezcla, porque el mineral limpio diluye al sucio; deja de serlo si el "
        "concentrado pasa al nivel de negociación.\n"
        "- La tarifa y el umbral vienen sobre todo de concentrados de Cu-Au; no se encontró una "
        "tarifa pública para uno de Au con arsenopirita.\n"
        "- No distingue Au libre de Au en arsenopirita ni otros elementos penalizables (Sb, Hg).",
    ]
    return "\n\n".join(sections) + "\n"


def write_geomet(root: Path) -> GeometResult:
    """Lee las entradas gold, estima el As y escribe tablas y reporte.

    Args:
        root: raíz del repositorio.

    Returns:
        Tablas geometalúrgicas.

    Raises:
        FileNotFoundError: si falta alguna entrada.
        ValueError: si las entradas son de modelos de bloques distintos.
    """
    configs = root / "configs"
    project = load_project_config(configs / "project.yaml")
    composites_config = load_composites_config(configs / "composites.yaml")
    kriging = load_kriging_config(configs / "kriging.yaml")
    config = load_geomet_config(configs / "geomet.yaml")
    cutoff_gpt = load_contrast_config(configs / "contrast.yaml").cutoff_gpt
    gold = project.paths.resolve("gold", root)
    name = composites_config.table_name(composites_config.default_length_m)
    for path, command in (
        (gold / f"{name}.parquet", "make composites"),
        (gold / "block_model.parquet", "make kriging"),
        (gold / ZARR_NAME, "make sgs"),
        (gold / f"{CLASS_TABLE}.parquet", "make resources"),
    ):
        if not path.exists():
            raise FileNotFoundError(f"falta {path}: corre antes `{command}`")
    blocks = pd.read_parquet(gold / "block_model.parquet")
    simulated = load_realizations(gold, blocks, kriging.variable)
    arsenic = estimate_arsenic(
        pd.read_parquet(gold / f"{name}.parquet"),
        blocks,
        config.variable,
        load_variography_config(configs / "variography.yaml"),
        kriging,
        load_eda_config(configs / "eda.yaml").declustering,
        project.seed,
    )
    result = build_geomet(
        blocks,
        simulated,
        pd.read_parquet(gold / f"{CLASS_TABLE}.parquet"),
        arsenic,
        config,
        f"{grade_prefix(kriging.variable)}_ok",
        load_resources_config(configs / "resources.yaml").cutoffs_gpt,
        cutoff_gpt,
    )
    for table_name, frame in zip(TABLES, result_frames(result), strict=True):
        write_parquet_atomic(frame, gold / f"{table_name}.parquet")
    reports = project.paths.resolve("reports", root)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_geomet_report(result, config, cutoff_gpt), encoding="utf-8", newline="\n"
    )
    return result


def result_frames(result: GeometResult) -> tuple[pd.DataFrame, ...]:
    """Tablas gold de un resultado, en el orden de `TABLES`."""
    return (
        result.arsenic.models,
        result.blocks,
        result.summary,
        result.bins,
        result.sensitivity,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make geomet`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una entrada o no corresponde.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.geomet.geomet_io",
        description="As, recuperación y penalidad por bloque → reports/geometalurgia.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        result = write_geomet(root)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if result.summary.empty:
        print(f"geomet: sin bloques clasificados; reporte en reports/{REPORT_NAME}")
        return 0
    current = result.sensitivity[result.sensitivity["current"]].to_dict("records")[0]
    print(
        f"geomet: {_n(float(current['recovered_ounces_p50']) / 1e3)} koz recuperables (P50), "
        f"recuperación OK {100 * float(current['recovery_ok']):.1f} %; "
        f"reporte en reports/{REPORT_NAME}"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
