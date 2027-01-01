"""Módulo de molienda: descarga, tablas gold y `reports/molienda.md` (tarea 10.2, ADR-053).

Entrada: el registro horario de una planta de **oro** que no es la del proyecto. Salidas: gold
`grinding_effects`, `grinding_bins` y `grinding_tradeoff`. `download` usa la red; `build`, no.
"""

import argparse
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

from minetwin.config import (
    BondConfig,
    GrindingConfig,
    find_project_root,
    load_grinding_config,
    load_project_config,
)
from minetwin.economics.pit_io import markdown_table
from minetwin.grinding.bond import breakeven_grade, specific_energy, throughput_ratio
from minetwin.grinding.circuit import read_circuit, valid_hours
from minetwin.grinding.effect import MAIN, same_conditions, size_by_throughput, size_effects
from minetwin.io.external import download_sources, http_get, require_external
from minetwin.io.parquet import write_parquet_atomic
from minetwin.plant.plant_io import DISCLAIMER, number

EFFECTS_TABLE: Final = "grinding_effects"
BINS_TABLE: Final = "grinding_bins"
TRADEOFF_TABLE: Final = "grinding_tradeoff"
TABLES: Final = (EFFECTS_TABLE, BINS_TABLE, TRADEOFF_TABLE)
REPORT_NAME: Final = "molienda.md"
ORIGIN: Final = (
    "Datos públicos de una planta de oro real. No es la del proyecto: el módulo muestra el método."
)
SPEC_LABELS: Final = {
    "raw": "En bruto, todas las horas juntas",
    "month": "Dentro del mismo mes",
    "week": "Dentro de la misma semana",
    "main": "Misma semana, igual ley, tonelaje y sólidos",
    "day": "Mismo día, igual ley, tonelaje y sólidos",
}
GROUPS: Final = 5
"""Grupos de igual cantidad de horas, por tamaño de partícula."""


@dataclass(frozen=True)
class GrindingResult:
    """Tablas gold de la molienda.

    Attributes:
        effects: `minetwin.grinding.effect.EFFECT_COLUMNS`.
        bins: medianas por grupo de tamaño, en bruto y dentro de la misma semana.
        tradeoff: una fila con lo que pasa al moler más fino.
    """

    effects: pd.DataFrame
    bins: pd.DataFrame
    tradeoff: pd.DataFrame


def result_frames(result: GrindingResult) -> tuple[pd.DataFrame, ...]:
    """Tablas gold, en el orden de `TABLES`."""
    return result.effects, result.bins, result.tradeoff


def size_bins(hours: pd.DataFrame) -> pd.DataFrame:
    """Medianas por grupo de tamaño, en bruto y comparando dentro de la misma semana.

    Args:
        hours: salida de `valid_hours`.

    Returns:
        `reading` ("raw" es la que engaña; `MAIN`, la que iguala semana, ley, tonelaje y sólidos),
        `group` (1 = más fino), `size` (µm), `recovery` (%), `throughput` (t/h; nulo en `MAIN`,
        donde se mantiene igual) y `n`.
    """
    parts = []
    for reading, table in (("raw", hours), (MAIN, same_conditions(hours))):
        group = pd.qcut(table["size"].rank(method="first"), GROUPS, labels=False) + 1
        grouped = table.groupby(group.rename("group"))
        medians = grouped[["size", "recovery"]].median()
        flow = hours["throughput"].groupby(group).median() if reading == "raw" else np.nan
        found = medians.assign(throughput=flow, n=grouped.size()).reset_index()
        found.insert(0, "reading", reading)
        parts.append(found)
    return pd.concat(parts, ignore_index=True)


def change_size(
    size: float, new_size: float, recovery: float, gain: float, bond: BondConfig
) -> dict[str, float]:
    """Energía, tonelaje y oro al pasar de un tamaño a otro.

    Args:
        size: tamaño actual (µm).
        new_size: tamaño nuevo (µm), más fino o más grueso.
        recovery: recuperación actual (%).
        gain: cambio de la recuperación (puntos de %).
        bond: parámetros de Bond.

    Returns:
        `extra_kwh_t` (kWh/t); `throughput_change` y `gold_full`, cambio del tonelaje y del oro por
        hora a plena potencia (fracción); `gold_spare`, el del oro si sobra potencia (fracción); y
        `breakeven_au` (g/t), la ley en que el oro y la energía se compensan: moler más fino
        conviene sobre ella y más grueso, bajo ella. Infinito si no existe.
    """
    extra = specific_energy(new_size, bond.feed_um, bond.work_index) - specific_energy(
        size, bond.feed_um, bond.work_index
    )
    ratio = throughput_ratio(size, new_size, bond.feed_um)
    paid = gain if extra >= 0 else -gain
    return {
        "extra_kwh_t": extra,
        "throughput_change": ratio - 1,
        "gold_full": ratio * (recovery + gain) / recovery - 1,
        "gold_spare": gain / recovery,
        "breakeven_au": breakeven_grade(abs(extra), paid, bond.energy_usd_kwh, bond.gold_usd_oz),
    }


def tradeoff_table(
    hours: pd.DataFrame,
    effects: pd.DataFrame,
    elasticity: tuple[float, float, float],
    finer: float,
    bond: BondConfig,
) -> pd.DataFrame:
    """Qué se gana y qué se pierde al moler más fino desde el tamaño mediano.

    Args:
        hours: salida de `valid_hours`.
        effects: salida de `size_effects`.
        elasticity: salida de `size_by_throughput`.
        finer: reducción del tamaño (fracción).
        bond: parámetros de Bond.

    Returns:
        Una fila. Tamaños en µm, `extra_kwh_t` en kWh/t, `recovery_gain` en puntos de %,
        `throughput_change` y `gold_change` como fracción a potencia fija, y `breakeven_au` en g/t.
    """
    size, recovery = (float(hours[c].median()) for c in ("size", "recovery"))
    new_size = size * (1 - finer)
    main = effects[(effects["spec"] == MAIN) & (effects["lag_h"] == 0)].iloc[0]
    gain = float(main["effect"])
    change = change_size(size, new_size, recovery, gain, bond)
    row = {
        "size": size,
        "new_size": new_size,
        "recovery": recovery,
        "recovery_gain": gain,
        "extra_kwh_t": change["extra_kwh_t"],
        "throughput_change": change["throughput_change"],
        "gold_change": change["gold_full"],
        "breakeven_au": change["breakeven_au"],
        "elasticity": elasticity[0],
        "elasticity_low": elasticity[1],
        "elasticity_high": elasticity[2],
    }
    return pd.DataFrame([row])


def build_grinding(raw: pd.DataFrame, config: GrindingConfig, seed: int) -> GrindingResult:
    """Todas las tablas del módulo (determinista).

    Args:
        raw: salida de `read_circuit`.
        config: `configs/grinding.yaml`.
        seed: semilla.

    Returns:
        Tablas gold.
    """
    hours = valid_hours(raw, config.limits)
    effects = size_effects(hours, config.effect, seed)
    elasticity = size_by_throughput(hours, config.effect, seed)
    tradeoff = tradeoff_table(hours, effects, elasticity, config.effect.finer, config.bond)
    return GrindingResult(effects, size_bins(hours), tradeoff)


def _points(value: float) -> str:
    """Puntos de recuperación, siempre con su signo."""
    text = number(value, 2)
    return text if value <= 0 or not np.isfinite(value) else f"+{text}"


def _range(row: pd.Series) -> str:
    return f"{_points(float(row['low']))} a {_points(float(row['high']))}"


def effect_note(effects: pd.DataFrame, finer: float) -> str:
    """Compara la lectura en bruto con la principal y dice si el efecto se distingue de cero.

    Args:
        effects: tabla `grinding_effects`.
        finer: reducción del tamaño (fracción).

    Returns:
        Un párrafo.
    """
    now = effects[effects["lag_h"] == 0]
    raw, main = (now[now["spec"] == name].iloc[0] for name in ("raw", MAIN))
    flips = float(raw["effect"]) * float(main["effect"]) < 0
    lags = effects[effects["spec"] == MAIN]
    apart = (lags["low"] > 0) | (lags["high"] < 0)
    verdict = (
        "El efecto se distingue de cero."
        if bool(apart.all())
        else "Es un efecto chico y al límite: con otro desfase ya no se distingue de cero."
        if float(main["low"]) > 0 or float(main["high"]) < 0
        else "El efecto es tan chico que no se distingue de cero."
    )
    step = f"moler {number(100 * finer)} % más fino"
    return (
        f"En bruto, {step} se asocia a {_points(float(raw['effect']))} puntos de recuperación "
        f"({_range(raw)}). Comparando solo horas de la misma semana, con igual ley, tonelaje y "
        f"sólidos, son {_points(float(main['effect']))} ({_range(main)}). "
        + (
            "**El signo se da vuelta**: las épocas en que la planta recuperaba más son también las "
            "de molienda más gruesa, y la lectura en bruto le atribuye esa diferencia al tamaño. "
            if flips
            else "El signo se mantiene. "
        )
        + verdict
    )


def tradeoff_note(row: pd.Series) -> str:
    """Conclusión operacional: depende de si el molino tiene potencia disponible.

    Args:
        row: fila de `grinding_tradeoff`.

    Returns:
        Un párrafo.
    """
    gold = 100 * float(row["gold_change"])
    grade = float(row["breakeven_au"])
    if np.isfinite(grade):
        spare = f"el oro adicional paga la energía desde una ley de {number(grade, 1)} g/t"
    else:
        spare = "no hay oro adicional que pague la energía"
    return (
        f"Pasar de {number(float(row['size']))} a {number(float(row['new_size']))} µm pide "
        f"{number(float(row['extra_kwh_t']), 1)} kWh/t más. **Si el molino ya usa toda su "
        f"potencia**, el tonelaje cambia {number(100 * float(row['throughput_change']), 1)} % y el "
        f"oro recuperado por hora, {number(gold, 1)} %: "
        + ("conviene moler más fino." if gold > 0 else "no conviene.")
        + f" **Si le sobra potencia**, {spare}."
    )


def build_grinding_report(result: GrindingResult, config: GrindingConfig) -> str:
    """Texto de `reports/molienda.md` (puro y determinista, sin fecha de ejecución).

    Args:
        result: tablas gold.
        config: `configs/grinding.yaml`.

    Returns:
        Markdown del reporte.
    """
    now = result.effects[result.effects["lag_h"] == 0]
    main = result.effects[result.effects["spec"] == MAIN]
    row = result.tradeoff.iloc[0]
    raw, same = (result.bins[result.bins["reading"] == name] for name in ("raw", MAIN))
    coverage = number(100 * config.effect.coverage)
    header = ["Horas", "Cambio (puntos de %)", f"Intervalo {coverage} %"]
    bond = config.bond
    parts = [
        "# Molienda: ¿conviene moler más fino?",
        f"> {DISCLAIMER}.",
        f"{ORIGIN} Fuente: {config.source.citation}.",
        f"Se usan {number(int(now['n'].iloc[0]))} horas de {number(int(now['weeks'].iloc[0]))} "
        "semanas con la planta en marcha.",
        "## Tamaño de partícula y recuperación",
        effect_note(result.effects, config.effect.finer),
        markdown_table(
            ["Comparación", *header],
            [
                [SPEC_LABELS[r["spec"]], number(r["n"]), _points(r["effect"]), _range(pd.Series(r))]
                for r in now.to_dict("records")
            ],
        ),
        "La lectura en bruto, por grupos de tamaño:",
        markdown_table(
            ["Grupo", "Tamaño (µm)", "Recuperación (%)", "Tonelaje (t/h)"],
            [
                [
                    str(r["group"]),
                    number(r["size"], 1),
                    number(r["recovery"], 1),
                    number(r["throughput"]),
                ]
                for r in raw.to_dict("records")
            ],
        ),
        "Las mismas horas, comparadas dentro de su semana y con igual ley, tonelaje y sólidos:",
        markdown_table(
            ["Grupo", "Tamaño (µm)", "Recuperación (%)"],
            [
                [str(r["group"]), number(r["size"], 1), number(r["recovery"], 1)]
                for r in same.to_dict("records")
            ],
        ),
        "## Lo que cuesta",
        f"Dentro de la misma semana, subir 10 % el tonelaje engrosa el producto "
        f"{number(10 * float(row['elasticity']), 1)} % "
        f"({number(10 * float(row['elasticity_low']), 1)} a "
        f"{number(10 * float(row['elasticity_high']), 1)} %).",
        tradeoff_note(row),
        "## ¿Y si la recuperación responde más tarde?",
        markdown_table(
            ["Desfase (h)", *header],
            [
                [str(r["lag_h"]), number(r["n"]), _points(r["effect"]), _range(pd.Series(r))]
                for r in main.to_dict("records")
            ],
        ),
        "## Límites",
        "- Son datos de operación, no un experimento: pudo cambiar algo más en la misma semana. "
        "Confirmarlo pide una prueba en planta, alternando períodos con molienda fina y gruesa.\n"
        "- La fuente no da unidades ni dice si el tamaño es el P80 `[SUPUESTO: lo es, en µm]`.\n"
        f"- Bond usa Wi = {number(bond.work_index)} kWh/t, F80 = {number(bond.feed_um)} µm y "
        f"{number(bond.energy_usd_kwh, 2)} USD/kWh `[SUPUESTO]`. Bajo unos 70 µm subestima la "
        "energía, así que moler más fino cuesta algo más que lo indicado.\n"
        "- Una sola planta. El efecto depende de la liberación del oro en cada mena.",
    ]
    return "\n\n".join(parts) + "\n"


def write_grinding(root: Path) -> GrindingResult:
    """Lee el archivo registrado y escribe las tablas gold y el reporte (sin red).

    Args:
        root: raíz del repositorio.

    Returns:
        Tablas gold.

    Raises:
        FileNotFoundError: si falta el archivo.
        ValueError: si no calza con su SHA-256 o no se puede leer.
    """
    configs = root / "configs"
    project = load_project_config(configs / "project.yaml")
    config = load_grinding_config(configs / "grinding.yaml")
    name = config.source.name
    source = require_external(project.paths.resolve("external", root), [name])[name]
    result = build_grinding(read_circuit(source), config, project.seed)
    gold, reports = (project.paths.resolve(layer, root) for layer in ("gold", "reports"))
    for table, frame in zip(TABLES, result_frames(result), strict=True):
        write_parquet_atomic(frame, gold / f"{table}.parquet")
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_grinding_report(result, config), encoding="utf-8", newline="\n"
    )
    return result


def main(argv: Sequence[str] | None = None, fetch: Callable[[str], bytes] = http_get) -> int:
    """Punto de entrada: `download` (usa la red) o `build` (tablas y reporte).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.
        fetch: función URL → bytes (inyectable en los tests).

    Returns:
        Código de salida: 0 si terminó; 1 si falla la descarga o falta el archivo.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.grinding.grinding_io",
        description="Molienda → data/03_gold/grinding_* y reports/molienda.md.",
    )
    parser.add_argument("command", choices=("download", "build"))
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    configs = root / "configs"
    try:
        if args.command == "download":
            source = load_grinding_config(configs / "grinding.yaml").source
            paths = load_project_config(configs / "project.yaml").paths
            entry = download_sources([source], paths.resolve("external", root), fetch)[source.name]
            print(f"{source.name}: registrado ({entry['downloaded']})")
            return 0
        result = write_grinding(root)
    except (OSError, HTTPException, ValueError) as exc:
        hint = "" if args.command == "download" else ". Descarga los datos con `make grinding`"
        print(f"error: {exc}{hint}", file=sys.stderr)
        return 1
    hours = int(result.effects["n"].iloc[0])
    print(f"molienda: {hours} horas; reporte en reports/{REPORT_NAME}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
