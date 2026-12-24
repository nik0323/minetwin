"""Pruebas del logging estructurado (PLAN §9.5)."""

import io
import json
from collections.abc import Iterator

import pytest
import structlog

from minetwin.utils.logging import configure_logging, get_logger


@pytest.fixture(autouse=True)
def _reset_structlog() -> Iterator[None]:
    yield
    structlog.reset_defaults()


def test_json_format_emits_parseable_lines() -> None:
    stream = io.StringIO()
    configure_logging(level="INFO", fmt="json", stream=stream)
    get_logger("test").info("rows_loaded", table="collar", rows=10)
    record = json.loads(stream.getvalue().strip())
    assert record["event"] == "rows_loaded"
    assert record["level"] == "info"
    assert record["logger"] == "test"
    assert record["table"] == "collar"
    assert record["rows"] == 10
    assert "timestamp" in record


def test_level_filters_lower_messages() -> None:
    stream = io.StringIO()
    configure_logging(level="WARNING", fmt="json", stream=stream)
    log = get_logger("test")
    log.info("hidden")
    log.warning("shown")
    lines = stream.getvalue().strip().splitlines()
    assert [json.loads(line)["event"] for line in lines] == ["shown"]


def test_console_format_is_human_readable() -> None:
    stream = io.StringIO()
    configure_logging(level="DEBUG", fmt="console", stream=stream)
    get_logger("test").debug("hello", key="value")
    out = stream.getvalue()
    assert "hello" in out
    assert "key" in out
    with pytest.raises(json.JSONDecodeError):
        json.loads(out)


def test_a_traceback_does_not_show_the_variables() -> None:
    """Ahí van las contraseñas de las conexiones; structlog las imprime si está `rich`."""
    stream = io.StringIO()
    configure_logging(stream=stream)
    given = "secreta"
    try:
        raise ValueError(f"falló con {len(given)} letras")
    except ValueError as exc:
        get_logger("test").error("caso", exc_info=exc)
    assert "ValueError: falló con 7 letras" in stream.getvalue()
    assert given not in stream.getvalue()
