"""Descarga y registro de fuentes públicas externas (tarea 2.5, ADR-025).

Las fuentes de `configs/contrast.yaml` se descargan a `data/external/` (fuera de git) y se
registran en `data/external/external_manifest.json` con URL, nombre de archivo, SHA-256 y fecha de
descarga. Quien las use llama a `require_external`, que se niega a entregar un archivo faltante o
distinto del registrado. La descarga queda fuera del pipeline: `make external`. Los precios usan
el mismo registro, pero los descarga `minetwin.economics.prices_io` (ADR-031).
"""

import argparse
import json
import os
import sys
import urllib.request
from collections.abc import Callable, Iterable, Sequence
from datetime import date
from pathlib import Path
from typing import Final

from minetwin.config import (
    ExternalSource,
    find_project_root,
    load_contrast_config,
    load_project_config,
)
from minetwin.io.manifest import sha256_file

MANIFEST_NAME: Final = "external_manifest.json"
_USER_AGENT: Final = "python-urllib-client/1.0"
"""Genérico a propósito: no identifica el proyecto ante los servidores externos."""
_TIMEOUT_S: Final = 60

Manifest = dict[str, dict[str, str]]


def http_get(url: str) -> bytes:  # pragma: no cover - usa la red
    """Descarga una URL completa en memoria (timeout de 60 s)."""
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=_TIMEOUT_S) as response:
        data: bytes = response.read()
    return data


def read_registry(dest: Path) -> Manifest:
    """Registro de `data/external/`.

    Args:
        dest: directorio `data/external/`.

    Returns:
        `{nombre: {url, filename, sha256, downloaded}}`; las fuentes de precios (6.4) agregan
        `checked`, la última vez que se confirmó que el archivo seguía vigente.

    Raises:
        FileNotFoundError: si no hay registro.
    """
    path = dest / MANIFEST_NAME
    if not path.is_file():
        raise FileNotFoundError(f"falta {path}: corre antes `make external`")
    content: Manifest = json.loads(path.read_text(encoding="utf-8"))
    return content


def write_atomic(path: Path, data: bytes) -> None:
    """Escribe un archivo temporal y luego reemplaza `path`: nunca queda a medias."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def write_registry(dest: Path, manifest: Manifest) -> None:
    """Escribe el registro de `data/external/` (JSON ordenado por nombre)."""
    text = json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    write_atomic(dest / MANIFEST_NAME, text.encode("utf-8"))


def download_sources(
    sources: Iterable[ExternalSource],
    dest: Path,
    fetch: Callable[[str], bytes] = http_get,
    today: date | None = None,
) -> Manifest:
    """Descarga las fuentes que faltan o que no calzan con el registro, y actualiza el registro.

    Un archivo que ya existe con el SHA-256 registrado no se vuelve a descargar (conserva su fecha).

    Args:
        sources: fuentes a descargar.
        dest: directorio `data/external/` (se crea si falta).
        fetch: función URL → bytes (inyectable en los tests).
        today: fecha de descarga a registrar; `None` usa la fecha actual.

    Returns:
        Registro `{nombre: {url, filename, sha256, downloaded}}` (también escrito en disco).
    """
    dest.mkdir(parents=True, exist_ok=True)
    stamp = (today or date.today()).isoformat()
    try:
        manifest = read_registry(dest)
    except FileNotFoundError:
        manifest = {}
    for source in sources:
        target = dest / source.filename
        entry = manifest.get(source.name)
        if (
            entry is not None
            and entry["url"] == source.url
            and target.is_file()
            and sha256_file(target) == entry["sha256"]
        ):
            continue
        write_atomic(target, fetch(source.url))
        manifest[source.name] = {
            "url": source.url,
            "filename": source.filename,
            "sha256": sha256_file(target),
            "downloaded": stamp,
        }
    write_registry(dest, manifest)
    return manifest


def verify_external(dest: Path) -> list[str]:
    """Fuentes registradas cuyo archivo falta o no calza con su SHA-256.

    Args:
        dest: directorio `data/external/`.

    Returns:
        Nombres de las fuentes con problemas, en orden alfabético (vacío si todo calza).

    Raises:
        FileNotFoundError: si no hay registro.
    """
    manifest = read_registry(dest)
    bad = []
    for name, entry in sorted(manifest.items()):
        path = dest / entry["filename"]
        if not path.is_file() or sha256_file(path) != entry["sha256"]:
            bad.append(name)
    return bad


def require_external(dest: Path, names: Sequence[str]) -> dict[str, Path]:
    """Rutas de fuentes registradas y verificadas.

    Args:
        dest: directorio `data/external/`.
        names: nombres de las fuentes requeridas.

    Returns:
        `{nombre: ruta del archivo}`.

    Raises:
        FileNotFoundError: si falta el registro, una fuente en el registro o su archivo.
        ValueError: si el archivo no calza con el SHA-256 registrado.
    """
    manifest = read_registry(dest)
    paths: dict[str, Path] = {}
    for name in names:
        if name not in manifest:
            raise FileNotFoundError(f"la fuente {name!r} no está registrada: corre `make external`")
        path = dest / manifest[name]["filename"]
        if not path.is_file():
            raise FileNotFoundError(f"falta el archivo de la fuente {name!r}: {path}")
        if sha256_file(path) != manifest[name]["sha256"]:
            raise ValueError(f"la fuente {name!r} no calza con su SHA-256 registrado: {path}")
        paths[name] = path
    return paths


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada: `download` (descarga y registra) o `verify` (verifica el registro).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si todo calza; 1 si falta el registro o hay fuentes con problemas.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.io.external", description="Fuentes públicas en data/external."
    )
    parser.add_argument("command", choices=("download", "verify"))
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    dest = load_project_config(root / "configs" / "project.yaml").paths.resolve("external", root)
    if args.command == "download":  # pragma: no cover - usa la red
        sources = load_contrast_config(root / "configs" / "contrast.yaml").sources
        manifest = download_sources(sources, dest)
        for name, entry in sorted(manifest.items()):
            print(f"{name}: {entry['filename']} {entry['sha256'][:12]} ({entry['downloaded']})")
        return 0
    try:
        bad = verify_external(dest)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if bad:
        print(f"error: fuentes faltantes o modificadas: {', '.join(bad)}", file=sys.stderr)
        return 1
    print(f"data/external verificado ({MANIFEST_NAME})")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
