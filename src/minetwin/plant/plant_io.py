"""Módulo de planta: descarga, tablas gold y `reports/planta.md` (tarea 10.1, ADR-041).

Entrada: el registro público de una planta de flotación de **hierro**, que no tiene relación con el
proyecto aurífero. Salidas: gold `plant_hours`, `plant_metrics`, `plant_gain`, `plant_monthly` y
`plant_drift`. `download` usa la red; `build`, no.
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
    PlantConfig,
    find_project_root,
    load_plant_config,
    load_project_config,
)
from minetwin.economics.pit_io import markdown_table
from minetwin.io.external import download_sources, http_get, require_external
from minetwin.io.parquet import write_parquet_atomic
from minetwin.plant.drift import drift_table
from minetwin.plant.flotation import SENSORS, hourly_table, read_flotation
from minetwin.plant.soft_sensor import (
    COVERAGE,
    LEAKS,
    MAIN,
    MODELS,
    SoftSensor,
    error_metrics,
    run_soft_sensor,
)

HOURS_TABLE: Final = "plant_hours"
METRICS_TABLE: Final = "plant_metrics"
GAIN_TABLE: Final = "plant_gain"
MONTHLY_TABLE: Final = "plant_monthly"
DRIFT_TABLE: Final = "plant_drift"
TABLES: Final = (HOURS_TABLE, METRICS_TABLE, GAIN_TABLE, MONTHLY_TABLE, DRIFT_TABLE)
REPORT_NAME: Final = "planta.md"
DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"
ORIGIN: Final = (
    "Datos públicos de una planta de flotación de hierro. No tienen relación con el proyecto "
    "aurífero: el módulo muestra el método."
)
OK, FROZEN, INTERPOLATED, MISSING = "ok", "frozen", "interpolated", "missing"
STATUS_LABELS: Final = {
    OK: "Ensayo válido",
    FROZEN: "Laboratorio parado",
    INTERPOLATED: "Valor interpolado",
    MISSING: "Sin registro",
}
LEVELS: Final = 5
"""Grupos de igual tamaño, por predicción, en que se revisa la cobertura."""
MONTHLY_COLUMNS: Final = ("month", "n", "silica", "rmse", "rmse_last", "coverage")
SENSOR_LABELS: Final = {
    "starch": "Almidón",
    "amine": "Amina",
    "pulp_flow": "Caudal de pulpa",
    "pulp_ph": "pH de la pulpa",
    "pulp_density": "Densidad de la pulpa",
    **{f"air_{k}": f"Aire, columna {k}" for k in range(1, 8)},
    **{f"level_{k}": f"Nivel, columna {k}" for k in range(1, 8)},
}


@dataclass(frozen=True)
class PlantResult:
    """Tablas gold de la planta.

    Attributes:
        hours: una fila por hora de prueba: `hour`, `silica` (%), `status` (`STATUS_LABELS`), la
            predicción de cada modelo, `p10` y `p90` (%), y la media de cada sensor.
        metrics: `minetwin.plant.soft_sensor.METRIC_COLUMNS`.
        gain: `minetwin.plant.soft_sensor.GAIN_COLUMNS`.
        monthly: `MONTHLY_COLUMNS`: error del modelo principal y de repetir el último ensayo (%).
        drift: `minetwin.plant.drift.DRIFT_COLUMNS`.
    """

    hours: pd.DataFrame
    metrics: pd.DataFrame
    gain: pd.DataFrame
    monthly: pd.DataFrame
    drift: pd.DataFrame


def result_frames(result: PlantResult) -> tuple[pd.DataFrame, ...]:
    """Tablas en el orden de `TABLES`."""
    return result.hours, result.metrics, result.gain, result.monthly, result.drift


def hours_table(hourly: pd.DataFrame, sensor: SoftSensor) -> pd.DataFrame:
    """Horas de prueba con su ensayo, su estado y lo que predijo cada modelo.

    Args:
        hourly: salida de `hourly_table`.
        sensor: salida de `run_soft_sensor`.

    Returns:
        Tabla `plant_hours`.
    """
    part = hourly.loc[sensor.predictions.index]
    status = np.select(
        [part["silica"].isna(), part["interpolated"], part["frozen"]],
        [MISSING, INTERPOLATED, FROZEN],
        OK,
    )
    head = pd.DataFrame({"silica": part["silica"], "status": status}, index=part.index)
    joined = head.join(sensor.predictions.drop(columns="sensors")).join(part[list(SENSORS)])
    return joined.rename_axis("hour").reset_index()


def monthly_table(hours: pd.DataFrame) -> pd.DataFrame:
    """Error de cada mes, solo con ensayos válidos.

    Args:
        hours: tabla `plant_hours`.

    Returns:
        `MONTHLY_COLUMNS`; `coverage` es la parte de los ensayos dentro de P10–P90.
    """
    valid = hours[hours["status"] == OK]
    rows = []
    for month, part in valid.groupby(valid["hour"].dt.to_period("M").dt.start_time):
        real = part["silica"].to_numpy(dtype=np.float64)
        own, last = (
            error_metrics(real, part[name].to_numpy(dtype=np.float64))["rmse"]
            for name in (MAIN, "last")
        )
        inside = part["silica"].between(part["p10"], part["p90"]).mean()
        rows.append((month, len(part), real.mean(), own, last, inside))
    return pd.DataFrame(rows, columns=list(MONTHLY_COLUMNS))


def build_plant(raw: pd.DataFrame, config: PlantConfig, seed: int) -> PlantResult:
    """Todas las tablas del módulo (determinista).

    Args:
        raw: salida de `read_flotation`.
        config: `configs/plant.yaml`.
        seed: semilla.

    Returns:
        Tablas gold.
    """
    hourly = hourly_table(raw, pd.Timestamp(config.start), config.frozen_hours)
    sensor = run_soft_sensor(hourly, config, seed)
    hours = hours_table(hourly, sensor)
    drift = drift_table(hourly, SENSORS, sensor.reference_end, config.drift.bins)
    return PlantResult(hours, sensor.metrics, sensor.gain, monthly_table(hours), drift)


def metric(metrics: pd.DataFrame, delay_h: int, model: str, name: str) -> float:
    """Una métrica de `plant_metrics`.

    Args:
        metrics: tabla `plant_metrics`.
        delay_h: atraso del laboratorio (h).
        model: clave de `MODELS` o `LEAKS`.
        name: columna.

    Returns:
        Su valor.
    """
    row = metrics[(metrics["delay_h"] == delay_h) & (metrics["model"] == model)]
    return float(row[name].iloc[0])


def gain_row(gain: pd.DataFrame, delay_h: int, model: str) -> pd.Series:
    """Fila de `plant_gain` de un modelo con un atraso (h)."""
    row: pd.Series = gain[(gain["delay_h"] == delay_h) & (gain["model"] == model)].iloc[0]
    return row


def number(value: float, digits: int = 0) -> str:
    """Número con espacio de miles y signo menos tipográfico; "—" si no hay dato."""
    if not np.isfinite(value):
        return "—"
    text = f"{value:,.{digits}f}".replace(",", " ")
    return text.replace("-", "−") if float(text.replace(" ", "")) else text.lstrip("-")


def _signed(ratio: float) -> str:
    """Cambio en % de una razón, siempre con su signo."""
    text = number(100 * (ratio - 1))
    return text if text in ("0", "—") or text.startswith("−") else f"+{text}"


def _change(row: pd.Series) -> str:
    """Cambio del error cuadrático y su rango, en %."""
    low, high = (_signed(float(row[c])) for c in ("ratio_low", "ratio_high"))
    return f"{_signed(float(row['mse_ratio']))} % (P5–P95: {low} a {high} %)"


def lab_note(gain: pd.DataFrame, delay_h: int) -> str:
    """Qué gana el modelo principal sobre repetir el último ensayo."""
    row = gain_row(gain, delay_h, MAIN)
    better = float(row["ratio_high"]) < 1
    verdict = (
        "Sí le gana a repetir el último ensayo"
        if better
        else "No se distingue de repetir el último ensayo"
    )
    return f"{verdict}: su error cuadrático cambia {_change(row)}."


def sensors_note(gain: pd.DataFrame, delay_h: int) -> str:
    """Qué agregan los sensores cuando ya se conocen los ensayos anteriores."""
    rows = [gain_row(gain, delay_h, name) for name in ("lab_sensors", "trees_lab_sensors")]
    helps = [float(row["ratio_high"]) < 1 for row in rows]
    verdict = (
        "Los sensores mejoran la predicción"
        if all(helps)
        else "Los sensores mejoran solo uno de los dos tipos de modelo"
        if any(helps)
        else "Los sensores no mejoran la predicción"
    )
    return (
        f"{verdict} cuando ya se conocen los ensayos anteriores: al sumarlos, el error cuadrático "
        f"cambia {_change(rows[0])} en el modelo lineal y {_change(rows[1])} en los árboles."
    )


def leak_note(metrics: pd.DataFrame, delay_h: int) -> str:
    """Cuánto inflan el resultado las dos trampas habituales con este dataset."""

    def r2(model: str) -> str:
        return number(metric(metrics, delay_h, model, "r2"), 2)

    return (
        f"Usar el hierro del mismo ensayo lleva el R² de los árboles de {r2('trees_lab_sensors')} "
        f"a {r2('iron')}, incluso validando hacia adelante; pero ese dato llega junto con la "
        f"sílice que se quiere adelantar. Mezclar las horas al azar, con cada hora de prueba entre "
        f"dos ya vistas, lleva el de los sensores solos de {r2('sensors')} a "
        f"{r2('sensors_random')}. Con las dos trampas se llega a {r2('iron_random')}; sin ellas, "
        f"el modelo principal queda en {r2(MAIN)}."
    )


def drift_note(drift: pd.DataFrame, strong: float) -> str:
    """Cuántos sensores cambiaron, comparado con lo que ya variaban en el entrenamiento.

    Args:
        drift: tabla `plant_drift`.
        strong: PSI desde el que el cambio es fuerte.

    Returns:
        El balance del conjunto y los sensores estables en el control que después cambiaron.
    """
    test, control = drift[~drift["control"]], drift[drift["control"]]

    def counts(part: pd.DataFrame) -> str:
        found = (part["psi"] >= strong).groupby(part["month"]).sum()
        low, high = int(found.min()), int(found.max())
        return str(low) if low == high else f"entre {low} y {high}"

    total = drift["sensor"].nunique()
    text = (
        f"En los meses de prueba, {counts(test)} de los {total} sensores difieren con fuerza del "
        f"entrenamiento (PSI de {strong:g} o más)."
    )
    if control.empty:
        return f"{text} No hay meses completos de entrenamiento para saber si eso es normal."
    middle, usual = float(test["psi"].median()), float(control["psi"].median())
    verdict = (
        "En conjunto, el cambio es mayor que esa variación."
        if middle > float(control.groupby("month")["psi"].median().max())
        else "En conjunto, es la variación normal de esta planta."
    )
    before, after = (
        {str(name): float(v) for name, v in part.groupby("sensor")["psi"].max().items()}
        for part in (control, test)
    )
    ordered = sorted(after.items(), key=lambda item: -item[1])
    new = [(name, before[name], value) for name, value in ordered if before[name] < strong <= value]
    if new:
        names = "; ".join(
            f"{SENSOR_LABELS[name].lower()}, de {number(low, 2)} a {number(high, 2)}"
            for name, low, high in new
        )
        verdict += f" Lo nuevo está en los que eran estables y dejaron de serlo: {names}."
    return (
        f"{text} Pero dentro del propio entrenamiento, un mes contra los otros, ya difieren "
        f"{counts(control)} (PSI mediano {number(usual, 2)}, contra {number(middle, 2)} en la "
        f"prueba). {verdict}"
    )


def coverage_note(hours: pd.DataFrame) -> str:
    """Cobertura del rango P10–P90, total y según lo alta que es la predicción."""
    valid = hours[hours["status"] == OK]
    inside = valid["silica"].between(valid["p10"], valid["p90"])
    level = pd.qcut(valid[MAIN].rank(method="first"), LEVELS, labels=False)
    by_level = 100 * inside.groupby(level).mean()
    total, low, high = (
        number(float(v)) for v in (100 * inside.mean(), by_level.iloc[0], by_level.iloc[-1])
    )
    return (
        f"El rango P10–P90 contiene {total} % de los ensayos (se espera {number(100 * COVERAGE)} "
        f"%), pero no es parejo: {low} % en el quinto de las horas con la predicción más baja y "
        f"{high} % en el de la más alta."
    )


def stopped_lab_note(hours: pd.DataFrame) -> str:
    """Cuánto cambia la mejora si se cuentan las horas con el laboratorio parado."""
    known = hours[hours["status"].isin([OK, FROZEN])]
    own, last = (((known[c] - known["silica"]) ** 2).sum() for c in (MAIN, "last"))
    return (
        "Dejar fuera las horas con el laboratorio parado favorece algo al modelo: con ellas, su "
        f"error cuadrático cambia {_signed(float(own / last))} % respecto de repetir el último "
        "ensayo."
    )


def drift_by_month(drift: pd.DataFrame) -> pd.DataFrame:
    """PSI por sensor (filas, del que más cambió al que menos) y mes (columnas con su rótulo)."""
    label = drift["month"].dt.strftime("%m-%Y") + np.where(drift["control"], " (control)", "")
    table = drift.assign(label=label).pivot(index="sensor", columns="label", values="psi")
    table = table[label.unique()]
    order = drift[~drift["control"]].groupby("sensor")["psi"].max().sort_values(ascending=False)
    out: pd.DataFrame = table.loc[order.index]
    return out


def build_plant_report(result: PlantResult, config: PlantConfig) -> str:
    """Texto de `reports/planta.md` (puro y determinista, sin fecha de ejecución).

    Args:
        result: tablas gold.
        config: `configs/plant.yaml`.

    Returns:
        Markdown del reporte.
    """
    delay = config.lab_delay_h
    hours, metrics = result.hours, result.metrics
    counts = hours["status"].value_counts()
    states = ", ".join(
        f"{number(int(counts.get(key, 0)))} con {label.lower()}"
        for key, label in STATUS_LABELS.items()
        if counts.get(key, 0)
    )
    columns = ("bias", "mae", "rmse", "r2")
    model_rows = [
        [label, *(number(metric(metrics, delay, key, c), 2) for c in columns)]
        for key, label in (MODELS | LEAKS).items()
    ]
    delay_rows = [
        [str(d), *(number(metric(metrics, d, m, "r2"), 2) for m in ("last", MAIN, "trees_lab"))]
        for d in config.lab_delays_h
    ]
    month_rows = [
        [
            f"{row['month']:%Y-%m}",
            number(row["n"]),
            *(number(row[c], 2) for c in ("silica", "rmse", "rmse_last")),
            f"{number(100 * row['coverage'])} %",
        ]
        for row in result.monthly.to_dict("records")
    ]
    worst = drift_by_month(result.drift)
    drift_rows = [
        [SENSOR_LABELS[str(name)], *(number(float(v), 2) for v in row)]
        for name, row in zip(worst.index, worst.to_numpy(), strict=True)
    ]
    parts = [
        "# Planta: sensor virtual de sílice",
        f"> {DISCLAIMER}.",
        f"{ORIGIN} Fuente: {config.source.citation}.",
        f"Se predice la sílice del concentrado de la hora que termina, {delay} h antes de que "
        f"llegue su ensayo `[SUPUESTO: la fuente no dice el atraso]`. Se entrena con el pasado y "
        f"se prueba en {config.validation.splits} tramos sucesivos. De {number(len(hours))} horas "
        f"de prueba hay {states}; solo se mide el error en los ensayos válidos.",
        "## Resultado",
        lab_note(result.gain, delay),
        sensors_note(result.gain, delay),
        coverage_note(hours),
        markdown_table(["Modelo", "Sesgo (%)", "MAE (%)", "RMSE (%)", "R²"], model_rows),
        "Las leyes y los errores están en puntos de % de SiO₂. Las tres últimas filas "
        "hacen trampa.",
        "## Por qué circulan resultados mejores",
        leak_note(metrics, delay),
        "## Atraso del laboratorio",
        "R² según las horas que tarda el ensayo:",
        markdown_table(
            ["Atraso (h)", *(MODELS[m] for m in ("last", MAIN, "trees_lab"))], delay_rows
        ),
        "## Mes a mes",
        markdown_table(
            ["Mes", "Ensayos", "Sílice media (%)", "RMSE", "RMSE último ensayo", "En P10–P90"],
            month_rows,
        ),
        "## Cambio del proceso",
        drift_note(result.drift, config.drift.strong),
        markdown_table(["Sensor", *worst.columns], drift_rows),
        "## Límites",
        f"- {stopped_lab_note(hours)}\n"
        "- El modelo principal se eligió después de ver las pruebas, entre los siete comparados.\n"
        "- Una sola planta y unos seis meses; sin búsqueda de hiperparámetros.\n"
        "- La fuente no describe la instrumentación, el muestreo ni el atraso del laboratorio.\n"
        "- Los sensores podrían servir con otro resumen o con el tiempo de residencia de la "
        "pulpa, que la fuente no informa.",
    ]
    return "\n\n".join(parts) + "\n"


def write_plant(root: Path) -> PlantResult:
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
    config = load_plant_config(configs / "plant.yaml")
    name = config.source.name
    source = require_external(project.paths.resolve("external", root), [name])[name]
    result = build_plant(read_flotation(source), config, project.seed)
    gold, reports = (project.paths.resolve(layer, root) for layer in ("gold", "reports"))
    for table, frame in zip(TABLES, result_frames(result), strict=True):
        write_parquet_atomic(frame, gold / f"{table}.parquet")
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_plant_report(result, config), encoding="utf-8", newline="\n"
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
        prog="python -m minetwin.plant.plant_io",
        description="Planta de flotación → data/03_gold/plant_* y reports/planta.md.",
    )
    parser.add_argument("command", choices=("download", "build"))
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    configs = root / "configs"
    try:
        if args.command == "download":
            source = load_plant_config(configs / "plant.yaml").source
            paths = load_project_config(configs / "project.yaml").paths
            entry = download_sources([source], paths.resolve("external", root), fetch)[source.name]
            print(f"{source.name}: registrado ({entry['downloaded']})")
            return 0
        result = write_plant(root)
    except (OSError, HTTPException, ValueError) as exc:
        hint = "" if args.command == "download" else ". Descarga los datos con `make plant`"
        print(f"error: {exc}{hint}", file=sys.stderr)
        return 1
    print(f"planta: {len(result.hours)} horas de prueba; reporte en reports/{REPORT_NAME}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
