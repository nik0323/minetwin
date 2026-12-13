"""Logging estructurado con structlog (PLAN §9.5).

`console` para desarrollo (legible) y `json` para contenedores y pipelines (una línea JSON por
evento). Llamar `configure_logging` una vez al inicio del proceso (Dagster, API, CLI).
"""

import logging
import sys
from typing import TextIO

import structlog

from minetwin.config import LogFormat, LogLevel


def configure_logging(
    level: LogLevel = "INFO",
    fmt: LogFormat = "console",
    stream: TextIO | None = None,
) -> None:
    """Configura structlog para todo el proceso.

    Args:
        level: nivel mínimo a emitir.
        fmt: `console` (legible) o `json` (una línea JSON por evento).
        stream: destino de los logs; por defecto `sys.stderr`.
    """
    renderer: structlog.typing.Processor
    if fmt == "json":
        renderer = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer(colors=False)

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelNamesMapping()[level]),
        logger_factory=structlog.PrintLoggerFactory(file=stream or sys.stderr),
        cache_logger_on_first_use=False,
    )


def get_logger(name: str) -> structlog.typing.FilteringBoundLogger:
    """Devuelve un logger con el campo `logger` fijado.

    Args:
        name: nombre del componente (normalmente `__name__`).

    Returns:
        Logger estructurado.
    """
    logger: structlog.typing.FilteringBoundLogger = structlog.get_logger().bind(logger=name)
    return logger
