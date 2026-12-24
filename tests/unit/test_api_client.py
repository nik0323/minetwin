"""Tests del cliente de la API que usa la web (tarea 7.2)."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from minetwin.io.api_client import ApiError, request_bytes, request_json


class Handler(BaseHTTPRequestHandler):
    def _reply(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/ok":
            self._reply(200, b'{"a": 1}')
        elif self.path == "/file":
            self.send_response(200)
            self.send_header("ETag", '"v1"')
            self.end_headers()
            self.wfile.write(b"PAR1\x00")
        elif self.path == "/cut":
            self.send_response(200)
            self.send_header("Content-Length", "100")
            self.end_headers()
            self.wfile.write(b"PAR1")
        elif self.path == "/weak":
            self.send_response(200)
            self.send_header("ETag", 'W/"v1"')
            self.end_headers()
        elif self.path == "/cut-problem":
            self.send_response(503)
            self.send_header("Content-Length", "100")
            self.end_headers()
            self.wfile.write(b'{"det')
        elif self.path == "/problem":
            self._reply(503, json.dumps({"detail": "corre `make ml-track`"}).encode())
        else:
            self._reply(200 if self.path == "/html" else 500, b"<html>")

    def do_POST(self) -> None:
        sent = self.rfile.read(int(self.headers["content-length"]))
        assert self.headers["content-type"] == "application/json"
        self._reply(200, sent)

    def log_message(self, format: str, *args: object) -> None:
        """Sin registro en la salida de los tests."""


@pytest.fixture(scope="module")
def url() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()
    server.server_close()


def test_reads_and_sends_json(url: str) -> None:
    assert request_json(url, "/ok") == {"a": 1}
    assert request_json(url, "/echo", {"ley": "ñ"}) == {"ley": "ñ"}


@pytest.mark.parametrize(
    ("path", "message"),
    [
        ("/problem", "corre `make ml-track`"),
        ("/broken", "500"),
        ("/html", "JSON"),
        ("/cut-problem", "503"),
    ],
)
def test_errors_carry_the_explanation_of_the_api(url: str, path: str, message: str) -> None:
    with pytest.raises(ApiError, match=message):
        request_json(url, path)


def test_an_api_that_is_down_is_an_error_without_its_address() -> None:
    """El mensaje se muestra en la web: la dirección interna no le sirve a quien la visita."""
    with pytest.raises(ApiError, match=r"no responde$"):
        request_json("http://127.0.0.1:9", "/health", timeout_s=1)


def test_a_file_comes_with_its_version(url: str) -> None:
    assert request_bytes(url, "/file") == (b"PAR1\x00", "v1")
    assert request_bytes(url, "/weak") == (b"", "v1")
    assert request_bytes(url, "/ok") == (b'{"a": 1}', "")


def test_a_cut_download_is_an_error(url: str) -> None:
    with pytest.raises(ApiError, match="no responde"):
        request_bytes(url, "/cut")
