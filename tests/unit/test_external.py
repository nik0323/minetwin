"""Pruebas de la descarga y el registro de fuentes externas (`minetwin.io.external`)."""

import hashlib
import json
from datetime import date
from pathlib import Path

import pytest

from minetwin.config import ExternalSource
from minetwin.io.external import (
    MANIFEST_NAME,
    download_sources,
    main,
    require_external,
    verify_external,
)

SOURCES = (
    ExternalSource(name="a", url="https://example.org/a.zip", filename="a.zip", citation="A"),
    ExternalSource(name="b", url="https://example.org/b.xlsx", filename="b.xlsx", citation="B"),
)
TODAY = date(2026, 12, 17)


class FakeFetch:
    """Devuelve el contenido según la URL y cuenta las llamadas."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.calls.append(url)
        return b"abc" if url.endswith("a.zip") else b"xyz"


def test_download_writes_files_and_manifest(tmp_path: Path) -> None:
    manifest = download_sources(SOURCES, tmp_path, fetch=FakeFetch(), today=TODAY)
    assert (tmp_path / "a.zip").read_bytes() == b"abc"
    assert manifest["a"] == {
        "url": "https://example.org/a.zip",
        "filename": "a.zip",
        "sha256": hashlib.sha256(b"abc").hexdigest(),
        "downloaded": "2026-12-17",
    }
    on_disk = json.loads((tmp_path / MANIFEST_NAME).read_text(encoding="utf-8"))
    assert on_disk == manifest


def test_download_skips_matching_file(tmp_path: Path) -> None:
    download_sources(SOURCES, tmp_path, fetch=FakeFetch(), today=TODAY)
    fetch = FakeFetch()
    manifest = download_sources(SOURCES, tmp_path, fetch=fetch, today=date(2027, 1, 1))
    assert fetch.calls == []
    assert manifest["a"]["downloaded"] == "2026-12-17"


def test_download_replaces_modified_file(tmp_path: Path) -> None:
    download_sources(SOURCES, tmp_path, fetch=FakeFetch(), today=TODAY)
    (tmp_path / "a.zip").write_bytes(b"tampered")
    fetch = FakeFetch()
    download_sources(SOURCES, tmp_path, fetch=fetch, today=TODAY)
    assert fetch.calls == ["https://example.org/a.zip"]
    assert (tmp_path / "a.zip").read_bytes() == b"abc"


def test_verify_reports_modified_and_missing(tmp_path: Path) -> None:
    download_sources(SOURCES, tmp_path, fetch=FakeFetch(), today=TODAY)
    assert verify_external(tmp_path) == []
    (tmp_path / "a.zip").write_bytes(b"tampered")
    (tmp_path / "b.xlsx").unlink()
    assert verify_external(tmp_path) == ["a", "b"]


def test_verify_without_manifest_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make external"):
        verify_external(tmp_path)


def test_require_external_returns_paths(tmp_path: Path) -> None:
    download_sources(SOURCES, tmp_path, fetch=FakeFetch(), today=TODAY)
    assert require_external(tmp_path, ["b"]) == {"b": tmp_path / "b.xlsx"}


def test_require_external_names_missing_source(tmp_path: Path) -> None:
    download_sources(SOURCES[:1], tmp_path, fetch=FakeFetch(), today=TODAY)
    with pytest.raises(FileNotFoundError, match="'b'"):
        require_external(tmp_path, ["a", "b"])


def test_require_external_names_deleted_file(tmp_path: Path) -> None:
    download_sources(SOURCES, tmp_path, fetch=FakeFetch(), today=TODAY)
    (tmp_path / "a.zip").unlink()
    with pytest.raises(FileNotFoundError, match="'a'"):
        require_external(tmp_path, ["a"])


def test_require_external_names_modified_source(tmp_path: Path) -> None:
    download_sources(SOURCES, tmp_path, fetch=FakeFetch(), today=TODAY)
    (tmp_path / "b.xlsx").write_bytes(b"otro")
    with pytest.raises(ValueError, match="'b'"):
        require_external(tmp_path, ["a", "b"])


def _repo(tmp_path: Path) -> Path:
    configs = tmp_path / "configs"
    configs.mkdir()
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (configs / "project.yaml").write_text(
        "name: t\nseed: 1\ncrs: null\npaths:\n  raw: data/00_raw\n  bronze: data/01_bronze\n"
        "  silver: data/02_silver\n  gold: data/03_gold\n  models: data/04_models\n"
        "  quarantine: data/quarantine\n  public: data/public\n  reports: reports\n"
        "  raw_manifest: data/raw_manifest.json\nlogging:\n  level: INFO\n  format: console\n",
        encoding="utf-8",
    )
    return tmp_path


def test_main_verify_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _repo(tmp_path)
    assert main(["verify", "--root", str(root)]) == 1
    ext = root / "data" / "external"
    download_sources(SOURCES, ext, fetch=FakeFetch(), today=TODAY)
    assert main(["verify", "--root", str(root)]) == 0
    (ext / "a.zip").write_bytes(b"tampered")
    assert main(["verify", "--root", str(root)]) == 1
    assert "a" in capsys.readouterr().err
