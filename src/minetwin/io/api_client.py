"""Cliente mínimo de la API para la web (tareas 7.2 y 8.2)."""

import http.client
import json
import urllib.error
import urllib.request
from typing import Any


class ApiError(RuntimeError):
    """La API no respondió o rechazó la solicitud; el mensaje es apto para mostrar."""


def _request(base_url: str, path: str, payload: object, timeout_s: float) -> tuple[bytes, str]:
    """Cuerpo y `ETag` (sin comillas) de la respuesta."""
    request = urllib.request.Request(
        base_url.rstrip("/") + path,
        data=None if payload is None else json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            etag = str(response.headers.get("ETag", ""))
            # Un proxy que comprime la respuesta marca la versión como débil (`W/"…"`).
            return response.read(), etag.removeprefix("W/").strip('"')
    except urllib.error.HTTPError as exc:
        try:
            detail = str(json.loads(exc.read())["detail"])
        except (ValueError, KeyError, TypeError, OSError, http.client.HTTPException):
            detail = f"la API respondió {exc.code}"
        raise ApiError(detail) from exc
    except (OSError, http.client.HTTPException) as exc:
        raise ApiError("la API no responde") from exc


def request_bytes(base_url: str, path: str, timeout_s: float = 60.0) -> tuple[bytes, str]:
    """Pide un archivo a la API.

    Args:
        base_url: dirección de la API (`http://…`).
        path: ruta del endpoint, con `/` inicial.
        timeout_s: espera máxima sin recibir nada (s).

    Returns:
        Contenido y versión (`ETag`; vacía si no viene).

    Raises:
        ApiError: si no responde, se corta o responde un error (con su `detail`).
    """
    return _request(base_url, path, None, timeout_s)


def request_json(
    base_url: str, path: str, payload: object = None, timeout_s: float = 10.0
) -> dict[str, Any]:
    """Pide un JSON a la API.

    Args:
        base_url: dirección de la API (`http://…`).
        path: ruta del endpoint, con `/` inicial.
        payload: cuerpo; con cuerpo la solicitud es POST.
        timeout_s: espera máxima (s).

    Returns:
        Objeto JSON de la respuesta.

    Raises:
        ApiError: si no responde, si responde un error (con su `detail`) o si no es JSON.
    """
    content, _ = _request(base_url, path, payload, timeout_s)
    try:
        body: dict[str, Any] = json.loads(content)
    except ValueError as exc:
        raise ApiError("la API no respondió un JSON") from exc
    return body
