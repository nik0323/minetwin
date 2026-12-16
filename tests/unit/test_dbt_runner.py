"""Runner de dbt: rutas de silver y gold por variables de entorno (tarea 2.3)."""

import os
from pathlib import Path
from typing import ClassVar

import pytest

from minetwin.io import dbt_runner
from minetwin.io.dbt_runner import GOLD_DUCKDB_NAME, dbt_env, main, run_dbt

ENV_KEYS = ("MINETWIN_SILVER_DIR", "MINETWIN_GOLD_DIR")


class FakeResult:
    def __init__(self, success: bool) -> None:
        self.success = success


class FakeRunner:
    """Doble de `dbtRunner`: registra los argumentos y el entorno visto durante `invoke`."""

    calls: ClassVar[list[list[str]]] = []
    seen_env: ClassVar[list[dict[str, str | None]]] = []
    success = True

    def invoke(self, args: list[str]) -> FakeResult:
        FakeRunner.calls.append(list(args))
        FakeRunner.seen_env.append({k: os.environ.get(k) for k in ENV_KEYS})
        return FakeResult(FakeRunner.success)


@pytest.fixture
def fake_runner(monkeypatch: pytest.MonkeyPatch) -> type[FakeRunner]:
    FakeRunner.calls = []
    FakeRunner.seen_env = []
    FakeRunner.success = True
    monkeypatch.setattr(dbt_runner, "dbtRunner", FakeRunner)
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    return FakeRunner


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


def test_run_dbt_restores_environment(tmp_path: Path, fake_runner: type[FakeRunner]) -> None:
    silver, gold = tmp_path / "s", tmp_path / "g"
    assert run_dbt(["build"], project_dir=tmp_path, silver_dir=silver, gold_dir=gold)
    assert fake_runner.seen_env == [
        {
            "MINETWIN_SILVER_DIR": silver.resolve().as_posix(),
            "MINETWIN_GOLD_DIR": gold.resolve().as_posix(),
        }
    ]
    assert all(k not in os.environ for k in ENV_KEYS)


def test_run_dbt_restores_previous_values(
    tmp_path: Path, fake_runner: type[FakeRunner], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MINETWIN_GOLD_DIR", "antes")
    run_dbt(["build"], project_dir=tmp_path, silver_dir=tmp_path, gold_dir=tmp_path / "g")
    assert os.environ["MINETWIN_GOLD_DIR"] == "antes"


def test_run_dbt_passes_project_and_profiles_dir(
    tmp_path: Path, fake_runner: type[FakeRunner]
) -> None:
    run_dbt(["build"], project_dir=tmp_path, silver_dir=tmp_path, gold_dir=tmp_path / "g")
    run_dbt(
        ["parse"],
        project_dir=tmp_path,
        silver_dir=tmp_path,
        gold_dir=tmp_path / "g",
        target_path=tmp_path / "t",
    )
    first, second = fake_runner.calls
    assert first == ["build", "--project-dir", str(tmp_path), "--profiles-dir", str(tmp_path)]
    assert second[0] == "parse"
    assert second[-2:] == ["--target-path", str(tmp_path / "t")]


def test_run_dbt_returns_failure(tmp_path: Path, fake_runner: type[FakeRunner]) -> None:
    fake_runner.success = False
    gold = tmp_path / "g"
    assert not run_dbt(["build"], project_dir=tmp_path, silver_dir=tmp_path, gold_dir=gold)


def test_run_dbt_creates_gold_dir(tmp_path: Path, fake_runner: type[FakeRunner]) -> None:
    gold = tmp_path / "a" / "03_gold"
    run_dbt(["build"], project_dir=tmp_path, silver_dir=tmp_path, gold_dir=gold)
    assert gold.is_dir()


def _project(root: Path) -> Path:
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "configs").mkdir()
    repo = Path(__file__).resolve().parents[2]
    (root / "configs" / "project.yaml").write_text(
        (repo / "configs" / "project.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    return root


def test_main_uses_project_layers(tmp_path: Path, fake_runner: type[FakeRunner]) -> None:
    root = _project(tmp_path)
    assert main(["--root", str(root), "build", "--select", "domain_stats"]) == 0
    (args,) = fake_runner.calls
    assert args[:3] == ["build", "--select", "domain_stats"]
    assert args[args.index("--project-dir") + 1] == str(root / "dbt")
    (env,) = fake_runner.seen_env
    assert env["MINETWIN_GOLD_DIR"] == (root / "data" / "03_gold").resolve().as_posix()


def test_main_returns_one_on_failure(tmp_path: Path, fake_runner: type[FakeRunner]) -> None:
    fake_runner.success = False
    assert main(["--root", str(_project(tmp_path)), "build"]) == 1
