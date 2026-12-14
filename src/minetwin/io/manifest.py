"""Manifiesto SHA-256 de los datos crudos (`data/00_raw/`) y verificación de su inmutabilidad.

`data/00_raw/` es de solo lectura (PLAN §3.4): se puebla una sola vez desde el archivo comprimido
entregado (`extract_raw_archive`), se registra cada archivo con su tamaño y SHA-256 en
`data/raw_manifest.json` y, desde entonces, `verify_raw` / `assert_raw_unchanged` detectan
cualquier archivo faltante, sobrante o modificado.

Uso por línea de comandos (ver `make raw`, `make manifest`, `make verify-raw`):

    python -m minetwin.io.manifest extract data/GRUPO_4_ASSAYS_V002.zip
    python -m minetwin.io.manifest build [--force]
    python -m minetwin.io.manifest verify
"""

import argparse
import hashlib
import json
import os
import shutil
import stat
import sys
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from minetwin.config import find_project_root, load_project_config

_CHUNK_BYTES = 1024 * 1024
_SHA256_PATTERN = r"^[0-9a-f]{64}$"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SourceArchive(_FrozenModel):
    """Archivo comprimido del que se extrajeron los datos crudos (procedencia).

    Attributes:
        name: nombre del archivo (sin directorio).
        sha256: hash SHA-256 del archivo, 64 caracteres hexadecimales en minúscula.
    """

    name: str = Field(min_length=1)
    sha256: str = Field(pattern=_SHA256_PATTERN)


class ManifestEntry(_FrozenModel):
    """Un archivo de `data/00_raw/`.

    Attributes:
        path: ruta relativa a `data/00_raw/`, con separador `/` y sin componentes `..`.
        size_bytes: tamaño en bytes.
        sha256: hash SHA-256 del contenido, 64 caracteres hexadecimales en minúscula.
    """

    path: str = Field(min_length=1)
    size_bytes: int = Field(ge=0)
    sha256: str = Field(pattern=_SHA256_PATTERN)

    @field_validator("path")
    @classmethod
    def _must_be_safe_relative_posix(cls, value: str) -> str:
        _check_safe_relative(value)
        return value


class RawManifest(_FrozenModel):
    """Contenido de `data/raw_manifest.json`.

    Attributes:
        schema_version: versión del formato del manifiesto.
        algorithm: algoritmo de hash (siempre `sha256`).
        source: archivo comprimido de origen, si los datos se extrajeron de uno.
        files: archivos registrados, ordenados por `path`.
    """

    schema_version: Literal[1] = 1
    algorithm: Literal["sha256"] = "sha256"
    source: SourceArchive | None = None
    files: tuple[ManifestEntry, ...] = Field(min_length=1)

    @field_validator("files")
    @classmethod
    def _paths_must_be_unique(cls, value: tuple[ManifestEntry, ...]) -> tuple[ManifestEntry, ...]:
        paths = [entry.path for entry in value]
        duplicated = sorted({p for p in paths if paths.count(p) > 1})
        if duplicated:
            msg = f"rutas duplicadas en el manifiesto: {', '.join(duplicated)}"
            raise ValueError(msg)
        return value


@dataclass(frozen=True)
class ManifestDiff:
    """Diferencias entre el manifiesto registrado y el estado actual de `data/00_raw/`.

    Attributes:
        missing: rutas registradas que ya no existen.
        extra: rutas presentes que no están registradas.
        modified: rutas cuyo tamaño o SHA-256 cambió.
    """

    missing: tuple[str, ...]
    extra: tuple[str, ...]
    modified: tuple[str, ...]

    @property
    def ok(self) -> bool:
        """`True` si no hay ninguna diferencia."""
        return not (self.missing or self.extra or self.modified)

    def describe(self) -> str:
        """Resumen legible de las diferencias (una línea por categoría no vacía)."""
        if self.ok:
            return "sin diferencias"
        parts = (
            ("faltantes", self.missing),
            ("sobrantes", self.extra),
            ("modificados", self.modified),
        )
        return "\n".join(f"{label}: {', '.join(paths)}" for label, paths in parts if paths)


class RawDataIntegrityError(RuntimeError):
    """`data/00_raw/` no coincide con `data/raw_manifest.json`."""


def _check_safe_relative(path: str) -> None:
    """Valida que `path` sea relativa, con `/` como separador y sin salir de su directorio base.

    Args:
        path: ruta a validar.

    Raises:
        ValueError: si la ruta es absoluta, usa barra invertida, tiene unidad de disco o
            contiene `..`.
    """
    pure = PurePosixPath(path)
    if "\\" in path or ":" in path or pure.is_absolute() or ".." in pure.parts:
        msg = f"ruta insegura (absoluta, con '\\', unidad o '..'): {path!r}"
        raise ValueError(msg)


def sha256_file(path: Path) -> str:
    """SHA-256 del contenido de un archivo, leído por bloques.

    Args:
        path: ruta al archivo.

    Returns:
        Hash en hexadecimal (64 caracteres, minúscula).
    """
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def _scan(raw_dir: Path) -> dict[str, ManifestEntry]:
    """Recorre `raw_dir` y registra cada archivo (vacío si el directorio no existe).

    Args:
        raw_dir: directorio de datos crudos.

    Returns:
        Entradas indexadas por ruta relativa POSIX.
    """
    if not raw_dir.is_dir():
        return {}
    entries: dict[str, ManifestEntry] = {}
    for path in sorted(p for p in raw_dir.rglob("*") if p.is_file()):
        rel = path.relative_to(raw_dir).as_posix()
        entries[rel] = ManifestEntry(
            path=rel, size_bytes=path.stat().st_size, sha256=sha256_file(path)
        )
    return dict(sorted(entries.items()))


def build_manifest(raw_dir: Path, source: SourceArchive | None = None) -> RawManifest:
    """Construye el manifiesto de todos los archivos bajo `raw_dir`.

    Args:
        raw_dir: directorio de datos crudos (`data/00_raw/`).
        source: procedencia de los datos, si vienen de un archivo comprimido.

    Returns:
        Manifiesto con las entradas ordenadas por ruta.

    Raises:
        FileNotFoundError: si `raw_dir` no existe.
        ValueError: si `raw_dir` no contiene archivos.
    """
    if not raw_dir.is_dir():
        msg = f"no existe el directorio de datos crudos: {raw_dir}"
        raise FileNotFoundError(msg)
    entries = _scan(raw_dir)
    if not entries:
        msg = f"el directorio de datos crudos está vacío: {raw_dir}"
        raise ValueError(msg)
    return RawManifest(source=source, files=tuple(entries.values()))


def write_manifest(manifest: RawManifest, path: Path, *, overwrite: bool = False) -> None:
    """Escribe el manifiesto como JSON UTF-8 (indentado, con salto de línea final).

    Args:
        manifest: manifiesto a escribir.
        path: ruta de destino (`data/raw_manifest.json`); se crean los directorios faltantes.
        overwrite: si es `False`, falla cuando el archivo ya existe.

    Raises:
        FileExistsError: si el archivo existe y `overwrite` es `False`.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(manifest.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n"
    with path.open("w" if overwrite else "x", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def read_manifest(path: Path) -> RawManifest:
    """Lee y valida un manifiesto.

    Args:
        path: ruta al JSON.

    Returns:
        Manifiesto validado.

    Raises:
        FileNotFoundError: si el archivo no existe.
        pydantic.ValidationError: si el contenido no cumple el esquema.
    """
    return RawManifest.model_validate_json(path.read_text(encoding="utf-8"))


def diff_manifest(expected: RawManifest, actual: RawManifest) -> ManifestDiff:
    """Compara dos manifiestos por ruta, tamaño y hash (función pura).

    Args:
        expected: manifiesto registrado.
        actual: manifiesto del estado actual.

    Returns:
        Rutas faltantes, sobrantes y modificadas, cada grupo ordenado.
    """
    return _diff_entries({e.path: e for e in expected.files}, {e.path: e for e in actual.files})


def _diff_entries(
    expected: dict[str, ManifestEntry], actual: dict[str, ManifestEntry]
) -> ManifestDiff:
    common = expected.keys() & actual.keys()
    return ManifestDiff(
        missing=tuple(sorted(expected.keys() - actual.keys())),
        extra=tuple(sorted(actual.keys() - expected.keys())),
        modified=tuple(sorted(p for p in common if expected[p] != actual[p])),
    )


def verify_raw(raw_dir: Path, manifest: RawManifest) -> ManifestDiff:
    """Compara el contenido actual de `raw_dir` con el manifiesto registrado.

    Args:
        raw_dir: directorio de datos crudos.
        manifest: manifiesto registrado.

    Returns:
        Diferencias encontradas (si `raw_dir` no existe, todo figura como faltante).
    """
    return _diff_entries({e.path: e for e in manifest.files}, _scan(raw_dir))


def assert_raw_unchanged(raw_dir: Path, manifest_path: Path) -> None:
    """Falla si `raw_dir` no coincide exactamente con el manifiesto.

    Args:
        raw_dir: directorio de datos crudos.
        manifest_path: ruta a `raw_manifest.json`.

    Raises:
        RawDataIntegrityError: si hay archivos faltantes, sobrantes o modificados.
        FileNotFoundError: si el manifiesto no existe.
    """
    diff = verify_raw(raw_dir, read_manifest(manifest_path))
    if not diff.ok:
        msg = f"{raw_dir} no coincide con {manifest_path}:\n{diff.describe()}"
        raise RawDataIntegrityError(msg)


def extract_raw_archive(archive: Path, raw_dir: Path) -> SourceArchive:
    """Puebla `raw_dir` desde un `.zip` y deja los archivos en solo lectura.

    Se valida cada ruta del zip antes de escribir nada, de modo que un zip malicioso no deja
    archivos a medio extraer.

    Args:
        archive: ruta al `.zip` entregado.
        raw_dir: directorio de destino (`data/00_raw/`); debe no existir o estar vacío.

    Returns:
        Procedencia (nombre y SHA-256 del zip) para registrar en el manifiesto.

    Raises:
        FileExistsError: si `raw_dir` ya contiene algo (nunca se sobrescriben datos crudos).
        ValueError: si alguna ruta del zip es insegura o apunta fuera de `raw_dir`.
    """
    if raw_dir.exists() and any(raw_dir.iterdir()):
        msg = f"{raw_dir} no está vacío: los datos crudos no se sobrescriben"
        raise FileExistsError(msg)
    source = SourceArchive(name=archive.name, sha256=sha256_file(archive))
    with zipfile.ZipFile(archive) as zf:
        members = [info for info in zf.infolist() if not info.is_dir()]
        for info in members:
            try:
                _check_safe_relative(info.filename)
            except ValueError as exc:
                msg = f"el zip contiene una ruta que apunta fuera de {raw_dir}: {info.filename!r}"
                raise ValueError(msg) from exc
        for info in members:
            dest = raw_dir / info.filename
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, dest.open("xb") as dst:
                shutil.copyfileobj(src, dst, _CHUNK_BYTES)
            os.chmod(dest, stat.S_IREAD)
    return source


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--root", type=Path, default=None, help="raíz del repositorio (por defecto, se busca)"
    )
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.io.manifest",
        description="Manifiesto SHA-256 de data/00_raw (PLAN §3.4).",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    extract = sub.add_parser(
        "extract", parents=[common], help="extrae el zip a data/00_raw y crea el manifiesto"
    )
    extract.add_argument("archive", type=Path, help="ruta al .zip entregado")
    build = sub.add_parser("build", parents=[common], help="(re)genera el manifiesto")
    build.add_argument("--force", action="store_true", help="sobrescribe un manifiesto existente")
    sub.add_parser("verify", parents=[common], help="verifica data/00_raw contra el manifiesto")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos.

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si todo está bien, 1 si hay un error o diferencias.
    """
    args = _build_parser().parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    config = load_project_config(root / "configs" / "project.yaml")
    raw_dir = config.paths.resolve("raw", root)
    manifest_path = config.paths.resolve("raw_manifest", root)
    try:
        if args.command == "extract":
            source = extract_raw_archive(args.archive, raw_dir)
            manifest = build_manifest(raw_dir, source=source)
            write_manifest(manifest, manifest_path)
            n_files = len(manifest.files)
            print(f"extraídos {n_files} archivos a {raw_dir}; manifiesto en {manifest_path}")
        elif args.command == "build":
            if manifest_path.exists() and not args.force:
                msg = f"{manifest_path} ya existe; usa --force para regenerarlo"
                raise FileExistsError(msg)
            previous = read_manifest(manifest_path).source if manifest_path.exists() else None
            manifest = build_manifest(raw_dir, source=previous)
            write_manifest(manifest, manifest_path, overwrite=True)
            print(f"manifiesto con {len(manifest.files)} archivos en {manifest_path}")
        else:
            if not manifest_path.is_file():
                msg = f"{manifest_path} no existe; créalo con `make raw` o `make manifest`"
                raise FileNotFoundError(msg)
            manifest = read_manifest(manifest_path)
            diff = verify_raw(raw_dir, manifest)
            if not diff.ok:
                print(
                    f"{raw_dir} NO coincide con el manifiesto:\n{diff.describe()}", file=sys.stderr
                )
                return 1
            print(f"OK: {len(manifest.files)} archivos de {raw_dir} coinciden con el manifiesto")
    except (FileExistsError, FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
