"""Cada etapa de `dvc.yaml` corre sola con lo que declara, y `dvc repro` rehace gold (7.3)."""

import functools
import importlib
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

import minetwin.config as config
from minetwin.io.dvc_pipeline import DVC_FILE, Stage, stages
from tests.fixtures.pipeline import ROOT, make_project
from tests.fixtures.public_sources import register_fake_prices

LOADERS = [n for n in vars(config) if n.startswith("load_") and n.endswith("_config")]


class Reads:
    """Anota qué parámetros de primer nivel usa el código de cada archivo de `configs/`."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.keys: dict[str, set[str]] = {}
        self._file: dict[int, str] = {}
        self._alive: list[object] = []  # evita que se reutilice un `id`
        base = config._FrozenModel
        original = base.__getattribute__

        def spy(model: Any, name: str) -> Any:
            file = self._file.get(id(model))
            if file is not None and name in type(model).model_fields:
                self.keys[file].add(name)
            return original(model, name)

        copy = base.model_copy

        def followed(model: Any, **changes: Any) -> Any:
            copied = copy(model, **changes)
            if id(model) in self._file:
                self._follow(copied, self._file[id(model)])
            return copied

        monkeypatch.setattr(base, "__getattribute__", spy)
        monkeypatch.setattr(base, "model_copy", followed)
        self.loaders = {n: self._wrap(getattr(config, n)) for n in LOADERS}

    def _follow(self, model: object, file: str) -> None:
        self._alive.append(model)
        self._file[id(model)] = file

    def _wrap(self, load: Any) -> Any:
        @functools.wraps(load)
        def wrapped(path: Path) -> Any:
            model = load(path)
            self._follow(model, Path(path).stem)
            self.keys.setdefault(Path(path).stem, set())
            return model

        return wrapped


def _project(root: Path) -> Path:
    make_project(root)
    prices = config.load_prices_config(root / "configs" / "prices.yaml")
    register_fake_prices(root / "data" / "external", prices)
    return root


def _copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        shutil.copytree(source, target, copy_function=shutil.copyfile)
    else:
        shutil.copyfile(source, target)


def _isolated(stage: Stage, project: Path, folder: Path) -> Path:
    """Carpeta con los `configs/*.yaml` y solo las entradas que declara la etapa."""
    folder.mkdir()
    (folder / "pyproject.toml").write_text("", encoding="utf-8")
    for path in (project / "configs").glob("*.yaml"):
        _copy(path, folder / "configs" / path.name)
    for dep in stage.deps:
        source = project / dep if (project / dep).exists() else ROOT / dep
        _copy(source, folder / dep)
    return folder


def _files(folder: Path) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}


def test_each_stage_declares_all_it_reads_and_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    reads = Reads(monkeypatch)
    for stage in stages(ROOT):
        folder = _isolated(stage, project, tmp_path / f"solo_{stage.name}")
        before = _files(folder)
        module = importlib.import_module(stage.module)
        # Los cargadores pueden venir de otro módulo de la etapa (`load_pit_project`).
        for path in ROOT.glob("src/minetwin/**/*.py"):
            name = ".".join(path.relative_to(ROOT / "src").with_suffix("").parts)
            for loader in LOADERS:
                target = sys.modules.get(name)
                if target is not None and target is not config and hasattr(target, loader):
                    monkeypatch.setattr(target, loader, reads.loaders[loader])
        reads.keys.clear()
        assert module.main(["--root", str(folder), *stage.args.split()]) == 0, stage.name

        written = {f for f in _files(folder) - before if f.startswith(("data/", "reports/"))}
        for out in stage.outs:
            assert (folder / out).exists(), f"{stage.name} no escribió {out}"
            _copy(folder / out, project / out)
        loose = {w for w in written if not w.startswith(stage.outs)}
        assert not loose, f"{stage.name} escribe sin declarar: {loose}"

        for file, used in reads.keys.items():
            used -= {"paths"}  # las rutas ya están en `deps` y `outs`
            declared = set(stage.params.get(file, ()))
            if file in stage.params and not declared:
                continue  # el archivo completo
            assert used <= declared, f"{stage.name} usa {used - declared} de {file}.yaml"
            # Si una clave declarada no se lee, los datos sintéticos no recorren esa rama y otra
            # clave olvidada en ella pasaría sin aviso: ahí se declara el archivo completo.
            unread = declared - used
            assert not unread, f"{stage.name} no llegó a leer {unread} de {file}.yaml"


@pytest.fixture
def dvc_project() -> Iterator[Path]:
    """Copia del repo con datos sintéticos, para correr DVC de verdad."""
    # Carpeta corta: con la de pytest, la caché de DVC pasa el límite de 260 caracteres de Windows.
    with tempfile.TemporaryDirectory(prefix="dvc", ignore_cleanup_errors=True) as folder:
        root = _project(Path(folder).resolve())
        for name in ("src", "dbt"):
            ignore = shutil.ignore_patterns("__pycache__", "target", "logs")
            shutil.copytree(ROOT / name, root / name, ignore=ignore)
        for name in (DVC_FILE, ".dvcignore", "raw.dvc", "external.dvc"):
            shutil.copyfile(ROOT / name, root / name)
        (root / ".dvc").mkdir()
        shutil.copyfile(ROOT / ".dvc" / "config", root / ".dvc" / "config")
        yield root


@pytest.mark.dvc
def test_dvc_repro_rebuilds_gold_and_only_what_changed(dvc_project: Path) -> None:
    root = dvc_project
    env = os.environ | {"UV_PROJECT": str(ROOT), "PYTHONUTF8": "1", "DVC_NO_ANALYTICS": "1"}
    command = os.environ["MINETWIN_DVC"].split()

    def dvc(*args: str) -> str:
        done = subprocess.run(
            [*command, *args], cwd=root, env=env, capture_output=True, encoding="utf-8", check=False
        )
        assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
        return done.stdout

    dvc("config", "core.no_scm", "true")
    dvc("commit", "--force", "raw.dvc", "external.dvc")
    assert "Running stage 'plan'" in dvc("repro")
    outs = [root / o for s in stages(root) for o in s.outs]
    assert all(o.exists() for o in outs)
    assert "Running stage" not in dvc("repro")

    # Una clave de ML no rehace la estimación.
    ml = root / "configs" / "ml.yaml"
    loaded = yaml.safe_load(ml.read_text(encoding="utf-8"))
    loaded["anomaly"]["trees"] += 1
    ml.write_text(yaml.safe_dump(loaded, allow_unicode=True), encoding="utf-8")
    again = dvc("repro")
    assert [x for x in again.splitlines() if "Running stage" in x] == ["Running stage 'ml':"]

    # Lo borrado vuelve de la caché, sin calcular.
    shutil.rmtree(root / "data" / "03_gold")
    assert "Running stage" not in dvc("repro")
    assert all(o.exists() for o in outs)
