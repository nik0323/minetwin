"""Variografía por dominio: tablas gold y reporte (tarea 4.1).

Entrada: gold `composites_<L>m` del largo principal (compósitos estimables). Para cada dominio con
al menos `min_samples` compósitos y cada variable (la ley y sus normal scores) se calcula:

- el variograma a lo largo del sondaje (pepita),
- la dirección horizontal de mayor continuidad (variogramas cada `azimuth_step_deg`),
- los variogramas experimentales omnidireccional, mayor, menor y vertical,
- el mapa de variograma horizontal y
- el modelo anidado ajustado.

Salidas: gold `variogram_experimental`, `variogram_maps`, `variogram_models` y
`reports/variografia.md`.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

from minetwin.config import (
    VariographyConfig,
    find_project_root,
    load_composites_config,
    load_project_config,
    load_variography_config,
)
from minetwin.geostats.variography import (
    EXPERIMENTAL_COLUMNS,
    RANGE_LIMIT_FACTOR,
    Direction,
    VariogramModel,
    direction_mask,
    downhole_variogram,
    experimental_variogram,
    find_pairs,
    fit_model,
    fit_nugget,
    grade_model,
    normal_scores,
    select_major_azimuth,
    tied_fraction,
    unit_vector,
    useful_classes,
    variogram_map,
    variogram_value,
)
from minetwin.io.parquet import write_parquet_atomic
from minetwin.utils.seeds import derive_seed

EXPERIMENTAL_TABLE: Final = "variogram_experimental"
MAPS_TABLE: Final = "variogram_maps"
MODELS_TABLE: Final = "variogram_models"
AZIMUTHS_TABLE: Final = "variogram_azimuths"
TABLES: Final = (EXPERIMENTAL_TABLE, MAPS_TABLE, MODELS_TABLE, AZIMUTHS_TABLE)
REPORT_NAME: Final = "variografia.md"
MODEL_COLUMNS: Final = (
    "domain",
    "variable",
    "n",
    "variance",
    "nugget",
    "total_sill",
    "azimuth_deg",
    "range_major_m",
    "range_minor_m",
    "range_vertical_m",
    "sill_ratio",
    "fit_error",
    "tied_fraction",
    "min_pairs",
    "model_json",
)
DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"
DIRECTIONS: Final = ("omni", "mayor", "menor", "vertical", "sondaje")
"""Variogramas experimentales por variable: omnidireccional, tres principales y a lo largo del
sondaje."""


@dataclass(frozen=True)
class DomainVariography:
    """Variografía de un dominio y una variable.

    Attributes:
        domain: código del dominio de estimación.
        variable: columna modelada.
        n: compósitos usados.
        variance: varianza de los datos (unidad al cuadrado).
        experimental: variogramas experimentales (columna `direction`, ver `DIRECTIONS`).
        variogram_map: mapa horizontal.
        model: modelo ajustado.
        azimuth_scores: γ medio de las primeras clases por azimut (elección de la dirección;
            vacío si el azimut vino dado).
        tied_fraction: fracción de los compósitos con la ley más repetida (límite de detección).
    """

    domain: str
    variable: str
    n: int
    variance: float
    experimental: pd.DataFrame
    variogram_map: pd.DataFrame
    model: VariogramModel
    azimuth_scores: pd.DataFrame
    tied_fraction: float = 0.0


def model_domain(
    composites: pd.DataFrame,
    domain: str,
    variable: str,
    values_column: str,
    config: VariographyConfig,
    major_azimuth_deg: float | None = None,
    tied: float = 0.0,
    scores_model: VariogramModel | None = None,
) -> DomainVariography:
    """Variografía completa de un dominio para una columna de valores.

    Args:
        composites: compósitos estimables del dominio (`hole_id`, `depth_from`, `depth_to`,
            `x_mid`, `y_mid`, `z_mid` y `values_column`).
        domain: código del dominio (rótulo).
        variable: nombre de la variable (rótulo; p. ej. `au_ppb_cap_ns`).
        values_column: columna con los valores (sin NaN tras filtrar).
        config: `configs/variography.yaml`.
        major_azimuth_deg: azimut de la dirección mayor (°); `None` = elegirlo con estos datos.
        tied: fracción de leyes empatadas (se informa).
        scores_model: modelo de los normal scores de la misma variable; si se da, el modelo se
            deduce de él (`grade_model`) en vez de ajustarse, y su dirección mayor manda.

    Returns:
        Experimentales, mapa, modelo y puntajes por azimut.
    """
    data = composites[composites[values_column].notna()]
    values = data[values_column].to_numpy(dtype=np.float64)
    points = data[["x_mid", "y_mid", "z_mid"]].to_numpy(dtype=np.float64)
    variance = float(values.var())
    pairs = find_pairs(points, config.max_lag_m)
    d = config.directions
    template = Direction(
        "h", 0.0, 0.0, d.angle_tolerance_deg, d.bandwidth_horizontal_m, d.bandwidth_vertical_m
    )
    if scores_model is not None:
        major_azimuth_deg = scores_model.azimuth_deg
    if major_azimuth_deg is None:
        azimuths = [float(a) for a in np.arange(0.0, 180.0, d.azimuth_step_deg)]
        major_az, scores = select_major_azimuth(
            values, pairs, azimuths, template, config.lag_m, d.selection_max_lag_m, config.min_pairs
        )
    else:
        major_az = major_azimuth_deg
        scores = pd.DataFrame(columns=["azimuth_deg", "mean_gamma", "n_pairs"])
    principal = {
        "mayor": Direction(
            "mayor",
            major_az,
            0.0,
            d.angle_tolerance_deg,
            d.bandwidth_horizontal_m,
            d.bandwidth_vertical_m,
        ),
        "menor": Direction(
            "menor",
            (major_az + 90.0) % 360.0,
            0.0,
            d.angle_tolerance_deg,
            d.bandwidth_horizontal_m,
            d.bandwidth_vertical_m,
        ),
        "vertical": Direction(
            "vertical",
            0.0,
            -90.0,
            d.angle_tolerance_deg,
            d.bandwidth_horizontal_m,
            d.bandwidth_horizontal_m,
        ),
    }
    frames = {"omni": experimental_variogram(values, pairs, config.lag_m, config.max_lag_m)}
    for name, direction in principal.items():
        frames[name] = experimental_variogram(
            values, pairs, config.lag_m, config.max_lag_m, direction_mask(pairs, direction)
        )
    mids = ((data["depth_from"] + data["depth_to"]) / 2).to_numpy(dtype=np.float64)
    holes = np.asarray(data["hole_id"].astype(str), dtype=np.str_)
    frames["sondaje"] = downhole_variogram(
        holes, mids, values, config.downhole_lag_m, config.downhole_max_lag_m
    )
    if scores_model is not None:
        model = grade_model(values, scores_model, config.lag_m, config.max_lag_m)
    else:
        model = fit_model(
            {name: frames[name] for name in principal},
            {name: unit_vector(axis.azimuth_deg, axis.dip_deg) for name, axis in principal.items()},
            fit_nugget(frames["sondaje"], variance, config.min_pairs),
            variance,
            major_az,
            config.min_pairs,
            config.lag_m,
            config.max_lag_m,
            sill_band=config.sill_band,
            min_classes=config.min_direction_classes,
        )
    experimental = pd.concat(
        [frame.assign(direction=name) for name, frame in frames.items()], ignore_index=True
    )
    vmap = variogram_map(values, pairs, config.map_cell_m, config.max_lag_m, d.angle_tolerance_deg)
    return DomainVariography(
        domain, variable, len(values), variance, experimental, vmap, model, scores, tied
    )


def build_variography(
    composites: pd.DataFrame, config: VariographyConfig, seed: int
) -> list[DomainVariography]:
    """Variografía de todos los dominios con datos suficientes, para la ley y sus normal scores.

    Args:
        composites: compósitos del largo principal (se usan los estimables).
        config: `configs/variography.yaml`.
        seed: semilla del proyecto (desempate de los normal scores, una por dominio).

    Returns:
        Una entrada por dominio y variable, en orden de dominio.
    """
    usable = composites[composites["estimable"] & composites[config.variable].notna()]
    out = []
    for domain, group in usable.groupby("domain", sort=True):
        if len(group) < config.min_samples:
            continue
        grade_values = group[config.variable].to_numpy(dtype=np.float64)
        tied = tied_fraction(grade_values)
        # Despiking aleatorio: el empate en el límite de detección no colapsa los puntajes.
        rng = np.random.default_rng(derive_seed(seed, "variography", str(domain)))
        scored = group.assign(_ns=normal_scores(grade_values, rng))
        # El modelo se ajusta en normal scores (robustos ante leyes extremas) y de él se deduce el
        # de la ley: un mismo dominio, una misma dirección y unos mismos alcances (ADR-039).
        ns = model_domain(
            scored, str(domain), config.normal_score_variable, "_ns", config, tied=tied
        )
        grade = model_domain(
            scored,
            str(domain),
            config.variable,
            config.variable,
            config,
            tied=tied,
            scores_model=ns.model,
        )
        out += [grade, ns]
    return out


def tables(
    results: Sequence[DomainVariography], min_pairs: int = 0
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Tablas gold de la variografía.

    Args:
        results: salida de `build_variography`.
        min_pairs: pares mínimos por clase usados en el ajuste (se guarda con cada modelo).

    Returns:
        `(experimental, mapas, modelos, azimuts)`; los modelos llevan el JSON de
        `VariogramModel.to_dict`. Sin dominios modelables, tablas vacías con sus columnas.
    """
    azimuth_columns = ["domain", "variable", "azimuth_deg", "mean_gamma", "n_pairs"]
    if not results:
        return (
            pd.DataFrame(columns=["domain", "variable", "direction", *EXPERIMENTAL_COLUMNS]),
            pd.DataFrame(columns=["domain", "variable", "hx_m", "hy_m", "gamma", "n_pairs"]),
            pd.DataFrame(columns=list(MODEL_COLUMNS)),
            pd.DataFrame(columns=azimuth_columns),
        )
    experimental = pd.concat(
        [r.experimental.assign(domain=r.domain, variable=r.variable) for r in results],
        ignore_index=True,
    )
    maps = pd.concat(
        [r.variogram_map.assign(domain=r.domain, variable=r.variable) for r in results],
        ignore_index=True,
    )
    rows: list[dict[str, object]] = []
    for r in results:
        s = r.model.structures
        rows.append(
            {
                "domain": r.domain,
                "variable": r.variable,
                "n": r.n,
                "variance": r.variance,
                "nugget": r.model.nugget,
                "total_sill": r.model.total_sill,
                "azimuth_deg": r.model.azimuth_deg,
                "range_major_m": max((x.range_major_m for x in s), default=0.0),
                "range_minor_m": max((x.range_minor_m for x in s), default=0.0),
                "range_vertical_m": max((x.range_vertical_m for x in s), default=0.0),
                "sill_ratio": r.model.total_sill / r.variance if r.variance > 0 else np.nan,
                "fit_error": fit_error(r, min_pairs),
                "tied_fraction": r.tied_fraction,
                "min_pairs": min_pairs,
                "model_json": json.dumps(r.model.to_dict()),
            }
        )
    lead = ["domain", "variable", "direction"]
    experimental = experimental[lead + [c for c in experimental.columns if c not in lead]]
    lead_map = ["domain", "variable"]
    maps = maps[lead_map + [c for c in maps.columns if c not in lead_map]]
    azimuths = pd.concat(
        [
            r.azimuth_scores.assign(domain=r.domain, variable=r.variable)
            for r in results
            if len(r.azimuth_scores)
        ]
        or [pd.DataFrame(columns=azimuth_columns)],
        ignore_index=True,
    )[azimuth_columns]
    return experimental, maps, pd.DataFrame(rows, columns=list(MODEL_COLUMNS)), azimuths


def fit_error(result: DomainVariography, min_pairs: int = 0) -> float:
    """Error cuadrático medio del modelo en las tres direcciones principales, ponderado por pares.

    Args:
        result: variografía de un dominio y variable.
        min_pairs: clases con menos pares no cuentan (las mismas que no entraron al ajuste).

    Returns:
        `√(Σ N (γ_exp − γ_mod)² / Σ N) / varianza` (adimensional; NaN sin clases).
    """
    exp = result.experimental
    used = exp[
        exp["direction"].isin(["mayor", "menor", "vertical"])
        & exp["gamma"].notna()
        & (exp["n_pairs"] >= min_pairs)
    ]
    if used.empty or result.variance <= 0:
        return float("nan")
    m = result.model
    vectors = {
        "mayor": unit_vector(m.azimuth_deg, 0.0),
        "menor": unit_vector(m.azimuth_deg + 90.0, 0.0),
        "vertical": unit_vector(0.0, -90.0),
    }
    u = np.vstack([vectors[str(name)] for name in used["direction"]])
    h = used["mean_distance_m"].to_numpy(dtype=np.float64)[:, None] * u
    diff = used["gamma"].to_numpy(dtype=np.float64) - variogram_value(m, h)
    n = used["n_pairs"].to_numpy(dtype=np.float64)
    return float(np.sqrt((n * diff**2).sum() / n.sum()) / result.variance)


POOR_FIT: Final = 0.3
"""Error de ajuste (relativo a la varianza) sobre el que se avisa."""


BOUND_TOLERANCE: Final = 1e-3
"""Tolerancia relativa para decir que un alcance quedó en una cota (el optimizador se detiene
apenas dentro de los límites)."""
TIED_WARNING: Final = 0.2
"""Fracción de leyes empatadas sobre la que se avisa (normal scores con despiking)."""


def review_notes(results: Sequence[DomainVariography], config: VariographyConfig) -> list[str]:
    """Avisos para revisar a mano cada modelo.

    De la ley, cuyo modelo sale del de normal scores, solo avisa si su experimental se aparta. De
    los normal scores avisa de direcciones con pocas clases útiles (alcance igualado al mayor),
    pepita en una cota, estructuras con alcance en el mínimo (`lag_m`) o en el tope del ajuste,
    ajustes pobres y leyes muy empatadas.

    Args:
        results: salida de `build_variography`.
        config: `configs/variography.yaml`.

    Returns:
        Líneas Markdown (una por aviso, o una que dice que no hay avisos).
    """
    limit = RANGE_LIMIT_FACTOR * config.max_lag_m
    notes = []
    for r in results:
        label = f"{r.domain} `{r.variable}`"
        m = r.model
        exp = r.experimental
        error = fit_error(r, config.min_pairs)
        if not r.variable.endswith("_ns"):
            if error > POOR_FIT:
                notes.append(
                    f"- {label}: el experimental de la ley se aparta del modelo (error "
                    f"{error:.2f}): lo dominan unas pocas leyes extremas. Por eso el modelo sale "
                    "de los normal scores y no de esos puntos."
                )
            continue
        few = [
            name
            for name in ("menor", "vertical")
            if useful_classes(exp[exp["direction"] == name], config.min_pairs)
            < config.min_direction_classes
        ]
        if few:
            notes.append(
                f"- {label}: dirección {', '.join(few)} con menos de "
                f"{config.min_direction_classes} clases útiles; su alcance se igualó al mayor."
            )
        if m.nugget <= 1e-12 or m.nugget >= r.variance - 1e-12:
            bound = "0" if m.nugget <= 1e-12 else "la varianza"
            notes.append(
                f"- {label}: pepita en la cota ({bound}); revisar el variograma del sondaje."
            )
        capped = [
            axis
            for axis, value in (
                ("mayor", max((s.range_major_m for s in m.structures), default=0.0)),
                ("menor", max((s.range_minor_m for s in m.structures), default=0.0)),
                ("vertical", max((s.range_vertical_m for s in m.structures), default=0.0)),
            )
            if value >= limit * (1 - BOUND_TOLERANCE)
        ]
        if capped:
            notes.append(
                f"- {label}: alcance {', '.join(capped)} en el tope del ajuste ({_n(limit)} m), "
                f"más allá de los datos ({_n(config.max_lag_m)} m); revisar a mano."
            )
        if any(s.range_major_m <= config.lag_m * (1 + BOUND_TOLERANCE) for s in m.structures):
            notes.append(
                f"- {label}: una estructura con alcance mínimo ({_n(config.lag_m)} m): la escala "
                "corta queda por debajo de la primera clase y la resuelve la pepita del sondaje."
            )
        if error > POOR_FIT:
            notes.append(f"- {label}: ajuste pobre (error {error:.2f}); revisar a mano.")
        if r.tied_fraction > TIED_WARNING:
            notes.append(
                f"- {label}: {100 * r.tied_fraction:.0f} % de los compósitos comparte la ley más "
                "baja (límite de detección); los empates se desarmaron al azar (despiking)."
            )
    return notes or ["- Sin avisos."]


def _n(value: float, digits: int = 0) -> str:
    """Número con espacio como separador de miles."""
    return f"{value:,.{digits}f}".replace(",", " ")


def build_variography_report(
    results: Sequence[DomainVariography], config: VariographyConfig
) -> str:
    """Reporte Markdown de la variografía.

    Args:
        results: salida de `build_variography`.
        config: `configs/variography.yaml`.

    Returns:
        Texto de `reports/variografia.md`.
    """
    d = config.directions
    rows = []
    for r in results:
        s = r.model.structures
        ranges = " + ".join(
            f"{_n(x.sill, 3 if r.variable.endswith('_ns') else 0)} × esf({_n(x.range_major_m)}/"
            f"{_n(x.range_minor_m)}/{_n(x.range_vertical_m)} m)"
            for x in s
        )
        digits = 3 if r.variable.endswith("_ns") else 0
        error = fit_error(r, config.min_pairs)
        sill_ratio = r.model.total_sill / r.variance if r.variance > 0 else float("nan")
        nugget_pct = 100 * r.model.nugget / r.model.total_sill if r.model.total_sill > 0 else 0.0
        rows.append(
            f"| {r.domain} | `{r.variable}` | {_n(r.n)} | {r.model.azimuth_deg:g}° | "
            f"{_n(r.model.nugget, digits)} ({nugget_pct:.0f} %) | {ranges or '—'} | "
            f"{sill_ratio:.2f} | {error:.2f} |"
        )
    skipped = f"Dominios con menos de {config.min_samples} compósitos estimables no se modelan."
    sections = [
        "# Variografía (tarea 4.1)",
        f"> {DISCLAIMER}.",
        "## Método\n\n"
        "Variogramas experimentales de Matheron con código propio. Validación en los tests: el "
        "omnidireccional coincide con scikit-gstat, los direccionales con una referencia de "
        "fuerza bruta y el modelo anisótropo (inclinación y cabeceo 0) con gstools. "
        f"sobre los compósitos estimables, en clases de {config.lag_m:g} m hasta "
        f"{config.max_lag_m:g} m. La pepita sale del variograma a lo largo del sondaje (clases de "
        f"{config.downhole_lag_m:g} m). La dirección mayor es el azimut horizontal (cada "
        f"{d.azimuth_step_deg:g}°, tolerancia ±{d.angle_tolerance_deg:g}°, bandas de "
        f"{d.bandwidth_horizontal_m:g} m en planta y {d.bandwidth_vertical_m:g} m en vertical; "
        f"la dirección vertical usa {d.bandwidth_horizontal_m:g} m en sus dos ejes) con "
        f"menor γ medio hasta {d.selection_max_lag_m:g} m; la menor es la perpendicular horizontal "
        "y la tercera, la vertical; la dirección se elige en normal scores y vale para las dos "
        "variables. El modelo se ajusta en normal scores: pepita + dos esféricas con anisotropía "
        "geométrica y meseta "
        f"total entre {config.sill_band[0]:g} y {config.sill_band[1]:g} veces la varianza, "
        "ajustado por mínimos cuadrados ponderados (pesos de Cressie) en las tres direcciones a "
        f"la vez, sin clases de menos de {config.min_pairs} pares y con alcances de hasta "
        f"{RANGE_LIMIT_FACTOR:g} veces la distancia máxima. Los normal scores desarman al azar "
        "los empates (despiking, con semilla). El modelo de la ley con tope "
        f"(`{config.variable}`, para el kriging) no se ajusta a su experimental, que depende de "
        "unas pocas leyes extremas: se deduce del de sus normal scores "
        f"(`{config.normal_score_variable}`, para la SGS) con el modelo bigaussiano, por "
        "polinomios de Hermite y descontando el ruido del despiking (ADR-039). Conserva la "
        "dirección y los alcances, y su meseta es la varianza de los datos. Cambia el reparto: una "
        f"ley asimétrica pierde continuidad antes que sus rangos. {skipped}",
        "## Modelos\n\n"
        "Estructuras: meseta × esf(alcance mayor / menor / vertical). La pepita va también como "
        "porcentaje de la meseta. El ajuste es el error cuadrático medio ponderado, relativo a la "
        "varianza (0 = el modelo pasa por todos los puntos).\n\n"
        "| Dominio | Variable | n | Azimut mayor | Pepita | Estructuras | Meseta / var. | "
        "Ajuste |\n|---|---|---:|---:|---:|---|---:|---:|\n" + "\n".join(rows),
        "## Revisión\n\n"
        "El modelo es automático: la página **Variografía** de la web muestra cada variograma "
        "experimental con su modelo encima y el mapa horizontal para revisarlo. Avisos:\n\n"
        + "\n".join(review_notes(results, config)),
    ]
    return "\n\n".join(sections) + "\n"


def write_variography(root: Path) -> list[DomainVariography]:
    """Lee los compósitos principales y escribe tablas gold y reporte de variografía.

    Args:
        root: raíz del repositorio.

    Returns:
        Variografía por dominio y variable.

    Raises:
        FileNotFoundError: si faltan los compósitos.
    """
    paths = load_project_config(root / "configs" / "project.yaml").paths
    composites_config = load_composites_config(root / "configs" / "composites.yaml")
    config = load_variography_config(root / "configs" / "variography.yaml")
    gold = paths.resolve("gold", root)
    name = composites_config.table_name(composites_config.default_length_m)
    source = gold / f"{name}.parquet"
    if not source.is_file():
        raise FileNotFoundError(f"falta {source}: corre antes `make composites` (tarea 3.3)")
    seed = load_project_config(root / "configs" / "project.yaml").seed
    results = build_variography(pd.read_parquet(source), config, seed)
    for table_name, frame in zip(TABLES, tables(results, config.min_pairs), strict=True):
        write_parquet_atomic(frame, gold / f"{table_name}.parquet")
    reports = paths.resolve("reports", root)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_variography_report(results, config), encoding="utf-8", newline="\n"
    )
    return results


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make variography`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si faltan los compósitos.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.geostats.variography_io",
        description="Variografía por dominio → variogram_* + reports/variografia.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        results = write_variography(root)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    domains = sorted({r.domain for r in results})
    listed = ", ".join(domains)
    print(f"variografía: {len(domains)} dominios ({listed}), reporte en reports/{REPORT_NAME}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
