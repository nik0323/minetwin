"""Consultas de solo lectura de la capa de servicio (tarea 8.1, PLAN §8).

Cada función recibe una conexión abierta con `minetwin.serving.database.reading`. Los filtros van
siempre como parámetros; nada del cliente se concatena al SQL.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
from sqlalchemy import Column, ColumnElement, Connection, Select, Table, func, select

from minetwin.serving.schema import (
    block,
    block_plane,
    block_summary,
    composite,
    drillhole,
    interval,
    npv_bin,
    plan,
    resource,
    station,
    variogram,
    variogram_point,
    web_dataset,
    web_table,
)

type Row = dict[str, Any]

BLOCK_FIELDS: Final[Mapping[str, str]] = {
    "au_ok": "g/t",
    "au_sgs": "g/t",
    "p10": "g/t",
    "p50": "g/t",
    "p90": "g/t",
    "prob_above": "fracción",
    "as_ppm": "ppm",
    "recovery": "fracción",
    "margin_usd_t": "USD/t",
}
"""Campos del modelo de bloques que se pueden pedir y su unidad."""
_GEOMETRIES: Final = ("geom", "trace")


class NotFoundError(LookupError):
    """Lo pedido no existe en los datos cargados."""


class InvalidFilterError(ValueError):
    """Un filtro con un valor imposible."""


def finite(value: float) -> float:
    """El mismo número, si es finito.

    Raises:
        InvalidFilterError: si es NaN o infinito.
    """
    if not math.isfinite(value):
        raise InvalidFilterError("el valor debe ser un número finito")
    return value


@dataclass(frozen=True)
class Page:
    """Una página de resultados.

    Attributes:
        total: filas que cumplen el filtro.
        items: filas de la página.
    """

    total: int
    items: list[Row]


@dataclass(frozen=True)
class Slice:
    """Corte del modelo de bloques por un plano.

    Attributes:
        at: coordenada del centro de los bloques del corte (m o msnm).
        columns: columna → valores, un elemento por bloque.
    """

    at: float
    columns: dict[str, list[Any]]


def _columns(table: Table) -> list[Column[Any]]:
    return [c for c in table.columns if c.name not in _GEOMETRIES]


def _rows(connection: Connection, query: Select[Any]) -> list[Row]:
    return [dict(row) for row in connection.execute(query).mappings()]


def _page(connection: Connection, query: Select[Any], limit: int, offset: int) -> Page:
    total = connection.execute(select(func.count()).select_from(query.subquery())).scalar_one()
    return Page(int(total), _rows(connection, query.limit(limit).offset(offset)))


def drillholes(
    connection: Connection,
    limit: int,
    offset: int,
    bbox: Sequence[float] | None = None,
    campaign: int | None = None,
    domain: str | None = None,
) -> Page:
    """Sondajes, por nombre.

    Args:
        connection: conexión de lectura.
        limit: filas por página.
        offset: filas que se saltan.
        bbox: `(x_min, y_min, x_max, y_max)` del collar (m).
        campaign: año de la campaña.
        domain: dominio de estimación en que el sondaje tiene algún compósito.

    Returns:
        Página de sondajes, sin su traza.
    """
    query = select(*_columns(drillhole)).order_by(drillhole.c.hole_id)
    if bbox is not None:
        query = query.where(drillhole.c.geom.op("&&")(func.ST_MakeEnvelope(*bbox, 0)))
    if campaign is not None:
        query = query.where(drillhole.c.campaign == campaign)
    if domain is not None:
        query = query.where(
            select(composite.c.id)
            .where(composite.c.hole_id == drillhole.c.hole_id, composite.c.domain == domain)
            .exists()
        )
    return _page(connection, query, limit, offset)


def _hole(connection: Connection, hole_id: str) -> Row:
    found = _rows(connection, select(*_columns(drillhole)).where(drillhole.c.hole_id == hole_id))
    if not found:
        raise NotFoundError(f"no hay un sondaje {hole_id!r}")
    return found[0]


def trace(connection: Connection, hole_id: str) -> list[Row]:
    """Puntos de la traza de un sondaje, del collar al fondo.

    Raises:
        NotFoundError: si el sondaje no existe.
    """
    _hole(connection, hole_id)
    query = select(*_columns(station)).where(station.c.hole_id == hole_id)
    return _rows(connection, query.order_by(station.c.depth_m))


def hole_detail(connection: Connection, hole_id: str) -> Row:
    """Collar, traza (`survey`) e intervalos de un sondaje.

    Raises:
        NotFoundError: si el sondaje no existe.
    """
    query = select(*_columns(interval)).where(interval.c.hole_id == hole_id)
    return {
        "collar": _hole(connection, hole_id),
        "survey": trace(connection, hole_id),
        "intervals": _rows(connection, query.order_by(interval.c.depth_from_m)),
    }


def composites(
    connection: Connection,
    limit: int,
    offset: int,
    domain: str | None = None,
    min_au_gpt: float | None = None,
) -> Page:
    """Compósitos del soporte de estimación.

    Args:
        connection: conexión de lectura.
        limit: filas por página.
        offset: filas que se saltan.
        domain: dominio de estimación.
        min_au_gpt: ley mínima de Au, sin tope (g/t).

    Returns:
        Página de compósitos, por sondaje y profundidad.
    """
    query = select(*_columns(composite)).order_by(composite.c.id)
    if domain is not None:
        query = query.where(composite.c.domain == domain)
    if min_au_gpt is not None:
        query = query.where(composite.c.au_gpt >= min_au_gpt)
    return _page(connection, query, limit, offset)


def variograms(connection: Connection) -> list[Row]:
    """Dominios y variables con variograma."""
    columns = (variogram.c.domain, variogram.c.variable, variogram.c.samples)
    return _rows(connection, select(*columns).order_by(*columns[:2]))


def variogram_detail(connection: Connection, domain: str, variable: str) -> Row:
    """Modelo y variograma experimental.

    Raises:
        NotFoundError: si no hay uno para ese dominio y variable.
    """
    same = (variogram.c.domain == domain, variogram.c.variable == variable)
    found = _rows(connection, select(variogram).where(*same))
    if not found:
        raise NotFoundError(f"no hay variograma de {variable!r} en {domain!r}")
    p = variogram_point.c
    query = select(p.direction, p.lag, p.distance_m, p.gamma, p.pairs)
    query = query.where(p.domain == domain, p.variable == variable).order_by(p.direction, p.lag)
    return {**found[0], "experimental": _rows(connection, query)}


def model_summary(connection: Connection) -> Row:
    """Extensión del modelo de bloques y resumen por dominio."""
    b = block.c
    extent = select(
        func.count().label("blocks"),
        *(
            f(getattr(b, axis)).label(f"{axis}_{name}")
            for axis in ("x", "y", "z")
            for name, f in (("min", func.min), ("max", func.max))
        ),
    )
    domains = select(block_summary).order_by(block_summary.c.domain)
    return {**_rows(connection, extent)[0], "domains": _rows(connection, domains)}


def _slice(
    connection: Connection,
    axis: str,
    at: float,
    field: str,
    minimum: float | None,
    keep: tuple[Column[Any], ...],
) -> Slice:
    """Bloques del plano perpendicular a `axis` cuyo centro está más cerca de `at`."""
    p = block_plane.c
    planes = select(p.level, p.at).where(p.axis == axis).order_by(func.abs(p.at - at), p.level)
    nearest = connection.execute(planes.limit(1)).first()
    if nearest is None:
        raise NotFoundError("el modelo de bloques está vacío")
    level = block.c[{"x": "i", "y": "j", "z": "k"}[axis]]
    value = block.c[field]
    chosen: list[ColumnElement[bool]] = [level == nearest.level, value.is_not(None)]
    if minimum is not None:
        # La columna es `real`: se compara con el mismo redondeo, o 0.7 dejaría fuera los 0.7.
        limit = float(np.finfo(np.float32).max)
        chosen.append(value >= float(np.float32(np.clip(minimum, -limit, limit))))
    names = [c.name for c in keep]
    query = select(*keep, block.c.domain, value.label("value")).where(*chosen).order_by(*keep)
    rows = connection.execute(query).all()
    values = list(zip(*rows, strict=True)) if rows else [()] * (len(names) + 2)
    columns = dict(zip([*names, "domain", "value"], map(list, values), strict=True))
    return Slice(float(nearest.at), columns)


def bench(connection: Connection, z: float, field: str, minimum: float | None = None) -> Slice:
    """Banco del modelo de bloques más cercano a una cota.

    Args:
        connection: conexión de lectura.
        z: cota (msnm).
        field: uno de `BLOCK_FIELDS`.
        minimum: valor mínimo del campo, en su unidad.

    Returns:
        `x`, `y`, `domain` y `value` de cada bloque con dato.
    """
    return _slice(connection, "z", z, field, minimum, (block.c.x, block.c.y))


def section(
    connection: Connection, axis: str, at: float, field: str, minimum: float | None = None
) -> Slice:
    """Sección vertical del modelo de bloques.

    Args:
        connection: conexión de lectura.
        axis: eje perpendicular a la sección: `x` (se ve el Norte) o `y` (se ve el Este).
        at: coordenada en ese eje (m); se usa el plano de bloques más cercano.
        field: uno de `BLOCK_FIELDS`.
        minimum: valor mínimo del campo, en su unidad.

    Returns:
        La otra coordenada horizontal, `z`, `domain` y `value` de cada bloque con dato.
    """
    across = block.c.y if axis == "x" else block.c.x
    return _slice(connection, axis, at, field, minimum, (across, block.c.z))


def resources(
    connection: Connection,
    cutoff_gpt: float | None = None,
    category: str | None = None,
    domain: str | None = None,
) -> list[Row]:
    """Tonelaje, ley y onzas por dominio, categoría y ley de corte.

    Args:
        connection: conexión de lectura.
        cutoff_gpt: ley de corte (g/t Au); se usa la calculada más cercana.
        category: categoría o agrupación, p. ej. `Indicado`.
        domain: dominio de estimación, o `TOTAL`.

    Returns:
        Filas de la tabla, por dominio, categoría y ley de corte.
    """
    r = resource.c
    query = select(resource).order_by(r.domain, r.category, r.cutoff_gpt)
    if cutoff_gpt is not None:
        nearest = (
            select(r.cutoff_gpt)
            .order_by(func.abs(r.cutoff_gpt - cutoff_gpt), r.cutoff_gpt)
            .limit(1)
            .scalar_subquery()
        )
        query = query.where(r.cutoff_gpt == nearest)
    if category is not None:
        query = query.where(r.category == category)
    if domain is not None:
        query = query.where(r.domain == domain)
    return _rows(connection, query)


def npv_distribution(connection: Connection, scenario: str) -> Row:
    """Resumen del plan de un escenario y el histograma de su VAN.

    Raises:
        NotFoundError: si no hay un plan para ese escenario.
    """
    found = _rows(connection, select(plan).where(plan.c.scenario == scenario))
    if not found:
        raise NotFoundError(f"no hay un plan para el escenario {scenario!r}")
    n = npv_bin.c
    query = select(n.risk, n.low_usd, n.high_usd, n.share).where(n.scenario == scenario)
    return {**found[0], "bins": _rows(connection, query.order_by(n.risk, n.low_usd))}


def datasets(connection: Connection) -> list[Row]:
    """Catálogo de los conjuntos de la web: qué tablas trae cada uno y su versión."""
    t = web_table.c
    tables: dict[str, list[Row]] = {}
    for row in _rows(connection, select(t.dataset, t.name, t.version, t.rows, t.bytes)):
        tables.setdefault(row.pop("dataset"), []).append(row)
    found = _rows(connection, select(web_dataset).order_by(web_dataset.c.position))
    return [
        {"name": d["name"], "missing": d["missing"], "tables": tables.get(d["name"], [])}
        for d in found
    ]


def web_versions(connection: Connection) -> dict[tuple[str, str], str]:
    """Versión de cada tabla de la web, por conjunto y nombre."""
    t = web_table.c
    rows = connection.execute(select(t.dataset, t.name, t.version))
    return {(str(dataset), str(name)): str(version) for dataset, name, version in rows}


@dataclass(frozen=True)
class WebContent:
    """Una tabla de la web.

    Attributes:
        version: huella del contenido.
        content: Parquet.
    """

    version: str
    content: bytes


def web_content(connection: Connection, dataset: str, name: str) -> WebContent:
    """Contenido de una tabla de la web.

    Raises:
        NotFoundError: si no está cargada.
    """
    t = web_table.c
    query = select(t.version, t.content).where(t.dataset == dataset, t.name == name)
    found = connection.execute(query).first()
    if found is None:
        raise NotFoundError(f"no hay una tabla {name!r} en el conjunto {dataset!r}")
    return WebContent(found.version, bytes(found.content))
