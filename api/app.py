"""Aplicación FastAPI: estado, modelos y predicción de Au (7.2), y los datos (8.1, PLAN §8)."""

import math
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from http import HTTPStatus
from pathlib import Path
from typing import Any, Final

import pandas as pd
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import Engine
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from api.data import data_router
from api.plant import plant_router
from api.schemas import (
    DomainSummary,
    ElementSummary,
    FieldError,
    Health,
    ModelRef,
    ModelsResponse,
    ModelVersion,
    Prediction,
    PredictRequest,
    PredictResponse,
    Problem,
    ServingModel,
)
from minetwin.config import (
    ApiConfig,
    SourcesConfig,
    find_project_root,
    load_api_config,
    load_ml_config,
    load_sources_config,
)
from minetwin.ml.ml_io import DISCLAIMER
from minetwin.ml.serving import ChampionModel, ModelSource, ModelUnavailableError, ServedModel
from minetwin.serving.cases import CaseRunner, QueueFullError
from minetwin.serving.database import DataUnavailableError, connect_engine, database_url
from minetwin.serving.pages import PagesConfig, load_pages_config
from minetwin.serving.published_model import PublishedModel
from minetwin.serving.queries import InvalidFilterError, NotFoundError
from minetwin.utils.logging import configure_logging, get_logger

PPB_PER_GPT: Final = 1000.0
MAX_BODY_BYTES: Final = 1_000_000
"""Tamaño máximo de una solicitud: 1 000 muestras ocupan unos 100 kB."""
_DESCRIPTION: Final = (
    f"**{DISCLAIMER}.** Los sondajes vienen de un curso universitario: las predicciones "
    "muestran el método y no sirven en otro depósito."
)


_TARGET: Final = "Au con tope: las leyes altas se recortan al tope de su dominio antes de entrenar"
_MAX_ERRORS: Final = 20
_LOG = get_logger(__name__)


def _clean(text: str, size: int = 300) -> str:
    """Texto del cliente apto para devolver: corto y codificable en UTF-8."""
    return text[:size].encode("utf-8", "replace").decode("utf-8")


def _problem(
    path: str, status: int, detail: str, errors: list[FieldError] | None = None
) -> JSONResponse:
    body = Problem(
        title=HTTPStatus(status).phrase,
        status=status,
        detail=_clean(detail, 1000),
        instance=_clean(path),
        errors=errors or [],
    )
    return JSONResponse(
        body.model_dump(), status_code=status, media_type="application/problem+json"
    )


class LimitBody:
    """Middleware ASGI: rechaza un cuerpo de más de `MAX_BODY_BYTES` sin terminar de leerlo."""

    def __init__(self, app: ASGIApp) -> None:
        """Envuelve `app`."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Lee el cuerpo hasta el límite y se lo entrega completo a la aplicación."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        body = b""
        more = True
        while more:
            message = await receive()
            if message["type"] != "http.request":
                return  # el cliente se fue
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > MAX_BODY_BYTES:
                detail = f"el cuerpo supera {MAX_BODY_BYTES // 1000} kB"
                await _problem(scope["path"], 413, detail)(scope, receive, send)
                return
        pending: list[Message] = [{"type": "http.request", "body": body, "more_body": False}]

        async def replay() -> Message:
            return pending.pop() if pending else await receive()

        await self.app(scope, replay, send)


def _responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {status: {"model": Problem} for status in statuses}


def _serving(served: ServedModel) -> ServingModel:
    return ServingModel(
        version=served.version,
        domains=[
            DomainSummary(
                domain=name,
                composites=info.composites,
                bias=info.bias,
                bias_uncapped=info.bias_uncapped,
                rock_types=list(info.rocks),
                elements=[
                    ElementSummary(element=e, min_ppm=r.low, typical_ppm=r.median, max_ppm=r.high)
                    for e, r in info.ranges.items()
                ],
            )
            for name, info in served.model.domains.items()
        ],
    )


def create_app(
    champion: ModelSource,
    engine: Engine,
    config: ApiConfig,
    sources: SourcesConfig,
    pages: PagesConfig,
) -> FastAPI:
    """Arma la aplicación.

    Args:
        champion: acceso al modelo vigente.
        engine: motor de la base de servicio.
        config: `configs/api.yaml`.
        sources: `configs/sources.yaml`.
        pages: parámetros de las páginas de la web.

    Returns:
        Aplicación lista para servir; arranca aunque no haya modelo ni base.
    """
    runner = CaseRunner(engine, config.economics, config.statement_timeout_s)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        runner.warm()
        yield
        runner.close()
        engine.dispose()

    app = FastAPI(title="minetwin", version="0.2.0", description=_DESCRIPTION, lifespan=lifespan)
    app.add_middleware(LimitBody)
    app.add_middleware(GZipMiddleware, minimum_size=2000)
    app.include_router(data_router(engine, runner, config, sources, pages))
    app.include_router(plant_router(engine, config))

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return _problem(request.url.path, exc.status_code, str(exc.detail))

    def answer(kind: type[Exception], status: HTTPStatus) -> None:
        @app.exception_handler(kind)
        async def handled(request: Request, exc: Exception) -> JSONResponse:
            return _problem(request.url.path, status, str(exc))

    answer(ModelUnavailableError, HTTPStatus.SERVICE_UNAVAILABLE)
    answer(DataUnavailableError, HTTPStatus.SERVICE_UNAVAILABLE)
    answer(NotFoundError, HTTPStatus.NOT_FOUND)
    answer(InvalidFilterError, HTTPStatus.UNPROCESSABLE_ENTITY)
    answer(QueueFullError, HTTPStatus.TOO_MANY_REQUESTS)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            FieldError(
                field=_clean(".".join(map(str, e["loc"][1:])), 80), message=_clean(str(e["msg"]))
            )
            for e in exc.errors()[:_MAX_ERRORS]
        ]
        status = HTTPStatus.UNPROCESSABLE_ENTITY
        return _problem(request.url.path, status, "la solicitud tiene campos inválidos", errors)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        _LOG.error("error_inesperado", path=request.url.path, exc_info=exc)
        return _problem(request.url.path, 500, "error interno: revisa el registro de la API")

    # `async`: responde aunque todos los hilos estén esperando a MLflow.
    @app.get("/health", tags=["servicio"])
    async def health() -> Health:
        """El servicio responde. No dice si hay un modelo: eso está en `/ml/models`."""
        return Health(status="ok")

    @app.get("/ml/models", tags=["ml"], responses=_responses(503))
    def models() -> ModelsResponse:
        """Versiones del modelo de ley en MLflow y lo que conoce la que responde ahora."""
        try:
            served = champion.get()
        except ModelUnavailableError:
            served = None
        try:
            found, available = champion.versions(), True
        except ModelUnavailableError:
            if served is None:
                raise
            found, available = [], False
        return ModelsResponse(
            registry_available=available,
            versions=[
                ModelVersion(
                    version=v.version,
                    served=served is not None and v.version == served.version,
                    created=v.created,
                    run_id=v.run_id,
                    r2_block=v.r2_block if math.isfinite(v.r2_block) else None,
                    evaluation=v.evaluation,
                )
                for v in found
            ],
            serving=_serving(served) if served else None,
        )

    @app.post("/ml/predict/au", tags=["ml"], responses=_responses(422, 503))
    def predict(body: PredictRequest) -> PredictResponse:
        """Ley de Au con tope desde la geoquímica de la misma muestra, con su rango P10–P90.

        Sirve para completar Au faltante o revisar un ensayo. No estima donde no hay muestra.
        """
        served = champion.get()
        frame = pd.DataFrame([s.model_dump() for s in body.samples])
        try:
            out = served.model.predict(frame)
        except ValueError as exc:
            raise HTTPException(HTTPStatus.UNPROCESSABLE_ENTITY, str(exc)) from exc
        return PredictResponse(
            model=ModelRef(name=champion.registry.model, version=served.version),
            target=_TARGET,
            disclaimer=DISCLAIMER,
            predictions=[
                Prediction(
                    au_gpt=row["au_ppb"] / PPB_PER_GPT,
                    p10_gpt=row["p10_ppb"] / PPB_PER_GPT,
                    p50_gpt=row["p50_ppb"] / PPB_PER_GPT,
                    p90_gpt=row["p90_ppb"] / PPB_PER_GPT,
                    domain_bias=row["domain_bias"],
                    domain_bias_uncapped=row["domain_bias_uncapped"],
                    domain_composites=row["domain_composites"],
                    warnings=row["warnings"],
                )
                for row in out.to_dict("records")
            ],
        )

    return app


def from_environment() -> FastAPI:
    """Aplicación según `configs/` y las variables de entorno (para `uvicorn --factory`).

    Usa la base de `minetwin.serving.database.database_url` y el modelo de `MLFLOW_TRACKING_URI`, o
    el guardado en esa base si `MINETWIN_MODEL_SOURCE` es `database` (donde no hay MLflow).

    Raises:
        ValueError: si `MINETWIN_MODEL_SOURCE` no es `mlflow` ni `database`.
    """
    # Con el servidor caído, MLflow reintenta por minutos: la API debe contestar antes.
    os.environ.setdefault("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "0")
    os.environ.setdefault("MLFLOW_HTTP_REQUEST_TIMEOUT", "3")
    given = os.environ.get("MINETWIN_ROOT")
    root = Path(given) if given else find_project_root(Path.cwd())
    registry = load_ml_config(root / "configs" / "ml.yaml").registry
    configure_logging()
    # Sin variables, la base del stack: la API arranca igual y sus rutas de datos responden 503.
    url = database_url() or database_url({"POSTGRES_HOST": "127.0.0.1"})
    assert url is not None
    config = load_api_config(root / "configs" / "api.yaml")
    sources = load_sources_config(root / "configs" / "sources.yaml")
    pages = load_pages_config(root / "configs")
    engine = connect_engine(url)
    source = os.environ.get("MINETWIN_MODEL_SOURCE", "mlflow")
    if source not in ("mlflow", "database"):
        raise ValueError(f"MINETWIN_MODEL_SOURCE debe ser mlflow o database, no {source!r}")
    model: ModelSource
    if source == "database":
        model = PublishedModel(engine, registry, config.statement_timeout_s)
    else:
        uri = os.environ.get("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000")
        model = ChampionModel(uri, registry)
    return create_app(model, engine, config, sources, pages)
