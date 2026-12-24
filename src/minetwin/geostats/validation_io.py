"""Validación del modelo de bloques: tablas gold y reporte (tarea 4.3).

Entradas (gold): `block_model` y `block_model_summary` (4.2), `composites_<L>m` del largo principal
y `variogram_models` (4.1). Por dominio con bloques estimados:

1. global y NN check: media y varianza del OK frente al vecino más cercano (NN) y la media
   desagrupada;
2. swath plots en X, Y y Z (OK, NN y compósitos por franja);
3. validación cruzada dejando fuera un sondaje y una plataforma (OK puntual);
4. QKNA: eficiencia y pendiente según el máximo de muestras.

Salidas: gold `validation_global`, `validation_swaths`, `validation_crossval`,
`validation_crossval_summary`, `validation_qkna` y `reports/validation.md`.
"""

import argparse
import sys
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from minetwin.config import (
    KrigingConfig,
    ValidationConfig,
    find_project_root,
    load_composites_config,
    load_kriging_config,
    load_project_config,
    load_validation_config,
)
from minetwin.geology.implicit import pad_groups
from minetwin.geostats.kriging import discretization_offsets
from minetwin.geostats.kriging_io import COORDS, domain_models, grade_prefix
from minetwin.geostats.validation import (
    CROSSVAL_METRICS,
    QKNA_COLUMNS,
    SWATH_COLUMNS,
    cross_validate,
    crossval_metrics,
    nearest_values,
    qkna_curve,
    resampled_interval,
    swath_table,
)
from minetwin.io.parquet import write_parquet_atomic
from minetwin.utils.seeds import derive_seed

GLOBAL_TABLE: Final = "validation_global"
SWATHS_TABLE: Final = "validation_swaths"
CROSSVAL_TABLE: Final = "validation_crossval"
SUMMARY_TABLE: Final = "validation_crossval_summary"
QKNA_TABLE: Final = "validation_qkna"
TABLES: Final = (GLOBAL_TABLE, SWATHS_TABLE, CROSSVAL_TABLE, SUMMARY_TABLE, QKNA_TABLE)
REPORT_NAME: Final = "validation.md"
DISCLAIMER: Final = "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"
GLOBAL_COLUMNS: Final = (
    "domain",
    "blocks",
    "ok_mean",
    "nn_mean",
    "declustered_mean",
    "difference",
    "difference_low",
    "difference_high",
    "ok_variance",
    "nn_variance",
    "variance_ratio",
)
"""Global por dominio: bloques estimados, medias OK, NN y desagrupada (unidad de la ley),
diferencia relativa OK / NN con su P5 y P95 por muestreo de plataformas, varianzas de los bloques OK
y NN (unidad²) y su razón."""
CROSSVAL_COLUMNS: Final = (
    "domain",
    "scheme",
    "hole_id",
    "depth_from",
    "x_mid",
    "y_mid",
    "z_mid",
    "true",
    "estimate",
    "variance",
    "n_samples",
    "group_mean",
)
SCHEME_LABELS: Final = {"hole": "sondaje", "pad": "plataforma"}
AXES: Final = ("x", "y", "z")


@dataclass(frozen=True)
class ValidationResult:
    """Tablas de la validación del modelo.

    Attributes:
        global_check: `GLOBAL_COLUMNS` por dominio.
        swaths: `SWATH_COLUMNS` con `domain` y `axis`.
        crossval: `CROSSVAL_COLUMNS`, un compósito por fila y esquema.
        crossval_summary: `CROSSVAL_METRICS` por dominio y esquema.
        qkna: `QKNA_COLUMNS` con `domain`.
    """

    global_check: pd.DataFrame
    swaths: pd.DataFrame
    crossval: pd.DataFrame
    crossval_summary: pd.DataFrame
    qkna: pd.DataFrame


def _groups(data: pd.DataFrame, scheme: str, pad_m: float) -> np.ndarray:
    labels = data["hole_id"] if scheme == "hole" else pad_groups(data, pad_m)
    return pd.factorize(np.asarray(labels))[0].astype(np.int64)


def build_validation(
    blocks: pd.DataFrame,
    summary: pd.DataFrame,
    composites: pd.DataFrame,
    models: pd.DataFrame,
    kriging: KrigingConfig,
    config: ValidationConfig,
    seed: int,
) -> ValidationResult:
    """Valida el modelo de bloques por dominio.

    Args:
        blocks: gold `block_model`.
        summary: gold `block_model_summary` (media desagrupada).
        composites: compósitos del largo principal (se usan los estimables con ley).
        models: gold `variogram_models`.
        kriging: `configs/kriging.yaml` (variable, vecindario y discretización).
        config: `configs/validation.yaml`.
        seed: semilla del proyecto (muestra de bloques del QKNA y sorteo de plataformas, por
            dominio).

    Returns:
        Tablas de la validación (vacías con sus columnas si no hay bloques estimados).
    """
    variable = kriging.variable
    ok_column = f"{grade_prefix(variable)}_ok"
    usable = composites[composites["estimable"] & composites[variable].notna()]
    fitted = domain_models(models, variable)
    declustered = summary.set_index("domain")["declustered_mean"]
    offsets = discretization_offsets(kriging.block_size_m, kriging.discretization)
    estimated = blocks[blocks[ok_column].notna()]
    global_rows, swaths, crossval, metrics, qkna = [], [], [], [], []
    for domain, mine in estimated.groupby("domain", sort=True):
        name = str(domain)
        data = usable[usable["domain"] == name]
        model = fitted.get(name)
        if model is None or data.empty:
            continue
        xyz = data[list(COORDS)].to_numpy(dtype=np.float64)
        values = data[variable].to_numpy(dtype=np.float64)
        holes = pd.factorize(data["hole_id"])[0].astype(np.int64)
        centres = mine[["x", "y", "z"]].to_numpy(dtype=np.float64)
        ok = mine[ok_column].to_numpy(dtype=np.float64)
        nn = nearest_values(xyz, values, centres)
        nn_var = float(nn.var())
        difference = float(ok.mean() / nn.mean() - 1) if nn.mean() else np.nan
        rng = np.random.default_rng(derive_seed(seed, "qkna", name))
        take = min(config.qkna.blocks_per_domain, len(centres))
        sample = centres[np.sort(rng.choice(len(centres), size=take, replace=False))]
        pads = _groups(data, "pad", config.crossval.pad_m)
        low, high = np.nan, np.nan
        if len(np.unique(pads)) >= config.resampling.min_groups:
            draw = np.random.default_rng(derive_seed(seed, "resampling", name))
            size = min(config.resampling.blocks_per_domain, len(centres))
            low, high = resampled_interval(
                xyz,
                values,
                holes,
                pads,
                centres[draw.choice(len(centres), size=size, replace=False)],
                model,
                offsets,
                kriging.search,
                config.resampling.draws,
                draw,
            )
        global_rows.append(
            {
                "domain": name,
                "blocks": len(mine),
                "ok_mean": float(ok.mean()),
                "nn_mean": float(nn.mean()),
                "declustered_mean": float(declustered.get(name, np.nan)),
                "difference": difference,
                "difference_low": (1 + difference) * low - 1,
                "difference_high": (1 + difference) * high - 1,
                "ok_variance": float(ok.var()),
                "nn_variance": nn_var,
                "variance_ratio": float(ok.var() / nn_var) if nn_var > 0 else np.nan,
            }
        )
        block_frame = pd.DataFrame({"x": centres[:, 0], "y": centres[:, 1], "z": centres[:, 2]})
        block_frame = block_frame.assign(ok=ok, nn=nn)
        comp_frame = pd.DataFrame({"x": xyz[:, 0], "y": xyz[:, 1], "z": xyz[:, 2], "grade": values})
        s = config.swaths
        for axis in AXES:
            width = s.width_vertical_m if axis == "z" else s.width_horizontal_m
            table = swath_table(block_frame, comp_frame, axis, width, s.min_blocks)
            swaths.append(table.assign(domain=name, axis=axis))
        for scheme in config.crossval.schemes:
            groups = _groups(data, scheme, config.crossval.pad_m)
            cv = cross_validate(xyz, values, holes, groups, model, kriging.search)
            crossval.append(
                data[["hole_id", "depth_from", *COORDS]]
                .reset_index(drop=True)
                .assign(domain=name, scheme=scheme, true=values)
                .join(cv)
            )
            columns = [cv[c].to_numpy() for c in ("estimate", "variance", "group_mean")]
            scores = crossval_metrics(values, *columns)
            metrics.append({"domain": name, "scheme": scheme} | scores)
        curve = qkna_curve(
            xyz,
            values,
            holes,
            sample,
            model,
            offsets,
            kriging.search,
            config.qkna.max_samples,
            config.qkna.slope_threshold,
        )
        qkna.append(curve.assign(domain=name))
    return ValidationResult(
        pd.DataFrame(global_rows, columns=list(GLOBAL_COLUMNS)),
        _concat(swaths, ["domain", "axis", *SWATH_COLUMNS]),
        _concat(crossval, list(CROSSVAL_COLUMNS)),
        pd.DataFrame(metrics, columns=["domain", "scheme", *CROSSVAL_METRICS]),
        _concat(qkna, ["domain", *QKNA_COLUMNS]),
    )


def _concat(frames: list[pd.DataFrame], columns: list[str]) -> pd.DataFrame:
    if not frames:
        return pd.DataFrame(columns=columns)
    return pd.concat(frames, ignore_index=True)[columns]


def _n(value: float, digits: int = 0) -> str:
    """Número con espacio como separador de miles (— si es NaN)."""
    if not np.isfinite(value):
        return "—"
    return f"{value:,.{digits}f}".replace(",", " ")


def _sampling_verdict(row: Mapping[Hashable, Any]) -> str:
    """Dice si la diferencia OK / NN se explica por el muestreo (vacío sin intervalo)."""
    low, high = float(row["difference_low"]), float(row["difference_high"])
    if not np.isfinite(low + high):
        return ""
    verdict = "no concluyente" if low <= 0 <= high else "el muestreo solo no la explica"
    return f"; {verdict} (P5–P95: {100 * low:+.0f} a {100 * high:+.0f} %)"


def review_notes(
    result: ValidationResult, config: ValidationConfig, kriging: KrigingConfig
) -> list[str]:
    """Avisos de la validación.

    Args:
        result: salida de `build_validation`.
        config: `configs/validation.yaml`.
        kriging: `configs/kriging.yaml` (vecindario usado).

    Returns:
        Líneas Markdown (una por aviso, o una que dice que no hay avisos).
    """
    notes = []
    tolerance = config.global_tolerance
    for r in result.global_check.to_dict("records"):
        difference = float(r["difference"])
        if abs(difference) > tolerance:
            notes.append(
                f"- {r['domain']}: media OK {100 * difference:+.0f} % frente al vecino más "
                f"cercano (tolerancia ±{100 * tolerance:.0f} %){_sampling_verdict(r)}."
            )
    low, high = config.crossval.z_variance_band
    threshold = config.qkna.slope_threshold
    for r in result.crossval_summary.to_dict("records"):
        label = f"{r['domain']} (dejando fuera {SCHEME_LABELS[str(r['scheme'])]})"
        slope = float(r["slope"])
        if np.isfinite(slope) and slope < threshold:
            notes.append(
                f"- {label}: pendiente {slope:.2f} < {threshold:g}: sesgo condicional (las "
                "estimaciones altas sobrestiman y las bajas subestiman)."
            )
        skill = float(r["skill"])
        if np.isfinite(skill) and skill <= 0:
            notes.append(
                f"- {label}: a esa distancia, el kriging ordinario no le gana a la media de los "
                f"demás datos ({100 * skill:+.0f} %)."
            )
        z_var = float(r["z_variance"])
        if np.isfinite(z_var) and not low <= z_var <= high:
            side = "subestima" if z_var > high else "sobrestima"
            notes.append(
                f"- {label}: varianza del error estandarizado {z_var:.2f} (esperada ~1): la "
                f"varianza de kriging {side} el error real."
            )
    used = kriging.search.max_samples
    for domain, curve in result.qkna.groupby("domain", sort=True):
        best = curve.iloc[int(curve["mean_efficiency"].to_numpy().argmax())]
        current = curve[curve["max_samples"] == used]
        if current.empty:
            continue
        gain = float(best["mean_efficiency"]) - float(current["mean_efficiency"].iloc[0])
        if gain > 0.05:
            notes.append(
                f"- {domain}: el QKNA mejora la eficiencia media en {gain:.2f} con "
                f"{int(best['max_samples'])} muestras (se usan {used})."
            )
    return notes or ["- Sin avisos."]


def _interval(row: Mapping[Hashable, Any]) -> str:
    """P5–P95 de la diferencia OK / NN en % (— sin intervalo)."""
    low, high = float(row["difference_low"]), float(row["difference_high"])
    if not np.isfinite(low + high):
        return "—"
    return f"{100 * low:+.0f} a {100 * high:+.0f} %"


def build_validation_report(
    result: ValidationResult, config: ValidationConfig, kriging: KrigingConfig
) -> str:
    """Reporte Markdown de la validación.

    Args:
        result: salida de `build_validation`.
        config: `configs/validation.yaml`.
        kriging: `configs/kriging.yaml`.

    Returns:
        Texto de `reports/validation.md`.
    """
    s, q = config.swaths, config.qkna
    global_rows = "\n".join(
        f"| {r['domain']} | {_n(float(r['blocks']))} | {_n(float(r['ok_mean']))} | "
        f"{_n(float(r['nn_mean']))} | {_n(float(r['declustered_mean']))} | "
        f"{100 * float(r['difference']):+.1f} % | {_interval(r)} | "
        f"{float(r['variance_ratio']):.2f} |"
        for r in result.global_check.to_dict("records")
    )
    cv_rows = "\n".join(
        f"| {r['domain']} | {SCHEME_LABELS[str(r['scheme'])]} | {_n(float(r['n']))} | "
        f"{_n(float(r['mean_true']))} | {_n(float(r['mean_estimate']))} | "
        f"{_n(float(r['rmse']))} | {float(r['correlation']):.2f} | {float(r['slope']):.2f} | "
        f"{float(r['z_mean']):.2f} | {float(r['z_variance']):.2f} | "
        f"{100 * float(r['skill']):+.0f} % |"
        for r in result.crossval_summary.to_dict("records")
    )
    qkna_rows = "\n".join(
        f"| {r['domain']} | {int(r['max_samples'])} | {float(r['mean_samples']):.1f} | "
        f"{float(r['mean_efficiency']):.2f} | {float(r['mean_slope']):.2f} | "
        f"{100 * float(r['slope_above']):.0f} % |"
        for r in result.qkna.to_dict("records")
    )
    swath_counts = result.swaths.groupby("axis").size().to_dict()
    sections = [
        "# Validación del modelo de bloques (tarea 4.3)",
        f"> {DISCLAIMER}.",
        "## Método\n\n"
        f"Modelo OK de la 4.2 (`{kriging.variable}`). La referencia sin suavizar es el vecino "
        "más cercano (NN): cada bloque estimado toma la ley del compósito más cercano de su "
        "dominio; equivale a la media desagrupada sobre el mismo volumen. La validación cruzada "
        "estima cada compósito por OK puntual sin los datos de su sondaje (LOHO) o de su "
        f"plataforma (collares a {config.crossval.pad_m:g} m o menos), con el vecindario de la "
        "4.2; el variograma y el tope de leyes se ajustaron con todos los datos, así que el error "
        "real es algo mayor. El QKNA recalcula el OK de "
        f"{q.blocks_per_domain} bloques al azar por dominio con "
        f"máximos de {', '.join(str(n) for n in q.max_samples)} muestras.",
        "## Global y vecino más cercano\n\n"
        "Leyes en la unidad de la variable. Diferencia = media OK / media NN − 1. Razón de "
        "varianzas = varianza de los bloques OK / NN (< 1: el OK suaviza, como debe). P5–P95: "
        "rango aproximado de la diferencia por muestreo, de repetir ambas estimaciones "
        f"{config.resampling.draws} veces con la mitad de las plataformas; tiende a ser ancho. Si "
        "incluye el 0, los datos no alcanzan para decir que el OK está sesgado.\n\n"
        "| Dominio | Bloques | Media OK | Media NN | Media desagr. | Diferencia | P5–P95 | "
        "Razón var. |\n|---|---:|---:|---:|---:|---:|---:|---:|\n" + global_rows,
        "## Swath plots\n\n"
        f"Franjas de {s.width_horizontal_m:g} m en X e Y y {s.width_vertical_m:g} m en Z, con "
        f"al menos {s.min_blocks} bloques: {swath_counts.get('x', 0)} en X, "
        f"{swath_counts.get('y', 0)} en Y y {swath_counts.get('z', 0)} en Z (tabla "
        "`validation_swaths`). La página **Validación** de la web las grafica por dominio: el "
        "OK debe seguir al NN sin cruzarlo de forma sistemática.",
        "## Validación cruzada\n\n"
        "Error = estimado − real. Pendiente de la regresión del real sobre el estimado (1 = sin "
        "sesgo condicional). z = error / σ_OK: media ~0 y varianza ~1 si la varianza de kriging "
        "describe el error. Ganancia = 1 − MSE del kriging / MSE de usar la media de los demás "
        "datos: bajo 0, a esa distancia el OK no predice un punto mejor que la media.\n\n"
        "| Dominio | Fuera | n | Media real | Media est. | RMSE | Correlación | Pendiente | "
        "Media z | Var. z | Ganancia |\n"
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n" + cv_rows,
        "## QKNA\n\n"
        f"Medias sobre los bloques de la muestra; última columna: bloques con pendiente ≥ "
        f"{q.slope_threshold:g}. La 4.2 usa {kriging.search.max_samples} muestras.\n\n"
        "| Dominio | Máx. muestras | Muestras usadas | Eficiencia | Pendiente | Pend. ≥ umbral "
        "|\n|---|---:|---:|---:|---:|---:|\n" + qkna_rows,
        "## Avisos\n\n" + "\n".join(review_notes(result, config, kriging)),
    ]
    return "\n\n".join(sections) + "\n"


def write_validation(root: Path) -> ValidationResult:
    """Lee las entradas gold, valida el modelo y escribe tablas y reporte.

    Args:
        root: raíz del repositorio.

    Returns:
        Tablas de la validación.

    Raises:
        FileNotFoundError: si falta alguna tabla de entrada.
    """
    project = load_project_config(root / "configs" / "project.yaml")
    composites_config = load_composites_config(root / "configs" / "composites.yaml")
    kriging = load_kriging_config(root / "configs" / "kriging.yaml")
    config = load_validation_config(root / "configs" / "validation.yaml")
    gold = project.paths.resolve("gold", root)
    name = composites_config.table_name(composites_config.default_length_m)
    sources = {
        "blocks": (gold / "block_model.parquet", "make kriging"),
        "summary": (gold / "block_model_summary.parquet", "make kriging"),
        "composites": (gold / f"{name}.parquet", "make composites"),
        "models": (gold / "variogram_models.parquet", "make variography"),
    }
    for path, command in sources.values():
        if not path.is_file():
            raise FileNotFoundError(f"falta {path}: corre antes `{command}`")
    frames = {key: pd.read_parquet(path) for key, (path, _) in sources.items()}
    result = build_validation(
        frames["blocks"],
        frames["summary"],
        frames["composites"],
        frames["models"],
        kriging,
        config,
        project.seed,
    )
    tables = (
        result.global_check,
        result.swaths,
        result.crossval,
        result.crossval_summary,
        result.qkna,
    )
    for table_name, frame in zip(TABLES, tables, strict=True):
        write_parquet_atomic(frame, gold / f"{table_name}.parquet")
    reports = project.paths.resolve("reports", root)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / REPORT_NAME).write_text(
        build_validation_report(result, config, kriging), encoding="utf-8", newline="\n"
    )
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la línea de comandos (`make validation`).

    Args:
        argv: argumentos (sin el nombre del programa); `None` usa `sys.argv`.

    Returns:
        Código de salida: 0 si se escribió, 1 si falta una entrada.
    """
    parser = argparse.ArgumentParser(
        prog="python -m minetwin.geostats.validation_io",
        description="Validación del modelo de bloques → validation_* + reports/validation.md.",
    )
    parser.add_argument("--root", type=Path, default=None, help="raíz del repositorio")
    args = parser.parse_args(argv)
    root: Path = args.root if args.root is not None else find_project_root(Path.cwd())
    try:
        result = write_validation(root)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"validación: {len(result.global_check)} dominios, reporte en reports/{REPORT_NAME}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
