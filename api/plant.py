"""Replay de la planta de flotación por eventos (SSE; tarea 10.1, PLAN §8)."""

import asyncio
import threading
from collections.abc import AsyncIterator, Iterator
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field
from sqlalchemy import Engine

from api.schemas import Problem
from minetwin.config import ApiConfig
from minetwin.serving.cases import QueueFullError
from minetwin.serving.queries import InvalidFilterError
from minetwin.serving.replay import load_hours, replay_rows


class PlantHour(BaseModel):
    """Una hora de la planta."""

    hour: datetime = Field(description="Inicio de la hora, en la hora local de la fuente.")
    status: Literal["ok", "frozen", "interpolated", "missing"]
    silica: float | None = Field(description="Ensayo de sílice (%); nulo si no es válido.")
    forecast: float | None = Field(description="Sílice predicha antes de conocer el ensayo (%).")
    p10: float | None
    p90: float | None
    sensors: dict[str, float | None] = Field(description="Media de la hora, unidad de la fuente.")


def plant_router(engine: Engine, config: ApiConfig) -> APIRouter:
    """Ruta del replay.

    Args:
        engine: motor de la base.
        config: `configs/api.yaml`.

    Returns:
        Rutas para incluir en la aplicación.
    """
    limits = config.stream
    slots = threading.BoundedSemaphore(limits.max_open)
    slow, fast = limits.hours_per_s
    router = APIRouter(
        responses={status: {"model": Problem} for status in (404, 422, 429, 503)}, tags=["planta"]
    )

    # Alias de tipo: depende de la configuración.
    Speed = Annotated[  # noqa: N806
        float, Query(ge=slow, le=fast, description="Horas por segundo.")
    ]

    # Como dependencia: un error llega con su código, antes de que empiece la respuesta.
    def rows(
        start: Annotated[datetime | None, Query(description="Primera hora, sin zona.")] = None,
        hours: Annotated[int, Query(ge=1, le=limits.max_hours)] = 24,
        speed: Speed = 1.0,
        last_event_id: Annotated[datetime | None, Header()] = None,
    ) -> Iterator[list[dict[str, Any]]]:
        if any(t is not None and t.tzinfo is not None for t in (start, last_event_id)):
            raise InvalidFilterError("las horas van sin zona horaria, como en la fuente")
        if hours / speed > limits.max_seconds:
            raise InvalidFilterError(
                f"duraría más de {limits.max_seconds} s: pide menos horas o más velocidad"
            )
        if not slots.acquire(blocking=False):
            raise QueueFullError("hay demasiadas transmisiones abiertas: intenta más tarde")
        try:
            table = load_hours(engine, config.statement_timeout_s)
            yield replay_rows(table, hours, start, last_event_id)
        finally:
            slots.release()

    @router.get("/plant/stream", response_class=EventSourceResponse)
    async def stream(
        found: Annotated[list[dict[str, Any]], Depends(rows)],
        speed: Speed = 1.0,
    ) -> AsyncIterator[ServerSentEvent]:
        """Reproduce el registro de una planta de flotación de hierro, hora por hora.

        Son datos públicos de 2017, no una planta en línea, y no tienen relación con el proyecto
        aurífero. Cada evento `hour` trae un `PlantHour`; `end` avisa que no hay más y el cliente
        debe cerrar. Si se corta, `Last-Event-ID` sigue desde la hora siguiente y vuelve a
        contar `hours` desde ahí.
        """
        for position, row in enumerate(found):
            if position:
                await asyncio.sleep(1 / speed)
            hour = PlantHour.model_validate(row)
            yield ServerSentEvent(data=hour, event="hour", id=hour.hour.isoformat())
        yield ServerSentEvent(data={"hours": len(found)}, event="end")

    return router
