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
    normal_scores,
    select_major_azimuth,
    unit_vector,
    variogram_map,
    variogram_value,
)
from minetwin.io.parquet import write_parquet_atomic

EXPERIMENTAL_TABLE: Final = "variogram_experimental"
MAPS_TABLE: Final = "variogram_maps"
MODELS_TABLE: Final = "variogram_models"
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
        azimuth_scores: γ medio de las primeras clases por azimut (elección de la dirección).
    """

    domain: str
    variable: str
    n: int
    variance: float
    experimental: pd.DataFrame
    variogram_map: pd.DataFrame
    model: VariogramModel
    azimuth_scores: pd.DataFrame


def model_domain(
    composites: pd.DataFrame,
    domain: str,
    variable: str,
    values_column: str,
    config: VariographyConfig,
    major_azimuth_deg: float | None = None,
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
    azimuths = [float(a) for a in np.arange(0.0, 180.0, d.azimuth_step_deg)]
    chosen, scores = select_major_azimuth(
        values, pairs, azimuths, template, config.lag_m, d.selection_max_lag_m, config.min_pairs
    )
    major_az = chosen if major_azimuth_deg is None else major_azimuth_deg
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
    nugget = fit_nugget(frames["sondaje"], variance, config.min_pairs)
    vectors = {
        name: unit_vector(dir_.azimuth_deg, dir_.dip_deg) for name, dir_ in principal.items()
    }
    model = fit_model(
        {name: frames[name] for name in principal},
        vectors,
        nugget,
        variance,
        major_az,
        config.min_pairs,
        config.lag_m,
        config.max_lag_m,
    )
    experimental = pd.concat(
        [frame.assign(direction=name) for name, frame in frames.items()], ignore_index=True
    )
    vmap = variogram_map(values, pairs, config.map_cell_m, config.max_lag_m, d.angle_tolerance_deg)
    return DomainVariography(
        domain, variable, len(values), variance, experimental, vmap, model, scores
    )


def build_variography(
    composites: pd.DataFrame, config: VariographyConfig
) -> list[DomainVariography]:
    """Variografía de todos los dominios con datos suficientes, para la ley y sus normal scores.

    Args:
        composites: compósitos del largo principal (se usan los estimables).
        config: `configs/variography.yaml`.

    Returns:
        Una entrada por dominio y variable, en orden de dominio.
    """
    usable = composites[composites["estimable"] & composites[config.variable].notna()]
    out = []
    for domain, group in usable.groupby("domain", sort=True):
        if len(group) < config.min_samples:
            continue
        scored = group.assign(_ns=normal_scores(group[config.variable].to_numpy(dtype=np.float64)))
        # La dirección mayor se elige en normal scores (robustos ante leyes extremas) y se usa
        # también para la ley: un mismo dominio, una misma anisotropía.
        ns = model_domain(scored, str(domain), config.normal_score_variable, "_ns", config)
        grade = model_domain(
            scored, str(domain), config.variable, config.variable, config, ns.model.azimuth_deg
        )
        out += [grade, ns]
    return out


def tables(results: Sequence[DomainVariography]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Tablas gold de la variografía.

    Args:
        results: salida de `build_variography`.

    Returns:
        `(experimental, mapas, modelos)`; los modelos llevan el JSON de `VariogramModel.to_dict`.
        Sin dominios modelables, tablas vacías con sus columnas.
    """
    if not results:
        return (
            pd.DataFrame(columns=["domain", "variable", "direction", *EXPERIMENTAL_COLUMNS]),
            pd.DataFrame(columns=["domain", "variable", "hx_m", "hy_m", "gamma", "n_pairs"]),
            pd.DataFrame(columns=list(MODEL_COLUMNS)),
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
                "model_json": json.dumps(r.model.to_dict()),
            }
        )
    lead = ["domain", "variable", "direction"]
    experimental = experimental[lead + [c for c in experimental.columns if c not in lead]]
    lead_map = ["domain", "variable"]
    maps = maps[lead_map + [c for c in maps.columns if c not in lead_map]]
    return experimental, maps, pd.DataFrame(rows, columns=list(MODEL_COLUMNS))


def fit_error(result: DomainVariography) -> float:
    """Error cuadrático medio del modelo en las tres direcciones principales, ponderado por pares.

    Args:
        result: variografía de un dominio y variable.

    Returns:
        `√(Σ N (γ_exp − γ_mod)² / Σ N) / varianza` (adimensional; NaN sin clases).
    """
    exp = result.experimental
    used = exp[exp["direction"].isin(["mayor", "menor", "vertical"]) & exp["gamma"].notna()]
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
"""Error de ajuste (relativo a la varianza) sobre el que se pide revisar el modelo."""


def review_notes(results: Sequence[DomainVariography], config: VariographyConfig) -> list[str]:
    """Avisos para revisar a mano: alcances en el tope del ajuste y ajustes pobres.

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
        capped = [
            axis
            for axis, value in (
                ("mayor", max((s.range_major_m for s in r.model.structures), default=0.0)),
                ("menor", max((s.range_minor_m for s in r.model.structures), default=0.0)),
                ("vertical", max((s.range_vertical_m for s in r.model.structures), default=0.0)),
            )
            if value >= limit - 1e-6
        ]
        if capped:
            notes.append(
                f"- {label}: alcance {', '.join(capped)} en el tope ({_n(limit)} m); el variograma "
                f"no llega a la meseta dentro de {_n(config.max_lag_m)} m."
            )
        error = fit_error(r)
        if error > POOR_FIT:
            notes.append(
                f"- {label}: ajuste pobre (error {error:.2f}); la ley con tope es muy asimétrica, "
                "conviene apoyarse en el modelo de normal scores."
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
        ratio = fit_error(r)
        nugget_pct = 100 * r.model.nugget / r.model.total_sill if r.model.total_sill > 0 else 0.0
        rows.append(
            f"| {r.domain} | `{r.variable}` | {_n(r.n)} | {r.model.azimuth_deg:g}° | "
            f"{_n(r.model.nugget, digits)} ({nugget_pct:.0f} %) | {ranges} | {ratio:.2f} |"
        )
    skipped = f"Dominios con menos de {config.min_samples} compósitos estimables no se modelan."
    sections = [
        "# Variografía (tarea 4.1)",
        f"> {DISCLAIMER}.",
        "## Método\n\n"
        "Variogramas experimentales de Matheron con código propio (validado contra scikit-gstat), "
        f"sobre los compósitos estimables, en clases de {config.lag_m:g} m hasta "
        f"{config.max_lag_m:g} m. La pepita sale del variograma a lo largo del sondaje (clases de "
        f"{config.downhole_lag_m:g} m). La dirección mayor es el azimut horizontal (cada "
        f"{d.azimuth_step_deg:g}°, tolerancia ±{d.angle_tolerance_deg:g}°, bandas de "
        f"{d.bandwidth_horizontal_m:g} m en planta y {d.bandwidth_vertical_m:g} m en vertical) con "
        f"menor γ medio hasta {d.selection_max_lag_m:g} m; la menor es la perpendicular horizontal "
        "y la tercera, la vertical; la dirección se elige en normal scores y vale para las dos "
        "variables. El modelo es pepita + dos esféricas con anisotropía geométrica y meseta "
        "total igual a la varianza, ajustado por mínimos cuadrados ponderados (pesos de "
        "Cressie) en las tres direcciones a la vez, sin clases de menos de "
        f"{config.min_pairs} pares y con alcances de hasta 1.5 veces la distancia máxima. Se "
        "modela la ley con tope "
        f"(`{config.variable}`, para el kriging) y sus normal scores "
        f"(`{config.normal_score_variable}`, para la SGS). {skipped}",
        "## Modelos\n\n"
        "Estructuras: meseta × esf(alcance mayor / menor / vertical). La pepita va también como "
        "porcentaje de la meseta. El ajuste es el error cuadrático medio ponderado, relativo a la "
        "varianza (0 = el modelo pasa por todos los puntos).\n\n"
        "| Dominio | Variable | n | Azimut mayor | Pepita | Estructuras | Ajuste |\n"
        "|---|---|---:|---:|---:|---|---:|\n" + "\n".join(rows),
        "## Revisión\n\n"
        "El ajuste es automático: la página **Variografía** de la web muestra cada variograma "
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
    results = build_variography(pd.read_parquet(source), config)
    for table_name, frame in zip(
        (EXPERIMENTAL_TABLE, MAPS_TABLE, MODELS_TABLE), tables(results), strict=True
    ):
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
