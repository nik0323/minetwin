"""Aplicación FastAPI: estado, modelos registrados y predicción de Au (tarea 7.2, PLAN §8)."""

import math
import os
from http import HTTPStatus
from pathlib import Path
from typing import Any, Final

import pandas as pd
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from api.schemas import (
    DomainSummary,
    ElementRange,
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
from minetwin.config import find_project_root, load_ml_config
from minetwin.ml.ml_io import DISCLAIMER
from minetwin.ml.serving import ChampionModel, ModelUnavailableError, ServedModel

PPB_PER_GPT: Final = 1000.0
_DESCRIPTION: Final = (
    f"**{DISCLAIMER}.** Los sondajes son sintéticos: las predicciones muestran el método y no "
    "sirven en otro depósito."
)


def _problem(
    request: Request, status: int, detail: str, errors: list[FieldError] | None = None
) -> JSONResponse:
    body = Problem(
        title=HTTPStatus(status).phrase,
        status=status,
        detail=detail,
        instance=request.url.path,
        errors=errors or [],
    )
    return JSONResponse(
        body.model_dump(), status_code=status, media_type="application/problem+json"
    )


def _responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {status: {"model": Problem} for status in statuses}


def _serving(served: ServedModel) -> ServingModel:
    model = served.model
    return ServingModel(
        version=served.version,
        domains=[
            DomainSummary(domain=name, composites=info.composites, bias=info.bias)
            for name, info in model.domains.items()
        ],
        rock_types=list(model.rocks),
        elements=[
            ElementRange(element=name, min_ppm=low, max_ppm=high)
            for name, (low, high) in model.ranges.items()
        ],
    )


def create_app(champion: ChampionModel) -> FastAPI:
    """Arma la aplicación.

    Args:
        champion: acceso al modelo vigente.

    Returns:
        Aplicación lista para servir; arranca aunque no haya modelo.
    """
    app = FastAPI(title="minetwin", version="0.1.0", description=_DESCRIPTION)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return _problem(request, exc.status_code, str(exc.detail))

    @app.exception_handler(ModelUnavailableError)
    async def unavailable(request: Request, exc: ModelUnavailableError) -> JSONResponse:
        return _problem(request, HTTPStatus.SERVICE_UNAVAILABLE, str(exc))

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            FieldError(field=".".join(map(str, e["loc"][1:])), message=str(e["msg"]))
            for e in exc.errors()
        ]
        return _problem(
            request, HTTPStatus.UNPROCESSABLE_ENTITY, "la solicitud tiene campos inválidos", errors
        )

    @app.get("/health", tags=["servicio"])
    def health() -> Health:
        """El servicio responde. No dice si hay un modelo: eso está en `/ml/models`."""
        return Health(status="ok")

    @app.get("/ml/models", tags=["ml"], responses=_responses(503))
    def models() -> ModelsResponse:
        """Versiones del modelo de ley en MLflow y lo que conoce la vigente."""
        versions = [
            ModelVersion(
                version=v.version,
                served=v.served,
                created=v.created,
                run_id=v.run_id,
                r2_block=v.r2_block if math.isfinite(v.r2_block) else None,
                evaluation=v.evaluation,
            )
            for v in champion.versions()
        ]
        serving = _serving(champion.get()) if any(v.served for v in versions) else None
        return ModelsResponse(versions=versions, serving=serving)

    @app.post("/ml/predict/au", tags=["ml"], responses=_responses(422, 503))
    def predict(body: PredictRequest) -> PredictResponse:
        """Ley de Au desde la geoquímica de la misma muestra, con su rango P10–P90.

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
            disclaimer=DISCLAIMER,
            predictions=[
                Prediction(
                    au_gpt=row["au_ppb"] / PPB_PER_GPT,
                    p10_gpt=row["p10_ppb"] / PPB_PER_GPT,
                    p50_gpt=row["p50_ppb"] / PPB_PER_GPT,
                    p90_gpt=row["p90_ppb"] / PPB_PER_GPT,
                    domain_bias=row["domain_bias"],
                    domain_composites=row["domain_composites"],
                    warnings=row["warnings"],
                )
                for row in out.to_dict("records")
            ],
        )

    return app


def from_environment() -> FastAPI:
    """Aplicación con `configs/ml.yaml` y `MLFLOW_TRACKING_URI` (para `uvicorn --factory`)."""
    # Con el servidor caído, MLflow reintenta por minutos: la API debe contestar antes.
    os.environ.setdefault("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "1")
    os.environ.setdefault("MLFLOW_HTTP_REQUEST_TIMEOUT", "10")
    given = os.environ.get("MINETWIN_ROOT")
    root = Path(given) if given else find_project_root(Path.cwd())
    registry = load_ml_config(root / "configs" / "ml.yaml").registry
    uri = os.environ.get("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000")
    return create_app(ChampionModel(uri, registry))
