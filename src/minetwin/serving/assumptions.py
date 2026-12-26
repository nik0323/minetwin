"""Supuestos económicos con su valor vigente, su rango y su fuente (tarea 9.1, ADR-044)."""

import io
from collections.abc import Mapping
from dataclasses import asdict
from typing import Any

import pandas as pd
from sqlalchemy import Connection

from minetwin.config import CaseLimitsConfig, SourcesConfig
from minetwin.serving.cases import CaseModel
from minetwin.serving.queries import NotFoundError, web_content


def lookup(config: Mapping[str, Any], key: str) -> float:
    """Valor numérico de una clave con puntos.

    Args:
        config: archivo → contenido.
        key: por ejemplo `economics.revenue.price_usd_oz`.

    Returns:
        El valor, en la unidad del archivo.

    Raises:
        KeyError: si la clave no existe o no es un número.
    """
    value: Any = config
    for part in key.split("."):
        if not isinstance(value, Mapping) or part not in value:
            raise KeyError(key)
        value = value[part]
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise KeyError(key)
    return float(value)


def last_price(connection: Connection) -> dict[str, Any] | None:
    """Último precio mensual del oro que está cargado, o `None` si no hay precios.

    Args:
        connection: conexión de lectura.

    Returns:
        `month` (AAAA-MM) y `price_usd_oz`.
    """
    try:
        found = web_content(connection, "prices", "prices")
    except NotFoundError:
        return None
    prices = (
        pd.read_parquet(io.BytesIO(found.content)).dropna(subset="gold_usd_oz").sort_values("month")
    )
    if prices.empty:
        return None
    last = prices.iloc[-1]
    return {
        "month": pd.Timestamp(last["month"]).strftime("%Y-%m"),
        "price_usd_oz": float(last["gold_usd_oz"]),
    }


def assumptions(
    model: CaseModel, sources: SourcesConfig, limits: CaseLimitsConfig
) -> dict[str, Any]:
    """Controles del simulador y supuestos, con los valores con que se calculó el plan vigente.

    Args:
        model: datos y configuración de la carga vigente.
        sources: `configs/sources.yaml`.
        limits: rangos que acepta la API.

    Returns:
        `levers` y `assumptions`, cada uno con su valor; los supuestos llevan su documento.
    """
    config = {
        name: part.model_dump(mode="json")
        for name, part in (
            ("economics", model.economics),
            ("geomet", model.geomet),
            ("mine_plan", model.config),
        )
    }
    base = asdict(model.base)
    levers = []
    for lever in sources.levers:
        low, high = limits.ranges[lever.name]
        value = float(base[lever.name])
        levers.append(
            {
                **lever.model_dump(exclude={"range"}),
                "value": value,
                # El control siempre alcanza el valor vigente.
                "min": min(value, max(low, lever.range[0])),
                "max": max(value, min(high, lever.range[1])),
            }
        )
    rows = []
    for item in sources.assumptions:
        document = sources.documents[item.document] if item.document else None
        rows.append(
            {
                **item.model_dump(exclude={"document"}),
                "value": lookup(config, item.key),
                "document": document.model_dump() if document else None,
            }
        )
    return {"levers": levers, "assumptions": rows}
