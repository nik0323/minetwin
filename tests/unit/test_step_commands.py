"""Tests de los comandos de los pasos que antes solo corrían en Dagster (tarea 7.3)."""

from collections.abc import Callable
from pathlib import Path

import pytest

from minetwin.drillholes import merged, traces
from minetwin.io import bronze
from minetwin.silver import build, duckdb_load
from tests.fixtures.pipeline import make_project

Main = Callable[[list[str]], int]
STEPS: tuple[tuple[Main, str], ...] = (
    (bronze.main, "data/01_bronze/collar.parquet"),
    (build.main, "data/02_silver/collar.parquet"),
    (duckdb_load.main, "data/02_silver/silver.duckdb"),
    (traces.main, "data/03_gold/drillhole_traces.parquet"),
    (merged.main, "data/03_gold/intervals_merged.parquet"),
)


def test_the_steps_run_in_order_from_the_command_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_project(tmp_path)
    for main, output in STEPS:
        assert not (root / output).exists()
        assert main(["--root", str(root)]) == 0
        assert (root / output).is_file()
        capsys.readouterr().out.encode("cp1252")  # consola de Windows en español


@pytest.mark.parametrize("main", [duckdb_load.main, traces.main, merged.main])
def test_without_inputs_they_say_what_to_run(
    main: Main, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_project(tmp_path)
    assert main(["--root", str(root)]) == 1
    assert "make silver" in capsys.readouterr().err
