"""Rutas de datos y economía sobre la capa de servicio (tareas 8.1 y 8.2, PLAN §8)."""

from collections.abc import Callable
from typing import Annotated, Any, Concatenate, Final
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy import Connection, Engine

from api.schemas import Problem
from api.schemas_data import (
    Assumptions,
    Bench,
    BlockField,
    BlockModelSummary,
    CaseRequest,
    Catalog,
    CollarPage,
    CompositePage,
    EconomicsRun,
    HoleDetail,
    MineView,
    MlView,
    NpvDistribution,
    PlantView,
    PricesView,
    Resources,
    ResourcesView,
    RocksView,
    Scenario,
    SceneInfo,
    Section,
    Trace,
    ValidationView,
    Variogram,
    VariogramRef,
    Variography,
)
from minetwin.config import ApiConfig, SourcesConfig
from minetwin.ml.ml_io import DISCLAIMER
from minetwin.serving import model_views, queries
from minetwin.serving.assumptions import assumptions, last_price
from minetwin.serving.cases import CaseRunner
from minetwin.serving.database import reading
from minetwin.serving.lab import ML_TABLES, PLANT_TABLES, build_ml_view, build_plant_view
from minetwin.serving.pages import PagesConfig
from minetwin.serving.scene import TABLES as SCENE_TABLES
from minetwin.serving.scene import build_scene
from minetwin.serving.variography import TABLES as VARIOGRAPHY_TABLES
from minetwin.serving.variography import build_variography_views
from minetwin.serving.web_store import WebStore

# Postgres no admite el carácter nulo en un texto.
_TEXT: Final = r"^[^\x00]+$"
PARQUET: Final = "application/vnd.apache.parquet"
BINARY: Final = "application/octet-stream"
Code = Annotated[str, Query(max_length=40, pattern=_TEXT)]
Name = Annotated[str, Path(max_length=40, pattern=_TEXT)]
Finite = Annotated[float, Query(allow_inf_nan=False)]


def _responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {status: {"model": Problem} for status in statuses}


def _bbox(
    bbox: Annotated[
        str | None,
        Query(description="`x_min,y_min,x_max,y_max` del collar (m).", max_length=100),
    ] = None,
) -> tuple[float, float, float, float] | None:
    if bbox is None:
        return None
    try:
        x0, y0, x1, y1 = (float(part) for part in bbox.split(","))
    except ValueError as exc:
        raise queries.InvalidFilterError("bbox debe ser x_min,y_min,x_max,y_max") from exc
    if not (x0 <= x1 and y0 <= y1) or any(abs(v) > 1e9 for v in (x0, y0, x1, y1)):
        raise queries.InvalidFilterError("bbox debe ir del mínimo al máximo")
    return x0, y0, x1, y1


def data_router(
    engine: Engine,
    runner: CaseRunner,
    config: ApiConfig,
    sources: SourcesConfig,
    pages: PagesConfig,
) -> APIRouter:
    """Rutas de sondajes, bloques, recursos y economía.

    Args:
        engine: motor de la base.
        runner: cola de casos económicos.
        config: `configs/api.yaml`.
        sources: `configs/sources.yaml`.
        pages: parámetros de las páginas de la web.

    Returns:
        Rutas para incluir en la aplicación.
    """
    scenes = WebStore(
        "la escena", SCENE_TABLES, lambda tables: build_scene(tables, pages.cutoff_gpt)
    )
    views = WebStore(
        "la variografía",
        VARIOGRAPHY_TABLES,
        lambda tables: build_variography_views(tables, pages.variography),
    )
    lab = WebStore("machine learning", ML_TABLES, lambda tables: build_ml_view(tables, pages.ml))
    plant = WebStore(
        "la planta", PLANT_TABLES, lambda tables: build_plant_view(tables, pages.plant)
    )
    rock_page = WebStore("las rocas", model_views.ROCK_TABLES, model_views.build_rocks)
    validation_page = WebStore(
        "la validación", model_views.VALIDATION_TABLES, model_views.build_validation
    )
    resource_page = WebStore(
        "los recursos",
        model_views.RESOURCE_TABLES,
        lambda tables: model_views.build_resources(tables, pages.cutoff_gpt),
    )
    mine_page = WebStore("la mina", model_views.MINE_TABLES, model_views.build_mine)
    price_page = WebStore(
        "el precio",
        model_views.PRICE_TABLES,
        lambda tables: model_views.build_prices(tables, pages.price_usd_oz),
    )
    router = APIRouter(responses=_responses(422, 503))

    def ask[**P, T](
        query: Callable[Concatenate[Connection, P], T], *args: P.args, **kwargs: P.kwargs
    ) -> T:
        # Dentro de la ruta y no como dependencia: así ninguna petición retiene una conexión
        # mientras espera un hilo, y los filtros se validan antes de tocar la base.
        with reading(engine, config.statement_timeout_s) as connection:
            return query(connection, *args, **kwargs)

    # Alias de tipos: dependen de la configuración.
    Limit = Annotated[int, Query(ge=1, le=config.max_page_size)]  # noqa: N806
    Offset = Annotated[int, Query(ge=0, le=10_000_000)]  # noqa: N806

    @router.get("/drillholes", tags=["sondajes"])
    def drillholes(
        bbox: Annotated[tuple[float, float, float, float] | None, Depends(_bbox)],
        campaign: Annotated[int | None, Query(ge=1900, le=2100)] = None,
        domain: Code | None = None,
        limit: Limit = config.page_size,
        offset: Offset = 0,
    ) -> CollarPage:
        """Sondajes. `domain` es el de estimación en que tienen algún compósito."""
        page = ask(queries.drillholes, limit, offset, bbox, campaign, domain)
        return CollarPage.model_validate(
            {"total": page.total, "limit": limit, "offset": offset, "items": page.items}
        )

    @router.get("/drillholes/{hole_id}", tags=["sondajes"], responses=_responses(404))
    def drillhole(hole_id: Name) -> HoleDetail:
        """Collar, traza e intervalos de un sondaje."""
        return HoleDetail.model_validate(ask(queries.hole_detail, hole_id))

    @router.get("/drillholes/{hole_id}/trace", tags=["sondajes"], responses=_responses(404))
    def trace(hole_id: Name) -> Trace:
        """Traza desurveyada de un sondaje, del collar al fondo."""
        return Trace.model_validate({"hole_id": hole_id, "points": ask(queries.trace, hole_id)})

    @router.get("/composites", tags=["sondajes"])
    def composites(
        domain: Code | None = None,
        min_au: Annotated[Finite | None, Query(description="Au mínimo, sin tope (g/t).")] = None,
        limit: Limit = config.page_size,
        offset: Offset = 0,
    ) -> CompositePage:
        """Compósitos del soporte de estimación."""
        page = ask(queries.composites, limit, offset, domain, min_au)
        return CompositePage.model_validate(
            {"total": page.total, "limit": limit, "offset": offset, "items": page.items}
        )

    @router.get("/variograms", tags=["variografía"])
    def variograms() -> list[VariogramRef]:
        """Dominios y variables con variograma."""
        return [VariogramRef.model_validate(row) for row in ask(queries.variograms)]

    @router.get("/variograms/{domain}/{variable}", tags=["variografía"], responses=_responses(404))
    def variogram(domain: Name, variable: Name) -> Variogram:
        """Modelo ajustado y variograma experimental."""
        return Variogram.model_validate(ask(queries.variogram_detail, domain, variable))

    @router.get("/block-model/summary", tags=["bloques"])
    def summary() -> BlockModelSummary:
        """Extensión del modelo, campos disponibles y resumen por dominio."""
        found = ask(queries.model_summary)
        return BlockModelSummary.model_validate({**found, "fields": queries.BLOCK_FIELDS})

    @router.get("/block-model/bench/{z}", tags=["bloques"], responses=_responses(404))
    def bench(
        z: float,
        field: BlockField = "au_ok",
        cutoff: Annotated[Finite | None, Query(description="Mínimo del campo.")] = None,
    ) -> Bench:
        """Banco más cercano a la cota `z` (msnm), solo los bloques con dato."""
        cut = ask(queries.bench, queries.finite(z), field, cutoff)
        unit = queries.BLOCK_FIELDS[field]
        return Bench.model_validate(
            {"field": field, "unit": unit, "cutoff": cutoff, "z": cut.at, **cut.columns}
        )

    @router.get("/block-model/section", tags=["bloques"], responses=_responses(404))
    def section(
        axis: Annotated[str, Query(pattern="^[xy]$", description="Eje perpendicular.")],
        value: Annotated[Finite, Query(description="Coordenada en ese eje (m).")],
        field: BlockField = "au_ok",
        cutoff: Annotated[Finite | None, Query(description="Mínimo del campo.")] = None,
    ) -> Section:
        """Sección vertical en el plano de bloques más cercano, solo los bloques con dato."""
        cut = ask(queries.section, axis, value, field, cutoff)
        across = cut.columns.pop("y" if axis == "x" else "x")
        unit = queries.BLOCK_FIELDS[field]
        shared = {"field": field, "unit": unit, "cutoff": cutoff, "axis": axis, "at": cut.at}
        return Section.model_validate({**shared, "across": across, **cut.columns})

    @router.get("/resources", tags=["recursos"])
    def resources(
        cutoff: Annotated[
            Finite | None, Query(ge=0, description="Ley de corte (g/t); la calculada más cercana.")
        ] = None,
        category: Annotated[Code | None, Query(alias="class", description="Categoría.")] = None,
        domain: Code | None = None,
    ) -> Resources:
        """Tonelaje, ley y onzas por dominio, categoría y ley de corte."""
        rows = ask(queries.resources, cutoff, category, domain)
        return Resources.model_validate({"disclaimer": DISCLAIMER, "items": rows})

    @router.get("/economics/npv-distribution", tags=["economía"], responses=_responses(404))
    def npv_distribution(scenario: Scenario = "sgs") -> NpvDistribution:
        """Plan de un escenario y distribución de su VAN por ley y precio, después de impuestos.

        `ok` y `sgs`: leyes de diseño; `_as`: sin vender el mineral con As alto.
        """
        found = ask(queries.npv_distribution, scenario)
        return NpvDistribution.model_validate({"disclaimer": DISCLAIMER, **found})

    @router.get("/economics/assumptions", tags=["economía"])
    def sourced_assumptions() -> Assumptions:
        """Supuestos económicos vigentes: valor, rango que se puede probar y de dónde salen."""
        found = assumptions(runner.model(), sources, config.economics)
        return Assumptions.model_validate(
            {"disclaimer": DISCLAIMER, "last_price": ask(last_price), **found}
        )

    @router.post("/economics/run", tags=["economía"], status_code=202, responses=_responses(429))
    def run(body: CaseRequest, response: Response) -> EconomicsRun:
        """Rehace el plan del escenario `sgs` con otros supuestos, entre los mismos rajos anidados.

        Responde de inmediato; el resultado queda en `/economics/runs/{id}` en segundos. No vuelve a
        optimizar los rajos ni a simular el riesgo.
        """
        changes = body.model_dump(exclude_none=True)
        found = runner.submit(changes)
        response.headers["Location"] = f"/economics/runs/{found['id']}"
        return EconomicsRun.model_validate({"disclaimer": DISCLAIMER, **found})

    @router.get("/economics/runs/{run_id}", tags=["economía"], responses=_responses(404))
    def run_status(run_id: UUID) -> EconomicsRun:
        """Estado y resultado de un caso económico."""
        return EconomicsRun.model_validate({"disclaimer": DISCLAIMER, **runner.get(run_id)})

    @router.get("/variography", tags=["web"], responses=_responses(404))
    def variography() -> Variography:
        """Variografía de cada dominio, para explorarla: modelo, direcciones y mapas."""
        return Variography.model_validate({"disclaimer": DISCLAIMER, **ask(views.get)})

    @router.get("/pages/rocks", tags=["web"], responses=_responses(404))
    def rocks() -> RocksView:
        """Leyes por tipo de roca y cómo cambian en los contactos."""
        return RocksView.model_validate({"disclaimer": DISCLAIMER, **ask(rock_page.get)})

    @router.get("/pages/validation", tags=["web"], responses=_responses(404))
    def validation() -> ValidationView:
        """Comprobaciones del kriging y de la simulación."""
        return ValidationView.model_validate({"disclaimer": DISCLAIMER, **ask(validation_page.get)})

    @router.get("/pages/resources", tags=["web"], responses=_responses(404))
    def resource_curves() -> ResourcesView:
        """Tonelaje, ley y onzas según la ley de corte, y el efecto del arsénico."""
        return ResourcesView.model_validate({"disclaimer": DISCLAIMER, **ask(resource_page.get)})

    @router.get("/pages/mine", tags=["web"], responses=_responses(404))
    def mine() -> MineView:
        """Rajos anidados, producción por año y escenarios."""
        return MineView.model_validate({"disclaimer": DISCLAIMER, **ask(mine_page.get)})

    @router.get("/pages/prices", tags=["web"], responses=_responses(404))
    def prices() -> PricesView:
        """Precio histórico del oro y su contraste con otra fuente."""
        return PricesView.model_validate({"disclaimer": DISCLAIMER, **ask(price_page.get)})

    @router.get("/ml/results", tags=["web"], responses=_responses(404))
    def ml_results() -> MlView:
        """Machine learning sobre los sondajes: ley, tipo de roca y ensayos raros."""
        return MlView.model_validate({"disclaimer": DISCLAIMER, **ask(lab.get)})

    @router.get("/plant/results", tags=["web"], responses=_responses(404))
    def plant_results() -> PlantView:
        """Sensor virtual de sílice de una planta de hierro, con datos públicos."""
        return PlantView.model_validate({"disclaimer": DISCLAIMER, **ask(plant.get)})

    @router.get("/scene", tags=["web"], responses=_responses(404))
    def scene() -> SceneInfo:
        """Escena 3D del yacimiento: extensión, capas disponibles y cifras del recorrido."""
        found = ask(scenes.get)
        return SceneInfo.model_validate(
            {
                "disclaimer": DISCLAIMER,
                "origin": found.origin,
                "bounds": found.bounds,
                "grid": found.grid,
                "solids": found.solids,
                "domains": found.domains,
                "layers": {
                    n: {"rows": v.rows, "version": v.version} for n, v in found.layers.items()
                },
                "facts": found.facts,
            }
        )

    @router.get(
        "/scene/{layer}",
        tags=["web"],
        response_class=Response,
        responses={200: {"content": {BINARY: {}}}, **_responses(404)},
    )
    def scene_layer(layer: Name) -> Response:
        """Una capa de la escena: números de 32 bits por filas, en metros desde el origen."""
        found = ask(scenes.get).layers.get(layer)
        if found is None:
            raise queries.NotFoundError(f"no hay una capa {layer!r}")
        headers = {"ETag": f'"{found.version}"'}
        return Response(found.content, media_type=BINARY, headers=headers)

    @router.get("/datasets", tags=["web"])
    def catalog() -> Catalog:
        """Conjuntos de tablas que usa la web de este proyecto.

        Cambian con sus páginas: para integrar otro sistema, usa las demás rutas.
        """
        return Catalog.model_validate({"items": ask(queries.datasets)})

    @router.get(
        "/datasets/{dataset}/{table}",
        tags=["web"],
        response_class=Response,
        responses={200: {"content": {PARQUET: {}}}, **_responses(404)},
    )
    def web_table(dataset: Name, table: Name) -> Response:
        """Una tabla de la web en Parquet, con su versión como `ETag`."""
        found = ask(queries.web_content, dataset, table)
        return Response(found.content, media_type=PARQUET, headers={"ETag": f'"{found.version}"'})

    return router
