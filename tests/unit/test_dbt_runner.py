"""Runner de dbt: rutas de silver y gold por variables de entorno (tarea 2.3)."""

import os
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any, ClassVar

import pytest

from minetwin.io.dbt_runner import (
    DBT_COMMAND,
    GOLD_DUCKDB_NAME,
    dbt_env,
    main,
    manifest_is_stale,
    run_dbt,
)

ENV_KEYS = ("MINETWIN_SILVER_DIR", "MINETWIN_GOLD_DIR")


class FakeRun:
    """Doble de `subprocess.run`: registra los argumentos de dbt, el entorno y el cwd."""

    calls: ClassVar[list[list[str]]] = []
    envs: ClassVar[list[dict[str, str]]] = []
    cwds: ClassVar[list[Path]] = []
    returncode = 0

    @classmethod
    def run(cls, cmd: Sequence[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        assert tuple(cmd[: len(DBT_COMMAND)]) == DBT_COMMAND
        cls.calls.append(list(cmd[len(DBT_COMMAND) :]))
        cls.envs.append(dict(kwargs["env"]))
        cls.cwds.append(Path(kwargs["cwd"]))
        return subprocess.CompletedProcess(list(cmd), cls.returncode)


@pytest.fixture
def fake_run(monkeypatch: pytest.MonkeyPatch) -> type[FakeRun]:
    FakeRun.calls = []
    FakeRun.envs = []
    FakeRun.cwds = []
    FakeRun.returncode = 0
    monkeypatch.setattr(subprocess, "run", FakeRun.run)
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    return FakeRun


def test_gold_duckdb_name() -> None:
    assert GOLD_DUCKDB_NAME == "gold.duckdb"


def test_dbt_env_returns_absolute_posix_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    env = dbt_env(Path("data") / "02_silver", Path("data") / "03_gold")
    assert env == {
        "MINETWIN_SILVER_DIR": (tmp_path / "data" / "02_silver").resolve().as_posix(),
        "MINETWIN_GOLD_DIR": (tmp_path / "data" / "03_gold").resolve().as_posix(),
    }
    assert all("\\" not in v for v in env.values())


def test_run_dbt_passes_paths_in_child_environment(tmp_path: Path, fake_run: type[FakeRun]) -> None:
    silver, gold = tmp_path / "s", tmp_path / "g"
    assert run_dbt(["build"], project_dir=tmp_path, silver_dir=silver, gold_dir=gold)
    (env,) = fake_run.envs
    assert env["MINETWIN_SILVER_DIR"] == silver.resolve().as_posix()
    assert env["MINETWIN_GOLD_DIR"] == gold.resolve().as_posix()
    assert "PATH" in env or "Path" in env  # hereda el entorno del proceso
    assert all(k not in os.environ for k in ENV_KEYS)  # el proceso actual no cambia
    assert fake_run.cwds == [tmp_path]


def test_run_dbt_passes_project_and_profiles_dir(tmp_path: Path, fake_run: type[FakeRun]) -> None:
    run_dbt(["build"], project_dir=tmp_path, silver_dir=tmp_path, gold_dir=tmp_path / "g")
    run_dbt(
        ["parse"],
        project_dir=tmp_path,
        silver_dir=tmp_path,
        gold_dir=tmp_path / "g",
        target_path=tmp_path / "t",
    )
    first, second = fake_run.calls
    assert first == ["build", "--project-dir", str(tmp_path), "--profiles-dir", str(tmp_path)]
    assert second[0] == "parse"
    assert second[-2:] == ["--target-path", str(tmp_path / "t")]


def test_run_dbt_returns_failure(tmp_path: Path, fake_run: type[FakeRun]) -> None:
    fake_run.returncode = 1
    gold = tmp_path / "g"
    assert not run_dbt(["build"], project_dir=tmp_path, silver_dir=tmp_path, gold_dir=gold)


def test_run_dbt_does_not_create_gold_dir(tmp_path: Path, fake_run: type[FakeRun]) -> None:
    # `dbt parse` corre al cargar Dagster, donde data/ puede no admitir escritura (docker, CI).
    gold = tmp_path / "a" / "03_gold"
    run_dbt(["parse"], project_dir=tmp_path, silver_dir=tmp_path, gold_dir=gold)
    assert not gold.exists()


def test_dbt_command_runs_dbt_cli() -> None:
    result = subprocess.run([*DBT_COMMAND, "--version"], capture_output=True, check=False)
    assert result.returncode == 0
    assert b"duckdb" in result.stdout


def _project(root: Path) -> Path:
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "configs").mkdir()
    repo = Path(__file__).resolve().parents[2]
    (root / "configs" / "project.yaml").write_text(
        (repo / "configs" / "project.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    return root


def test_main_uses_project_layers(tmp_path: Path, fake_run: type[FakeRun]) -> None:
    root = _project(tmp_path)
    assert main(["--root", str(root), "build", "--select", "domain_stats"]) == 0
    (args,) = fake_run.calls
    assert args[:3] == ["build", "--select", "domain_stats"]
    assert args[args.index("--project-dir") + 1] == str(root / "dbt")
    (env,) = fake_run.envs
    assert env["MINETWIN_GOLD_DIR"] == (root / "data" / "03_gold").resolve().as_posix()
    assert (root / "data" / "03_gold").is_dir()  # build escribe gold.duckdb ahí


def test_main_returns_one_on_failure(tmp_path: Path, fake_run: type[FakeRun]) -> None:
    fake_run.returncode = 2
    assert main(["--root", str(_project(tmp_path)), "build"]) == 1


def _dbt_project(root: Path) -> Path:
    (root / "models").mkdir(parents=True)
    (root / "dbt_project.yml").write_text("name: x\n", encoding="utf-8")
    (root / "models" / "a.sql").write_text("select 1\n", encoding="utf-8")
    return root


def test_manifest_is_stale_when_missing(tmp_path: Path) -> None:
    project = _dbt_project(tmp_path)
    assert manifest_is_stale(project, project / "target" / "manifest.json")


def test_manifest_is_fresh_when_newer_than_sources(tmp_path: Path) -> None:
    project = _dbt_project(tmp_path)
    manifest = project / "target" / "manifest.json"
    manifest.parent.mkdir()
    manifest.write_text("{}", encoding="utf-8")
    os.utime(project / "models" / "a.sql", (1_000, 1_000))
    os.utime(project / "dbt_project.yml", (1_000, 1_000))
    assert not manifest_is_stale(project, manifest)


def test_manifest_is_stale_when_a_model_changed(tmp_path: Path) -> None:
    project = _dbt_project(tmp_path)
    manifest = project / "target" / "manifest.json"
    manifest.parent.mkdir()
    manifest.write_text("{}", encoding="utf-8")
    os.utime(manifest, (1_000, 1_000))
    assert manifest_is_stale(project, manifest)


def test_manifest_ignores_files_under_target(tmp_path: Path) -> None:
    project = _dbt_project(tmp_path)
    manifest = project / "target" / "manifest.json"
    manifest.parent.mkdir()
    manifest.write_text("{}", encoding="utf-8")
    for f in (project / "models" / "a.sql", project / "dbt_project.yml"):
        os.utime(f, (1_000, 1_000))
    (project / "target" / "run_results.sql").write_text("x", encoding="utf-8")
    assert not manifest_is_stale(project, manifest)


def test_run_dbt_resolves_relative_paths(
    tmp_path: Path, fake_run: type[FakeRun], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "dbt").mkdir()
    run_dbt(
        ["build"],
        project_dir=Path("dbt"),
        silver_dir=Path("s"),
        gold_dir=Path("g"),
        target_path=Path("t"),
    )
    (args,) = fake_run.calls
    assert args[args.index("--project-dir") + 1] == str(tmp_path / "dbt")
    assert args[args.index("--target-path") + 1] == str(tmp_path / "t")
    assert fake_run.cwds == [tmp_path / "dbt"]
