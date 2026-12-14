"""Pruebas del manifiesto SHA-256 de `data/00_raw/` (tarea 1.1, PLAN §3.4)."""

import hashlib
import json
import os
import stat
import zipfile
from pathlib import Path

import pytest
from pydantic import ValidationError

from minetwin.io.manifest import (
    ManifestDiff,
    ManifestEntry,
    RawDataIntegrityError,
    RawManifest,
    SourceArchive,
    assert_raw_unchanged,
    build_manifest,
    diff_manifest,
    extract_raw_archive,
    main,
    read_manifest,
    sha256_file,
    verify_raw,
    write_manifest,
)

FILES = {"a.csv": b"x,y\n1,2\n", "sub/b.csv": b"hola\n"}


def make_raw(root: Path, files: dict[str, bytes] = FILES) -> Path:
    raw = root / "00_raw"
    for rel, content in files.items():
        path = raw / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return raw


def make_zip(path: Path, files: dict[str, bytes] = FILES) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        for rel, content in files.items():
            zf.writestr(rel, content)
    return path


def make_writable(path: Path) -> None:
    os.chmod(path, stat.S_IREAD | stat.S_IWRITE)


# --- sha256_file ---------------------------------------------------------------------------------


def test_sha256_file_matches_hashlib(tmp_path: Path) -> None:
    path = tmp_path / "f.bin"
    content = os.urandom(3 * 1024 * 1024 + 7)  # > un bloque de lectura
    path.write_bytes(content)
    assert sha256_file(path) == hashlib.sha256(content).hexdigest()


# --- build_manifest ------------------------------------------------------------------------------


def test_build_manifest_lists_every_file_sorted_with_posix_paths(tmp_path: Path) -> None:
    manifest = build_manifest(make_raw(tmp_path))
    assert [e.path for e in manifest.files] == ["a.csv", "sub/b.csv"]
    entry = manifest.files[0]
    assert entry.size_bytes == len(FILES["a.csv"])
    assert entry.sha256 == hashlib.sha256(FILES["a.csv"]).hexdigest()
    assert manifest.algorithm == "sha256"
    assert manifest.source is None


def test_build_manifest_records_source_archive(tmp_path: Path) -> None:
    source = SourceArchive(name="x.zip", sha256="0" * 64)
    assert build_manifest(make_raw(tmp_path), source=source).source == source


def test_build_manifest_is_deterministic(tmp_path: Path) -> None:
    raw = make_raw(tmp_path)
    assert build_manifest(raw) == build_manifest(raw)


def test_build_manifest_rejects_missing_dir(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        build_manifest(tmp_path / "nope")


def test_build_manifest_rejects_empty_dir(tmp_path: Path) -> None:
    (tmp_path / "00_raw").mkdir()
    with pytest.raises(ValueError, match="vacío"):
        build_manifest(tmp_path / "00_raw")


# --- modelo --------------------------------------------------------------------------------------


def test_entry_rejects_bad_hash() -> None:
    with pytest.raises(ValidationError):
        ManifestEntry(path="a.csv", size_bytes=1, sha256="xyz")


def test_entry_rejects_absolute_or_escaping_path() -> None:
    for bad in ("/etc/passwd", "../a.csv", "a\\b.csv"):
        with pytest.raises(ValidationError):
            ManifestEntry(path=bad, size_bytes=1, sha256="0" * 64)


def test_manifest_rejects_duplicate_paths() -> None:
    entry = ManifestEntry(path="a.csv", size_bytes=1, sha256="0" * 64)
    with pytest.raises(ValidationError, match="duplicad"):
        RawManifest(files=(entry, entry))


# --- lectura / escritura -------------------------------------------------------------------------


def test_write_then_read_roundtrip(tmp_path: Path) -> None:
    manifest = build_manifest(
        make_raw(tmp_path), source=SourceArchive(name="x.zip", sha256="a" * 64)
    )
    path = tmp_path / "raw_manifest.json"
    write_manifest(manifest, path)
    assert read_manifest(path) == manifest
    text = path.read_text(encoding="utf-8")
    assert text.endswith("\n")
    assert json.loads(text)["schema_version"] == 1


def test_write_manifest_refuses_to_overwrite(tmp_path: Path) -> None:
    manifest = build_manifest(make_raw(tmp_path))
    path = tmp_path / "raw_manifest.json"
    write_manifest(manifest, path)
    with pytest.raises(FileExistsError):
        write_manifest(manifest, path)
    write_manifest(manifest, path, overwrite=True)


# --- diff / verify -------------------------------------------------------------------------------


def test_diff_of_identical_manifests_is_ok(tmp_path: Path) -> None:
    manifest = build_manifest(make_raw(tmp_path))
    diff = diff_manifest(manifest, manifest)
    assert diff.ok
    assert diff == ManifestDiff(missing=(), extra=(), modified=())
    assert diff.describe() == "sin diferencias"


def test_verify_detects_missing_extra_and_modified(tmp_path: Path) -> None:
    raw = make_raw(tmp_path)
    manifest = build_manifest(raw)
    (raw / "a.csv").write_bytes(b"x,y\n1,3\n")  # mismo tamaño, contenido distinto
    (raw / "sub" / "b.csv").unlink()
    (raw / "nuevo.csv").write_bytes(b"z\n")
    diff = verify_raw(raw, manifest)
    assert not diff.ok
    assert diff.modified == ("a.csv",)
    assert diff.missing == ("sub/b.csv",)
    assert diff.extra == ("nuevo.csv",)


def test_verify_on_missing_dir_reports_everything_missing(tmp_path: Path) -> None:
    manifest = build_manifest(make_raw(tmp_path))
    diff = verify_raw(tmp_path / "otro", manifest)
    assert diff.missing == ("a.csv", "sub/b.csv")


def test_assert_raw_unchanged_passes_and_fails(tmp_path: Path) -> None:
    raw = make_raw(tmp_path)
    path = tmp_path / "raw_manifest.json"
    write_manifest(build_manifest(raw), path)
    assert_raw_unchanged(raw, path)
    (raw / "a.csv").write_bytes(b"otro contenido\n")
    with pytest.raises(RawDataIntegrityError, match=r"modificados: a\.csv"):
        assert_raw_unchanged(raw, path)


# --- extract_raw_archive -------------------------------------------------------------------------


def test_extract_writes_files_read_only_and_returns_source(tmp_path: Path) -> None:
    archive = make_zip(tmp_path / "datos.zip")
    raw = tmp_path / "00_raw"
    source = extract_raw_archive(archive, raw)
    assert source == SourceArchive(name="datos.zip", sha256=sha256_file(archive))
    assert (raw / "sub" / "b.csv").read_bytes() == FILES["sub/b.csv"]
    assert not os.access(raw / "a.csv", os.W_OK)
    assert build_manifest(raw).files == build_manifest(make_raw(tmp_path / "ref")).files


def test_extract_refuses_non_empty_target(tmp_path: Path) -> None:
    archive = make_zip(tmp_path / "datos.zip")
    raw = make_raw(tmp_path)
    with pytest.raises(FileExistsError):
        extract_raw_archive(archive, raw)
    assert (raw / "a.csv").read_bytes() == FILES["a.csv"]


def test_extract_rejects_path_traversal(tmp_path: Path) -> None:
    archive = make_zip(tmp_path / "malo.zip", {"../fuera.csv": b"x\n"})
    with pytest.raises(ValueError, match="fuera"):
        extract_raw_archive(archive, tmp_path / "00_raw")
    assert not (tmp_path / "fuera.csv").exists()


# --- CLI -----------------------------------------------------------------------------------------


def write_project(root: Path) -> None:
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "configs").mkdir()
    (root / "configs" / "project.yaml").write_text(
        "name: t\nseed: 1\ncrs: null\npaths:\n"
        "  raw: data/00_raw\n  bronze: data/01_bronze\n  silver: data/02_silver\n"
        "  gold: data/03_gold\n  models: data/04_models\n  quarantine: data/quarantine\n"
        "  public: data/public\n  reports: reports\n  raw_manifest: data/raw_manifest.json\n"
        "logging:\n  level: INFO\n  format: console\n",
        encoding="utf-8",
    )


def test_cli_extract_build_verify_cycle(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_project(tmp_path)
    archive = make_zip(tmp_path / "datos.zip")
    root = ["--root", str(tmp_path)]

    assert main(["extract", str(archive), *root]) == 0
    manifest_path = tmp_path / "data" / "raw_manifest.json"
    assert read_manifest(manifest_path).source == SourceArchive(
        name="datos.zip", sha256=sha256_file(archive)
    )
    assert main(["verify", *root]) == 0
    assert "2 archivos" in capsys.readouterr().out

    raw_file = tmp_path / "data" / "00_raw" / "a.csv"
    make_writable(raw_file)
    raw_file.write_bytes(b"alterado\n")
    assert main(["verify", *root]) == 1
    assert "a.csv" in capsys.readouterr().err


def test_cli_build_refuses_overwrite_without_force(tmp_path: Path) -> None:
    write_project(tmp_path)
    make_raw(tmp_path / "data")
    root = ["--root", str(tmp_path)]
    assert main(["build", *root]) == 0
    assert main(["build", *root]) == 1
    assert main(["build", "--force", *root]) == 0


def test_cli_build_keeps_existing_source_on_force(tmp_path: Path) -> None:
    write_project(tmp_path)
    archive = make_zip(tmp_path / "datos.zip")
    root = ["--root", str(tmp_path)]
    assert main(["extract", str(archive), *root]) == 0
    assert main(["build", "--force", *root]) == 0
    manifest = read_manifest(tmp_path / "data" / "raw_manifest.json")
    assert manifest.source is not None
    assert manifest.source.name == "datos.zip"


def test_cli_verify_without_manifest_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_project(tmp_path)
    assert main(["verify", "--root", str(tmp_path)]) == 1
    assert "no existe" in capsys.readouterr().err
