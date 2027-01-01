"""Genera `dvc.yaml`: una etapa por paso del pipeline, de raw a gold (tarea 7.3, ADR-035).

DVC repite una etapa solo si cambia algo que ella declara. Las entradas, las salidas y los
parámetros de cada etapa se escriben aquí; los archivos de código salen de seguir sus `import`,
porque una lista a mano quedaría vieja al primer cambio. Un test compara el archivo versionado con
el que se genera y las dependencias con las de Dagster.

Los `__init__.py` y las versiones de las librerías (`uv.lock`) no se declaran: `dvc repro -f`
rehace todo tras actualizar una librería que cambie los cálculos.

Uso: `python -m minetwin.io.dvc_pipeline [--root RAIZ] [--check]` (`make dvc-yaml`).
"""

import argparse
import ast
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import yaml

from minetwin.block_model import resources_io
from minetwin.config import (
    find_project_root,
    load_composites_config,
    load_contrast_config,
    load_ingest_config,
    load_project_config,
    load_silver_config,
)
from minetwin.drillholes import compositing_io, merged, traces
from minetwin.economics import pit_io, plan_io, prices_io
from minetwin.geology import contrast_io, domain_validation, solids_io
from minetwin.geomet import geomet_io
from minetwin.geostats import (
    eda_io,
    ik_io,
    kriging_io,
    sgs_io,
    sgs_validation_io,
    validation_io,
    variography_io,
    variography_views,
)
from minetwin.grinding import grinding_io
from minetwin.io.dbt_runner import DBT_PROJECT_DIR_NAME, GOLD_DUCKDB_NAME
from minetwin.ml import ml_io
from minetwin.plant import plant_io
from minetwin.silver import build, duckdb_load, report
from minetwin.viz import viewer_data

DVC_FILE: Final = "dvc.yaml"
_HEADER: Final = (
    "# Generado por `make dvc-yaml` (src/minetwin/io/dvc_pipeline.py): no editar a mano.\n"
    "# `make repro` rehace solo las etapas cuyas entradas cambiaron (ADR-035).\n"
)
_ALL: Final[tuple[str, ...]] = ()
"""Todos los parámetros del archivo."""


@dataclass(frozen=True)
class Stage:
    """Un paso del pipeline.

    Attributes:
        name: nombre de la etapa.
        module: módulo que se corre (`python -m`).
        desc: qué produce.
        deps: archivos que lee, relativos a la raíz (sin contar código ni parámetros).
        outs: archivos o carpetas que escribe, relativos a la raíz.
        params: claves de primer nivel que usa de cada archivo de `configs/`; vacío = todas.
        args: argumentos del módulo.
    """

    name: str
    module: str
    desc: str
    deps: tuple[str, ...]
    outs: tuple[str, ...]
    params: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    args: str = ""


def _module_file(module: str, src: Path) -> Path | None:
    path = src / (module.replace(".", "/") + ".py")
    return path if path.is_file() else None


def _imports(path: Path) -> set[str]:
    """Nombres importados por un archivo, también los de dentro de sus funciones."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            # `from paquete import modulo` o `from modulo import nombre`.
            names |= {node.module, *(f"{node.module}.{alias.name}" for alias in node.names)}
    return names


def code_files(module: str, root: Path) -> list[str]:
    """Archivos de `src/minetwin` que usa un módulo, directa o indirectamente.

    Args:
        module: nombre completo del módulo.
        root: raíz del repositorio.

    Returns:
        Rutas relativas a `root`, ordenadas, con la del propio módulo.

    Raises:
        FileNotFoundError: si el módulo no existe.
    """
    src = root / "src"
    start = _module_file(module, src)
    if start is None:
        raise FileNotFoundError(f"no hay un archivo para el módulo {module}")
    seen, pending = {start}, [start]
    while pending:
        for name in _imports(pending.pop()):
            path = _module_file(name, src) if name.startswith("minetwin.") else None
            if path is not None and path not in seen:
                seen.add(path)
                pending.append(path)
    return sorted(p.relative_to(root).as_posix() for p in seen)


def stages(root: Path) -> tuple[Stage, ...]:
    """Etapas del pipeline, en un orden en que cada una corre después de sus entradas.

    Args:
        root: raíz del repositorio (lee `configs/` para los nombres de archivos y tablas).

    Returns:
        Etapas de raw a gold.
    """
    configs = root / "configs"
    paths = load_project_config(configs / "project.yaml").paths
    composites = load_composites_config(configs / "composites.yaml")
    ingest = load_ingest_config(configs / "ingest.yaml")
    mapping = load_silver_config(configs / "silver.yaml").domain_mapping_path(root)
    # La carpeta completa: cada actualización de precios cambia el nombre de sus archivos.
    external = paths.external.as_posix()

    def table(folder: Path, *names: str) -> tuple[str, ...]:
        return tuple(f"{folder.as_posix()}/{name}.parquet" for name in names)

    def gold(*names: str) -> tuple[str, ...]:
        return table(paths.gold, *names)

    def report_file(name: str) -> str:
        return f"{paths.reports.as_posix()}/{name}"

    bronze = table(paths.bronze, *sorted(ingest.tables))
    silver = table(paths.silver, *build.SILVER_TABLES)
    collar, survey, assay, lithology = table(paths.silver, "collar", "survey", "assay", "lithology")
    silver_db = f"{paths.silver.as_posix()}/{duckdb_load.DUCKDB_NAME}"
    gold_db = f"{paths.gold.as_posix()}/{GOLD_DUCKDB_NAME}"
    trace, merge = gold(traces.TRACES_TABLE), gold(merged.MERGED_TABLE)
    caps = gold(eda_io.CAPS_TABLE)
    lengths = {c: composites.table_name(c) for c in composites.lengths_m}
    samples = gold(composites.table_name(composites.default_length_m))
    models = gold(variography_io.MODELS_TABLE)
    blocks = gold(kriging_io.BLOCK_TABLE)
    zarr = (f"{paths.gold.as_posix()}/{sgs_io.ZARR_NAME}",)
    classes = gold(resources_io.CLASS_TABLE)
    collars = gold(viewer_data.COLLARS_TABLE)
    pit_deps = (*blocks, *zarr, *classes, *gold(geomet_io.BLOCK_TABLE), *collars, *merge)
    pit_params: dict[str, tuple[str, ...]] = {
        "project": ("seed",),
        "kriging": ("block_size_m", "variable"),
        "economics": _ALL,
        "geomet": ("penalty", "recovery"),
        "contrast": ("cutoff_gpt",),
        "densities": ("densities",),
        "solids": ("pad_m",),
    }
    seed: dict[str, tuple[str, ...]] = {"project": ("seed",)}
    block_params: dict[str, tuple[str, ...]] = {
        "composites": ("default_length_m",),
        "kriging": _ALL,
    }
    return (
        Stage(
            "bronze",
            "minetwin.io.bronze",
            "CSV crudos a Parquet, sin cambiar valores.",
            (paths.raw.as_posix(), paths.raw_manifest.as_posix()),
            bronze,
            {"ingest": _ALL},
        ),
        Stage(
            "silver",
            "minetwin.silver.build",
            "Reglas de calidad Q1–Q15, dominios y cuarentena.",
            (*bronze, mapping.relative_to(root).as_posix()),
            silver,
            {"silver": _ALL},
        ),
        Stage(
            "silver_duckdb",
            "minetwin.silver.duckdb_load",
            "Tablas silver en una base DuckDB, para dbt.",
            silver,
            (silver_db,),
        ),
        Stage(
            "quality",
            "minetwin.silver.report",
            "Reporte de calidad de datos.",
            (*bronze, *silver),
            (report_file(report.REPORT_NAME),),
            {"silver": _ALL},
        ),
        Stage(
            "traces",
            "minetwin.drillholes.traces",
            "Trazas de los sondajes por curvatura mínima.",
            (collar, survey),
            trace,
        ),
        Stage(
            "intervals",
            "minetwin.drillholes.merged",
            "Ensayos y litología en los mismos tramos, con coordenadas.",
            (collar, assay, lithology, *trace),
            merge,
            {"silver": ("interval_tolerance_m", "suspect_collars")},
        ),
        Stage(
            "dbt",
            "minetwin.io.dbt_runner",
            "Modelos gold tabulares y sus tests.",
            (
                silver_db,
                *trace,
                *merge,
                *(
                    f"{DBT_PROJECT_DIR_NAME}/{name}"
                    for name in ("dbt_project.yml", "macros", "models", "profiles.yml", "tests")
                ),
            ),
            (gold_db,),
            args="build",
        ),
        Stage(
            "eda",
            "minetwin.geostats.eda_io",
            "Estadísticas por dominio, desagrupamiento y topes.",
            merge,
            (*gold(eda_io.STATS_TABLE), *caps, report_file(eda_io.REPORT_NAME)),
            {"eda": _ALL, "silver": ("au_detection_limit_ppb",)},
        ),
        Stage(
            "contrast",
            "minetwin.geology.contrast_io",
            "Contraste con depósitos públicos (USGS).",
            (
                *merge,
                *caps,
                external,
                load_contrast_config(configs / "contrast.yaml").au_skarn_csv.as_posix(),
            ),
            (*gold(contrast_io.POSITIONS_TABLE), report_file(contrast_io.REPORT_NAME)),
            {
                "contrast": _ALL,
                "eda": ("censored", "declustering", "min_samples"),
                "silver": ("au_detection_limit_ppb",),
            },
        ),
        Stage(
            "prices",
            "minetwin.economics.prices_io",
            "Serie mensual de precios de Au y Ag, desde las planillas ya descargadas.",
            (external,),
            (*gold(*prices_io.TABLES), report_file(prices_io.REPORT_NAME)),
            {"prices": _ALL, "economics": ("revenue", "sensitivity")},
            args="build",
        ),
        Stage(
            "viewer",
            "minetwin.viz.viewer_data",
            "Tramos y collares para el 3D de la web.",
            (*merge, *trace, gold_db),
            (*gold(viewer_data.SEGMENTS_TABLE), *collars),
        ),
        Stage(
            "domains",
            "minetwin.geology.domain_validation",
            "Contactos entre dominios y estadísticas de ley.",
            merge,
            (*gold(*domain_validation.TABLES), report_file(domain_validation.REPORT_NAME)),
            {
                "domains": _ALL,
                "eda": ("censored",),
                "silver": ("au_detection_limit_ppb", "interval_tolerance_m"),
            },
        ),
        Stage(
            "solids",
            "minetwin.geology.solids_io",
            "Sólidos de dominio y celdas del modelo.",
            merge,
            (
                *gold(solids_io.TABLE, solids_io.CELLS_TABLE),
                f"{paths.gold.as_posix()}/{solids_io.SOLIDS_DIR}",
                report_file(solids_io.REPORT_NAME),
            ),
            {"project": ("seed",), "domains": ("estimation_domains",), "solids": _ALL},
        ),
        Stage(
            "composites",
            "minetwin.drillholes.compositing_io",
            "Compósitos por dominio.",
            (*merge, *trace, *caps),
            (
                *gold(*lengths.values(), compositing_io.STATS_TABLE, compositing_io.BALANCE_TABLE),
                report_file(compositing_io.REPORT_NAME),
            ),
            {
                "composites": _ALL,
                "eda": ("censored", "elements"),
                "domains": ("estimation_domains",),
                "silver": ("au_detection_limit_ppb", "interval_tolerance_m"),
            },
        ),
        Stage(
            "variography",
            "minetwin.geostats.variography_io",
            "Variogramas experimentales y modelos por dominio.",
            samples,
            (*gold(*variography_io.TABLES), report_file(variography_io.REPORT_NAME)),
            {"project": ("seed",), "composites": ("default_length_m",), "variography": _ALL},
        ),
        Stage(
            "variography_views",
            "minetwin.geostats.variography_views",
            "Variogramas por azimut y mapas verticales, para la web.",
            (*samples, *models),
            gold(*variography_views.TABLES),
            {"project": ("seed",), "composites": ("default_length_m",), "variography": _ALL},
        ),
        Stage(
            "kriging",
            "minetwin.geostats.kriging_io",
            "Modelo de bloques por kriging ordinario y simple.",
            (*samples, *models, *gold(solids_io.CELLS_TABLE)),
            (*gold(*kriging_io.TABLES), report_file(kriging_io.REPORT_NAME)),
            block_params | {"solids": ("cell_m",), "eda": ("declustering",)},
        ),
        Stage(
            "validation",
            "minetwin.geostats.validation_io",
            "Validación del modelo de bloques.",
            (*blocks, *gold(kriging_io.SUMMARY_TABLE), *samples, *models),
            (*gold(*validation_io.TABLES), report_file(validation_io.REPORT_NAME)),
            seed | block_params | {"validation": _ALL},
        ),
        Stage(
            "ik",
            "minetwin.geostats.ik_io",
            "Kriging de indicadores de la mediana.",
            (*blocks, *samples, *models),
            (*gold(*ik_io.TABLES), report_file(ik_io.REPORT_NAME)),
            block_params
            | {
                "variography": _ALL,
                "ik": _ALL,
                "eda": ("declustering",),
                "contrast": ("cutoff_gpt",),
            },
        ),
        Stage(
            "sgs",
            "minetwin.geostats.sgs_io",
            "Simulación gaussiana secuencial.",
            (*blocks, *samples, *models),
            (*zarr, *gold(*sgs_io.TABLES), report_file(sgs_io.REPORT_NAME)),
            seed
            | {
                "composites": ("default_length_m",),
                "kriging": _ALL,
                "variography": ("variable",),
                "eda": ("declustering",),
                "sgs": _ALL,
                "contrast": ("cutoff_gpt",),
            },
        ),
        Stage(
            "sgs_validation",
            "minetwin.geostats.sgs_validation_io",
            "Validación de la simulación.",
            (*blocks, *samples, *models, *gold(variography_io.EXPERIMENTAL_TABLE)),
            (*gold(*sgs_validation_io.TABLES), report_file(sgs_validation_io.REPORT_NAME)),
            seed | block_params | {"variography": _ALL, "eda": ("declustering",), "sgs": _ALL},
        ),
        Stage(
            "resources",
            "minetwin.block_model.resources_io",
            "Clasificación de recursos y curvas tonelaje-ley.",
            (*blocks, *samples, *zarr, *collars, *merge),
            (*gold(*resources_io.TABLES), report_file(resources_io.REPORT_NAME)),
            {
                "composites": ("default_length_m",),
                "kriging": ("block_size_m", "variable"),
                "densities": _ALL,
                "economics": ("pit",),
                "resources": _ALL,
                "solids": ("pad_m",),
                "contrast": ("cutoff_gpt",),
            },
        ),
        Stage(
            "geomet",
            "minetwin.geomet.geomet_io",
            "As por bloque, recuperación de Au y penalidad.",
            (*samples, *blocks, *zarr, *classes),
            (*gold(*geomet_io.TABLES), report_file(geomet_io.REPORT_NAME)),
            seed
            | block_params
            | {
                "geomet": _ALL,
                "contrast": ("cutoff_gpt",),
                "variography": _ALL,
                "eda": ("declustering",),
                "resources": ("cutoffs_gpt",),
            },
        ),
        Stage(
            "pit",
            "minetwin.economics.pit_io",
            "Valor de bloque y rajo óptimo.",
            pit_deps,
            (*gold(*pit_io.TABLES), report_file(pit_io.REPORT_NAME)),
            pit_params,
        ),
        Stage(
            "plan",
            "minetwin.economics.plan_io",
            "Rajos anidados, plan minero y distribución del VAN.",
            (*pit_deps, *gold(prices_io.PRICES_TABLE)),
            (*gold(*plan_io.TABLES), report_file(plan_io.REPORT_NAME)),
            pit_params | {"mine_plan": _ALL},
        ),
        Stage(
            "ml",
            "minetwin.ml.ml_io",
            "Casos de machine learning con validación espacial.",
            (*samples, *merge, *models),
            (*gold(*ml_io.TABLES), report_file(ml_io.REPORT_NAME)),
            {
                "project": ("seed",),
                "composites": ("default_length_m",),
                "ml": _ALL,
                "contrast": ("cutoff_gpt",),
                "kriging": ("search",),
            },
        ),
        Stage(
            "plant",
            "minetwin.plant.plant_io",
            "Sensor virtual de sílice con datos públicos de flotación, ya descargados.",
            (external,),
            (*gold(*plant_io.TABLES), report_file(plant_io.REPORT_NAME)),
            {"project": ("seed",), "plant": _ALL},
            args="build",
        ),
        Stage(
            "grinding",
            "minetwin.grinding.grinding_io",
            "Molienda y recuperación con el registro de una planta de oro, ya descargado.",
            (external,),
            (*gold(*grinding_io.TABLES), report_file(grinding_io.REPORT_NAME)),
            {"project": ("seed",), "grinding": _ALL},
            args="build",
        ),
    )


def build_pipeline(root: Path) -> dict[str, Any]:
    """Contenido de `dvc.yaml`.

    Args:
        root: raíz del repositorio.

    Returns:
        Diccionario con la forma que lee DVC.
    """
    out: dict[str, Any] = {}
    for stage in stages(root):
        entry: dict[str, Any] = {
            "desc": stage.desc,
            "cmd": f"uv run python -m {stage.module} {stage.args}".rstrip(),
            "deps": sorted({*stage.deps, *code_files(stage.module, root)}),
        }
        if stage.params:
            entry["params"] = [
                {f"configs/{name}.yaml": sorted(keys) or None}
                for name, keys in sorted(stage.params.items())
            ]
        entry["outs"] = sorted(stage.outs)
        out[stage.name] = entry
    return {"stages": out}


def render(root: Path) -> str:
    """Texto de `dvc.yaml` (determinista)."""
    body = yaml.safe_dump(build_pipeline(root), allow_unicode=True, sort_keys=False, width=100)
    return _HEADER + body


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos.

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió o está al día, 1 si `--check` lo encuentra viejo.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.io.dvc_pipeline", description="Genera dvc.yaml."
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    parser.add_argument("--check", action="store_true", help="solo revisa que esté al día")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    path, text = root / DVC_FILE, render(root)
    if args.check:
        if path.is_file() and path.read_text(encoding="utf-8") == text:
            return 0
        print(f"error: {DVC_FILE} no está al día: corre `make dvc-yaml`", file=sys.stderr)
        return 1
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"{DVC_FILE}: {len(stages(root))} etapas")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
