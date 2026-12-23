"""Ingesta de precios de metales: descarga segura, tablas gold y `reports/precios.md` (tarea 6.4).

Dos pasos separados (ADR-031):

1. `refresh_prices` usa la red. Busca en la página de cada fuente la dirección vigente de su
   planilla, la valida y solo entonces la registra en `data/external/` en lugar de la anterior.
2. `write_prices` no usa la red. Lee las planillas verificadas con su SHA-256 y escribe las tablas.

El precio base del proyecto (`configs/economics.yaml`) nunca se cambia aquí: `price_status` avisa.
"""

import argparse
import hashlib
import html
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from http.client import HTTPException
from io import BytesIO
from pathlib import Path
from typing import IO, Final, Literal

import numpy as np
import pandas as pd

from minetwin.config import (
    EconomicsConfig,
    PricesConfig,
    PriceSource,
    find_project_root,
    load_economics_config,
    load_prices_config,
    load_project_config,
)
from minetwin.economics.pit_io import fmt, markdown_table
from minetwin.economics.prices import (
    crosscheck_prices,
    crosscheck_summary,
    months_behind,
    price_summary,
    read_cochilco,
    read_pink_sheet,
    series_changes,
)
from minetwin.geomet.geomet_io import DISCLAIMER
from minetwin.io.external import (
    http_get,
    read_registry,
    require_external,
    write_atomic,
    write_registry,
)
from minetwin.io.parquet import write_parquet_atomic
from minetwin.schemas.gold import GOLD_PRICE_MONTHLY

PRICES_TABLE: Final = "gold_price_monthly"
SUMMARY_TABLE: Final = "price_summary"
CROSSCHECK_TABLE: Final = "price_crosscheck"
SOURCES_TABLE: Final = "price_sources"
TABLES: Final = (PRICES_TABLE, SUMMARY_TABLE, CROSSCHECK_TABLE, SOURCES_TABLE)
REPORT_NAME: Final = "precios.md"
METAL_NAMES: Final = {"gold": "Oro", "silver": "Plata"}
_NETWORK_ERRORS: Final = (OSError, HTTPException)

Fetch = Callable[[str], bytes]


class PriceSourceError(RuntimeError):
    """Una fuente de precios no se pudo actualizar y no hay una copia que la reemplace."""


@dataclass(frozen=True)
class SourceUpdate:
    """Resultado de actualizar una fuente.

    Attributes:
        name: nombre de la fuente.
        status: `updated` (archivo nuevo), `unchanged` (el mismo) o `failed` (se conserva la copia).
        last_month: último mes con precio de la copia vigente.
        new_months: meses que la copia anterior no tenía.
        revised_months: meses ya publicados cuyo precio cambió.
        error: motivo, si falló.
    """

    name: str
    status: Literal["updated", "unchanged", "failed"]
    last_month: pd.Timestamp
    new_months: int = 0
    revised_months: int = 0
    error: str = ""


@dataclass(frozen=True)
class PriceResult:
    """Tablas gold de precios.

    Attributes:
        prices: `gold_price_monthly` (USD/oz troy nominal).
        summary: `minetwin.economics.prices.PRICE_SUMMARY_COLUMNS`.
        crosscheck: `minetwin.economics.prices.CROSSCHECK_COLUMNS`.
        sources: `name`, `role`, `citation`, `url`, `sha256`, `downloaded`, `checked`, `last_month`.
    """

    prices: pd.DataFrame
    summary: pd.DataFrame
    crosscheck: pd.DataFrame
    sources: pd.DataFrame


@dataclass(frozen=True)
class PriceStatus:
    """Avisos sobre los precios.

    Attributes:
        months_behind: meses entre el último precio del oro y el mes en curso.
        up_to_date: el atraso es el normal de la fuente.
        max_difference: mayor diferencia relativa con la segunda fuente (fracción; NaN si no hay
            meses comunes).
        crosscheck_ok: esa diferencia está bajo la tolerancia en todos los metales.
        base_gap: precio base / promedio de referencia − 1 (fracción).
        base_ok: el precio base sigue cerca del promedio con que se fijó.
    """

    months_behind: int
    up_to_date: bool
    max_difference: float
    crosscheck_ok: bool
    base_gap: float
    base_ok: bool


def find_link(page: str, pattern: str) -> str:
    """Primera dirección de una página HTML que calza con un patrón.

    Args:
        page: HTML de la página.
        pattern: expresión regular de la dirección.

    Returns:
        Dirección, con las entidades HTML resueltas.

    Raises:
        ValueError: si ninguna calza.
    """
    match = re.search(pattern, html.unescape(page))
    if match is None:
        raise ValueError("la página no tiene el enlace esperado: puede haber cambiado")
    return match.group(0)


def _read_series(source: PriceSource, config: PricesConfig, file: Path | IO[bytes]) -> pd.DataFrame:
    """Serie de una planilla, con el mes como índice; falla si no sirve para las tablas gold."""
    primary = source == config.primary
    try:
        series = (read_pink_sheet if primary else read_cochilco)(file).set_index("month")
    except Exception as exc:  # una planilla ajena puede romper el lector de muchas formas
        raise ValueError(f"no se pudo leer la planilla ({exc})") from exc
    if not series.index.is_unique:
        raise ValueError("la planilla trae meses repetidos")
    known = series.notna()
    valid = (series > 0) & np.isfinite(series)
    if series.empty or not known.any().all() or not (valid | ~known).all(axis=None):
        raise ValueError("la planilla no trae precios válidos")
    if primary:
        price_summary(series.reset_index(), config.windows_years)
    return series


def _last_month(series: pd.DataFrame) -> pd.Timestamp:
    """Último mes con precio en todas las columnas."""
    last: pd.Timestamp = series.dropna().index.max()
    return last


def _registered(source: PriceSource, config: PricesConfig, dest: Path) -> pd.DataFrame | None:
    """Serie de la copia registrada, o `None` si no existe o está dañada."""
    try:
        path = require_external(dest, [source.name])[source.name]
        return _read_series(source, config, path)
    except (FileNotFoundError, ValueError):
        return None


def _check_continuity(old: pd.DataFrame, new: pd.DataFrame) -> None:
    """Falla si la planilla nueva termina antes que la registrada o pierde precios de ella."""
    last, before = _last_month(new), _last_month(old)
    if last < before:
        raise ValueError(
            f"la planilla nueva termina en {last:%Y-%m}, antes que la registrada ({before:%Y-%m})"
        )
    lost = int((old.notna() & new.reindex(old.index).isna()).any(axis=1).sum())
    if lost:
        raise ValueError(
            f"la planilla nueva pierde {lost} {'mes' if lost == 1 else 'meses'} con precio de la "
            "registrada"
        )


def _refresh(
    source: PriceSource,
    config: PricesConfig,
    dest: Path,
    fetch: Fetch,
    today: date,
    old: pd.DataFrame | None,
) -> SourceUpdate:
    """Descarga y valida una planilla; el registro cambia al final, cuando ya no puede fallar.

    El nombre del archivo lleva parte de su SHA-256: una descarga interrumpida no toca la copia
    vigente, y las versiones anteriores quedan para rehacer un reporte viejo.
    """
    url = find_link(fetch(source.page).decode("utf-8", errors="replace"), source.link_pattern)
    data = fetch(url)
    new = _read_series(source, config, BytesIO(data))
    added, revised = len(new), 0
    if old is not None:
        _check_continuity(old, new)
        added, revised = series_changes(old, new)
    try:
        registry = read_registry(dest)
    except FileNotFoundError:
        registry = {}
    digest = hashlib.sha256(data).hexdigest()
    entry = {"url": url, "sha256": digest, "checked": today.isoformat()}
    before = registry.get(source.name)
    same = old is not None and before is not None and before["sha256"] == digest
    if same and before is not None:
        entry |= {"filename": before["filename"], "downloaded": before["downloaded"]}
    else:
        name = Path(source.filename)
        filename = f"{name.stem}-{digest[:12]}{name.suffix}"
        entry |= {"filename": filename, "downloaded": today.isoformat()}
        write_atomic(dest / filename, data)
    write_registry(dest, {**registry, source.name: entry})
    status: Literal["updated", "unchanged"] = "unchanged" if same else "updated"
    return SourceUpdate(source.name, status, _last_month(new), added, revised)


def refresh_prices(
    config: PricesConfig, dest: Path, fetch: Fetch = http_get, today: date | None = None
) -> tuple[SourceUpdate, ...]:
    """Actualiza las planillas de precios de `data/external/` (usa la red).

    Una planilla que no se puede leer, trae meses repetidos o pierde precios ya registrados no
    reemplaza a la vigente. Si falla una fuente de contraste con
    copia registrada, se conserva la copia; si falla la principal, es un error.

    Args:
        config: parámetros de `configs/prices.yaml`.
        dest: directorio `data/external/` (se crea si falta).
        fetch: función URL → bytes (inyectable en los tests).
        today: fecha a registrar; `None` usa la actual.

    Returns:
        Resultado por fuente, la principal primero.

    Raises:
        PriceSourceError: si falla la fuente principal, o una de contraste sin copia registrada.
    """
    dest.mkdir(parents=True, exist_ok=True)
    updates = []
    for source in config.sources:
        old = _registered(source, config, dest)
        try:
            update = _refresh(source, config, dest, fetch, today or date.today(), old)
        except (*_NETWORK_ERRORS, ValueError) as exc:
            if source == config.primary or old is None:
                raise PriceSourceError(f"{source.name}: {exc}") from exc
            update = SourceUpdate(source.name, "failed", _last_month(old), error=str(exc))
        updates.append(update)
    return tuple(updates)


def read_prices(config: PricesConfig, external: Path) -> PriceResult:
    """Arma las tablas de precios desde las planillas registradas (sin red).

    Args:
        config: parámetros de `configs/prices.yaml`.
        external: directorio `data/external/`.

    Returns:
        Tablas gold de precios.

    Raises:
        FileNotFoundError: si falta una planilla.
        ValueError: si una planilla no calza con su SHA-256 o no se puede leer.
    """
    files = require_external(external, [s.name for s in config.sources])
    registry = read_registry(external)
    series = {s.name: _read_series(s, config, files[s.name]) for s in config.sources}
    prices = GOLD_PRICE_MONTHLY.validate(series[config.primary.name].reset_index())
    references: dict[str, pd.DataFrame] = {
        m: series[s.name].reset_index() for m, s in config.crosscheck.items()
    }
    sources = pd.DataFrame(
        [
            {
                "name": s.name,
                "role": "principal" if s == config.primary else "contraste",
                "citation": s.citation,
                "url": entry["url"],
                "sha256": entry["sha256"],
                "downloaded": entry["downloaded"],
                "checked": entry.get("checked", entry["downloaded"]),
                "last_month": _last_month(series[s.name]),
            }
            for s in config.sources
            for entry in [registry[s.name]]
        ]
    )
    return PriceResult(
        prices=prices,
        summary=price_summary(prices, config.windows_years),
        crosscheck=crosscheck_prices(prices, references),
        sources=sources,
    )


def result_frames(result: PriceResult) -> tuple[pd.DataFrame, ...]:
    """Tablas del resultado, en el orden de `TABLES`."""
    return result.prices, result.summary, result.crosscheck, result.sources


def gold_statistic(summary: pd.DataFrame, statistic: str) -> float:
    """Un valor del oro en `price_summary`.

    Args:
        summary: tabla `price_summary`.
        statistic: `last` o `mean_<n>y`.

    Returns:
        Precio (USD/oz troy nominal).
    """
    row = summary[(summary["metal"] == "gold") & (summary["statistic"] == statistic)]
    return float(row["value_usd_oz"].iloc[0])


def price_status(
    result: PriceResult, config: PricesConfig, base_price_usd_oz: float, today: date
) -> PriceStatus:
    """Avisos: serie al día, contraste entre fuentes y precio base.

    Args:
        result: tablas de precios.
        config: parámetros de `configs/prices.yaml`.
        base_price_usd_oz: precio base del proyecto (USD/oz troy).
        today: fecha actual.

    Returns:
        Medidas y si cada una está dentro de lo esperado.
    """
    summary = result.summary
    last = summary[(summary["metal"] == "gold") & (summary["statistic"] == "last")]["end"].iloc[0]
    behind = months_behind(pd.Timestamp(last), today)
    gaps = crosscheck_summary(result.crosscheck, config.crosscheck_window_years)
    largest = float(gaps["max_difference"].max())
    reference = gold_statistic(summary, f"mean_{config.base_price.reference_years}y")
    base_gap = base_price_usd_oz / reference - 1
    return PriceStatus(
        months_behind=behind,
        up_to_date=behind <= config.max_months_behind,
        max_difference=largest,
        crosscheck_ok=set(gaps["metal"]) == set(config.crosscheck)
        and largest <= config.crosscheck_tolerance,
        base_gap=base_gap,
        base_ok=abs(base_gap) <= config.base_price.tolerance,
    )


def statistic_label(statistic: str) -> str:
    """Rótulo de un estadístico de `price_summary`, p. ej. `Promedio de 5 años`."""
    if statistic == "last":
        return "Último mes"
    years = int(statistic.removeprefix("mean_").removesuffix("y"))
    return "Promedio de 1 año" if years == 1 else f"Promedio de {years} años"


def market_position(last_usd_oz: float, economics: EconomicsConfig) -> str:
    """Dónde queda el último precio frente a los casos que ya calcula el proyecto.

    Args:
        last_usd_oz: último precio del oro (USD/oz troy).
        economics: `configs/economics.yaml` (precio base y sensibilidad).

    Returns:
        Frase que completa "El último precio está …".
    """
    cases = (*economics.sensitivity.price_usd_oz, economics.revenue.price_usd_oz)
    low, high = min(cases), max(cases)
    if last_usd_oz > high:
        return f"sobre el caso más alto de la sensibilidad ({fmt(high)} USD/oz)"
    if last_usd_oz < low:
        return f"bajo el caso más bajo de la sensibilidad ({fmt(low)} USD/oz)"
    return f"dentro del rango de la sensibilidad ({fmt(low)} a {fmt(high)} USD/oz)"


def build_price_report(
    result: PriceResult, config: PricesConfig, economics: EconomicsConfig
) -> str:
    """Texto de `reports/precios.md` (puro y determinista, sin fecha de ejecución).

    Args:
        result: tablas de precios.
        config: parámetros de `configs/prices.yaml`.
        economics: parámetros de `configs/economics.yaml`.

    Returns:
        Markdown del reporte.
    """
    base = economics.revenue.price_usd_oz
    years = config.base_price.reference_years
    mean, last = (gold_statistic(result.summary, s) for s in (f"mean_{years}y", "last"))
    gap = base / mean - 1
    verdict = (
        "Está dentro de la tolerancia"
        if abs(gap) <= config.base_price.tolerance
        else "Está fuera de la tolerancia, así que conviene revisarlo"
    )
    gaps = crosscheck_summary(result.crosscheck, config.crosscheck_window_years)
    oldest = result.crosscheck.assign(gap=result.crosscheck["relative_difference"].abs())
    oldest = oldest[oldest["gap"] > config.crosscheck_tolerance].sort_values("gap", ascending=False)
    sources = markdown_table(
        ["Fuente", "Uso", "Último mes", "Descarga", "Revisada", "SHA-256"],
        [
            [
                f"[{r['citation']}]({r['url']})",
                str(r["role"]),
                f"{r['last_month']:%Y-%m}",
                str(r["downloaded"]),
                str(r["checked"]),
                f"`{str(r['sha256'])[:12]}`",
            ]
            for r in result.sources.to_dict("records")
        ],
    )
    statistics = markdown_table(
        ["Metal y período", "USD/oz", "Desde", "Hasta"],
        [
            [
                f"{METAL_NAMES[str(r['metal'])]}, {statistic_label(str(r['statistic'])).lower()}",
                fmt(float(r["value_usd_oz"]), 0 if r["metal"] == "gold" else 1),
                f"{r['start']:%Y-%m}",
                f"{r['end']:%Y-%m}",
            ]
            for r in result.summary.to_dict("records")
        ],
    )
    crosscheck = markdown_table(
        ["Metal", "Meses", "Período", "Diferencia media (%)", "Máxima (%)", "Mes de la máxima"],
        [
            [
                METAL_NAMES[str(r["metal"])],
                str(r["months"]),
                f"{r['start']:%Y-%m} a {r['end']:%Y-%m}",
                fmt(100 * float(r["mean_difference"]), 2),
                fmt(100 * float(r["max_difference"]), 2),
                f"{r['max_month']:%Y-%m}",
            ]
            for r in gaps.to_dict("records")
        ],
    )
    outliers = (
        "En toda la serie común, ningún mes supera la tolerancia."
        if oldest.empty
        else "En toda la serie común, estos meses superan la tolerancia: "
        + ", ".join(
            f"{METAL_NAMES[str(r['metal'])].lower()} {r['month']:%Y-%m} "
            f"({100 * float(r['relative_difference']):+.1f} %)"
            for r in oldest.head(8).to_dict("records")
        )
        + (f" y {len(oldest) - 8} más." if len(oldest) > 8 else ".")
    )
    return (
        "\n\n".join(
            [
                "# Precios de metales (tarea 6.4)",
                f"> {DISCLAIMER}.",
                "## 1. Fuentes",
                sources,
                "## 2. Precio actual y promedios",
                "USD por onza troy, nominales: no descuentan la inflación.",
                statistics,
                "## 3. Precio base del proyecto",
                f"El proyecto usa {fmt(base)} USD/oz `[SUPUESTO, configs/economics.yaml]`: "
                f"{100 * gap:+.1f} % respecto del promedio de {years} años ({fmt(mean)}). "
                f"{verdict} (±{100 * config.base_price.tolerance:g} %).",
                f"El último precio, {fmt(last)} USD/oz, está {market_position(last, economics)}.",
                "La ingesta no cambia el precio base ni recalcula el plan: eso se decide aparte.",
                "## 4. Contraste con Cochilco",
                f"Últimos {config.crosscheck_window_years} años comunes; tolerancia "
                f"±{100 * config.crosscheck_tolerance:g} %.",
                crosscheck,
                outliers,
                "## 5. Qué no dice este contraste",
                "- Hasta mayo de 2025 las dos fuentes usan la fijación de Londres: la de la tarde, "
                "el Banco Mundial, y la de la mañana, Cochilco. El contraste detecta errores de "
                "copia, de unidades o de lectura, no un error de origen.\n"
                "- Desde junio de 2025 el Banco Mundial publica el precio spot del oro. Ese cambio "
                "y todo lo posterior al último mes de Cochilco no tienen contraste.\n"
                "- Son promedios mensuales: no muestran la variación dentro del mes.",
            ]
        )
        + "\n"
    )


def write_prices(root: Path) -> PriceResult:
    """Lee las planillas registradas y escribe las tablas gold y el reporte (sin red).

    Args:
        root: raíz del repositorio.

    Returns:
        Tablas gold de precios.

    Raises:
        FileNotFoundError: si falta una planilla.
        ValueError: si una planilla no calza con su SHA-256 o no se puede leer.
    """
    configs = root / "configs"
    paths = load_project_config(configs / "project.yaml").paths
    config = load_prices_config(configs / "prices.yaml")
    economics = load_economics_config(configs / "economics.yaml")
    result = read_prices(config, paths.resolve("external", root))
    for name, frame in zip(TABLES, result_frames(result), strict=True):
        write_parquet_atomic(frame, paths.resolve("gold", root) / f"{name}.parquet")
    reports = paths.resolve("reports", root)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_price_report(result, config, economics), encoding="utf-8", newline="\n"
    )
    return result


def _download(root: Path, fetch: Fetch) -> int:
    dest = load_project_config(root / "configs" / "project.yaml").paths.resolve("external", root)
    try:
        updates = refresh_prices(load_prices_config(root / "configs" / "prices.yaml"), dest, fetch)
    except PriceSourceError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for update in updates:
        if update.status == "failed":
            print(f"aviso: {update.name} no se actualizó ({update.error})", file=sys.stderr)
        else:
            state = "sin cambios" if update.status == "unchanged" else "actualizada"
            print(
                f"{update.name}: {state}, hasta {update.last_month:%Y-%m} "
                f"({update.new_months} meses nuevos, {update.revised_months} corregidos)"
            )
    return 0


def _build(root: Path) -> int:
    try:
        result = write_prices(root)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}. Descarga los precios con `make prices`", file=sys.stderr)
        return 1
    gold = result.summary[result.summary["metal"] == "gold"].iloc[0]
    print(
        f"oro: {fmt(float(gold['value_usd_oz']))} USD/oz en {gold['end']:%Y-%m}; "
        f"reporte en reports/{REPORT_NAME}"
    )
    return 0


def main(argv: Sequence[str] | None = None, fetch: Fetch = http_get) -> int:
    """Punto de entrada: `download` (usa la red) o `build` (tablas y reporte).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.
        fetch: función URL → bytes (inyectable en los tests).

    Returns:
        Código de salida: 0 si terminó; 1 si falla la fuente principal o falta una planilla.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.economics.prices_io",
        description="Precios de metales → data/03_gold y reports/precios.md.",
    )
    parser.add_argument("command", choices=("download", "build"))
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    return _download(root, fetch) if args.command == "download" else _build(root)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
