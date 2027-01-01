"""Cifras que citan el README, las páginas de metodología y el informe (tarea 11.1, ADR-042).

Cada cifra sale de silver, gold o `configs/` y tiene un nombre (`recursos.TOTAL.koz_p50`). El texto
va sin unidad; la unidad está en su descripción. `docs/cifras.json` guarda el resultado, para que la
documentación se construya donde no hay datos (CI, GitHub).
"""

import argparse
import json
import logging
import sys
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from minetwin.config import (
    find_project_root,
    load_contrast_config,
    load_economics_config,
    load_mine_plan_config,
    load_project_config,
    load_solids_config,
)
from minetwin.economics.terrain import terrain_errors, terrain_from_collars
from minetwin.economics.terrain_io import terrain_points
from minetwin.plant.plant_io import gain_row, metric, number

DOMAINS: Final = ("BX", "MB", "SK", "QDP")
"""Dominios que se estiman, en el orden en que se muestran."""
SCENARIOS: Final = ("ok", "sgs", "ok_as", "sgs_as")
FIGURES_FILE: Final = "cifras.json"


@dataclass(frozen=True)
class KeyFigure:
    """Una cifra lista para citar.

    Attributes:
        text: el número, con espacio de miles y sin unidad.
        what: qué es, con su unidad.
    """

    text: str
    what: str


class _Book:
    """Junta las cifras y rechaza un nombre repetido."""

    def __init__(self) -> None:
        self.figures: dict[str, KeyFigure] = {}

    def add(self, key: str, value: Any, what: str, digits: int = 0, scale: float = 1.0) -> None:
        if key in self.figures:
            raise ValueError(f"cifra repetida: {key}")
        self.figures[key] = KeyFigure(number(float(value) * scale, digits), what)


def _by(frame: pd.DataFrame, *keys: str) -> dict[Any, dict[str, Any]]:
    """Filas por clave: `tabla[clave][columna]` (con dos claves, una tupla)."""
    rows: list[dict[str, Any]] = [
        {str(k): v for k, v in row.items()} for row in frame.to_dict("records")
    ]
    if len(keys) == 1:
        return {row[keys[0]]: row for row in rows}
    return {tuple(row[key] for key in keys): row for row in rows}


def _data(book: _Book, silver: Path, gold: Path) -> None:
    audit = _by(pd.read_parquet(silver / "load_audit.parquet"), "table_name")
    collar = pd.read_parquet(silver / "collar.parquet")
    assay = pd.read_parquet(silver / "assay.parquet")
    quarantine = pd.read_parquet(silver / "quarantine.parquet")
    book.add("datos.sondajes", len(collar), "sondajes en silver")
    book.add("datos.metros", collar["max_depth"].sum(), "metros perforados")
    book.add("datos.profundidad_max", collar["max_depth"].max(), "sondaje más profundo (m)")
    book.add("datos.ensayos", len(assay), "ensayos en silver")
    book.add("datos.litologia", audit["lithology"]["rows_ok"], "tramos de litología en silver")
    book.add("datos.survey", audit["survey"]["rows_ok"], "mediciones de desviación en silver")
    book.add("datos.cuarentena", len(quarantine), "filas en cuarentena")
    book.add("datos.cuarentena_q6", (quarantine["rule"] == "Q6").sum(), "filas traslapadas")
    book.add("datos.censurado", assay["au_below_dl"].mean(), "Au bajo detección (%)", 1, 100)
    suspect = (collar["coord_quality"] == "suspect").sum()
    book.add("datos.sospechosos", suspect, "sondajes con coordenadas sospechosas")
    contrast = pd.read_parquet(gold / "public_contrast.parquet")
    main = _by(contrast[(contrast["kind"] == "A") & (contrast["label"] == "0.5")], "model")
    book.add("contraste.ley", main["au_skarn"]["au_gpt"], "ley sobre 0.5 g/t (g/t)", 2)
    for model, name in (("au_skarn", "skarn"), ("sediment_hosted_carlin", "carlin")):
        row = main[model]
        book.add(f"contraste.{name}.percentil", row["percentile"], "percentil en el modelo USGS")
        book.add(f"contraste.{name}.mediana", row["model_median_au_gpt"], "mediana USGS (g/t)", 2)
        book.add(f"contraste.{name}.n", row["n_deposits"], "depósitos del modelo USGS")


def _estimation(book: _Book, gold: Path) -> None:
    grades = pd.read_parquet(gold / "domain_grade_stats.parquet")
    grades_by = _by(grades[grades["level"] == "estimación"], "domain")
    composites = pd.read_parquet(gold / "composites_2m.parquet")
    models = _by(pd.read_parquet(gold / "variogram_models.parquet"), "domain", "variable")
    checks = _by(pd.read_parquet(gold / "validation_global.parquet"), "domain")
    crossval_table = pd.read_parquet(gold / "validation_crossval_summary.parquet")
    crossval = _by(crossval_table, "domain", "scheme")
    solids = pd.read_parquet(gold / "domain_solids.parquet")
    solids_by = _by(solids, "domain")
    hits = (solids["cv_accuracy"] * solids["sample_m"]).sum() / solids["sample_m"].sum()
    near = (solids["nn_accuracy"] * solids["sample_m"]).sum() / solids["sample_m"].sum()
    book.add("solidos.acierto", hits, "metros con dominio acertado sin su plataforma (%)", 1, 100)
    book.add("solidos.vecino", near, "lo mismo con el vecino más cercano (%)", 1, 100)
    model = solids["cv_accuracy"].mean()
    book.add("solidos.acierto_dominio", model, "promedio del acierto por dominio (%)", 0, 100)
    near = solids["nn_accuracy"].mean()
    book.add("solidos.vecino_dominio", near, "ídem, vecino más cercano (%)", 0, 100)
    share = solids["sample_m"].max() / solids["sample_m"].sum()
    book.add("solidos.mayoria", share, "acierto de decir siempre MB (%)", 1, 100)
    book.add("solidos.volumen", solids["volume_m3"].sum(), "volumen modelado (Mm³)", 0, 1e-6)
    book.add("compositos.n", len(composites), "compósitos de 2 m")
    book.add("compositos.estimables", composites["estimable"].sum(), "compósitos estimables")
    book.add(
        "bloques.n", len(pd.read_parquet(gold / "block_model.parquet", columns=["i"])), "bloques"
    )
    for domain in DOMAINS:
        row, ns = grades_by[domain], models[(domain, "au_ppb_cap_ns")]
        book.add(f"dominio.{domain}.metros", row["metres"], "metros con ensayo")
        book.add(f"dominio.{domain}.ley", row["mean_gpt"], "Au medio (g/t)", 2)
        book.add(f"dominio.{domain}.cv", row["cv"], "coeficiente de variación del Au", 1)
        book.add(f"solidos.{domain}.volumen", solids_by[domain]["volume_m3"], "Mm³", 1, 1e-6)
        book.add(f"variograma.{domain}.n", ns["n"], "compósitos del variograma")
        book.add(f"variograma.{domain}.azimut", ns["azimuth_deg"], "azimut mayor (°)")
        share = ns["nugget"] / ns["total_sill"]
        book.add(f"variograma.{domain}.pepita", share, "pepita / meseta (%)", 0, 100)
        for side, column in (("mayor", "major"), ("menor", "minor"), ("vertical", "vertical")):
            reach = ns[f"range_{column}_m"]
            book.add(f"variograma.{domain}.{side}", reach, f"alcance {side} (m)")
        check = checks[domain]
        book.add(f"kriging.{domain}.bloques", check["blocks"], "bloques estimados")
        book.add(f"kriging.{domain}.ok", check["ok_mean"], "media OK (g/t)", 3, 1e-3)
        book.add(f"kriging.{domain}.nn", check["nn_mean"], "media vecino cercano (g/t)", 3, 1e-3)
        book.add(f"kriging.{domain}.diferencia", check["difference"], "OK / vecino − 1 (%)", 0, 100)
        for side, column in (("p5", "difference_low"), ("p95", "difference_high")):
            book.add(f"kriging.{domain}.diferencia_{side}", check[column], f"{side} (%)", 0, 100)
        for scheme, name in (("hole", "sondaje"), ("pad", "plataforma")):
            out = crossval[(domain, scheme)]
            book.add(
                f"kriging.{domain}.ganancia_{name}",
                out["skill"],
                f"error cuadrático evitado frente a la media, sin su {name} (%)",
                0,
                100,
            )
            book.add(f"kriging.{domain}.pendiente_{name}", out["slope"], f"sin su {name}", 2)


def _simulation(book: _Book, gold: Path) -> None:
    summary = _by(pd.read_parquet(gold / "sgs_summary.parquet"), "domain")
    checks = _by(pd.read_parquet(gold / "sgs_validation_summary.parquet"), "domain")
    for domain in DOMAINS:
        row, check = summary[domain], checks[domain]
        for name, column in (("media", "sgs_mean"), ("p10", "mean_p10"), ("p90", "mean_p90")):
            book.add(f"sgs.{domain}.{name}", row[column], f"{name} de la ley (g/t)", 3, 1e-3)
        book.add(f"sgs.{domain}.media_ns", check["ns_mean"], "media de normal scores", 2)
        book.add(f"sgs.{domain}.varianza_ns", check["ns_variance"], "varianza ídem", 2)
        book.add(
            f"sgs.{domain}.error", check["variogram_error"], "error del variograma (%)", 1, 100
        )


def _resources(book: _Book, gold: Path, cutoff_gpt: float) -> None:
    table = pd.read_parquet(gold / "grade_tonnage_summary.parquet")
    rows = _by(table[(table["cutoff_gpt"] - cutoff_gpt).abs() < 1e-9], "domain", "category")
    for domain in ("TOTAL", *DOMAINS):
        row = rows[(domain, "Clasificado")]
        for name, column, scale, digits in (
            ("mt", "tonnes", 1e-6, 1),
            ("ley", "grade_gpt", 1.0, 2),
            ("koz", "ounces", 1e-3, 0),
        ):
            for case in ("p10", "p50", "p90", "ok"):
                what = f"{name} {case} clasificado sobre {cutoff_gpt:g} g/t"
                book.add(
                    f"recursos.{domain}.{name}_{case}", row[f"{column}_{case}"], what, digits, scale
                )
    share = rows[("TOTAL", "Medido + Indicado")]["tonnes_p50"]
    book.add("recursos.TOTAL.mt_medido_indicado", share, "Mt Medido + Indicado", 1, 1e-6)
    geomet = pd.read_parquet(gold / "geomet_summary.parquet")
    metal = _by(geomet[(geomet["cutoff_gpt"] - cutoff_gpt).abs() < 1e-9], "domain")
    for domain in ("TOTAL", *DOMAINS):
        row = metal[domain]
        book.add(f"geomet.{domain}.as", row["as_ppm_ok"], "As OK (ppm)")
        book.add(f"geomet.{domain}.recuperacion", row["recovery_ok"], "recuperación OK (%)", 1, 100)
        book.add(
            f"geomet.{domain}.koz_ok", row["recovered_ounces_ok"], "koz recuperables OK", 0, 1e-3
        )
        book.add(f"geomet.{domain}.as_p50", row["as_ppm_p50"], "As SGS (ppm)")
        book.add(f"geomet.{domain}.recuperacion_p50", row["recovery_p50"], "ídem SGS (%)", 1, 100)
        book.add(f"geomet.{domain}.koz_p50", row["recovered_ounces_p50"], "ídem SGS", 0, 1e-3)


def _pit(book: _Book, gold: Path, pad_m: float) -> None:
    table = _by(pd.read_parquet(gold / "pit_scenarios.parquet"), "scenario")
    for name in SCENARIOS:
        row = table[name]
        for key, column, digits, scale in (
            ("total", "total_t", 0, 1e-6),
            ("mineral", "ore_t", 1, 1e-6),
            ("em", "strip_ratio", 1, 1.0),
            ("ley", "au_gpt", 2, 1.0),
            ("koz", "recovered_ounces", 0, 1e-3),
            ("valor", "value_usd", 0, 1e-6),
            ("profundidad", "max_depth_m", 0, 1.0),
            ("as_alto", "high_arsenic_share", 0, 100.0),
        ):
            book.add(f"rajo.{name}.{key}", row[column], f"{column} del rajo {name}", digits, scale)
    collars, _ = terrain_points(
        pd.read_parquet(gold / "viewer_collars.parquet"),
        pd.read_parquet(gold / "intervals_merged.parquet"),
    )
    errors = np.abs(terrain_errors(terrain_from_collars(collars, pad_m)))
    book.add("rajo.error_terreno", errors.mean(), "error medio del terreno (m)")


def _plan(book: _Book, gold: Path) -> None:
    table = _by(pd.read_parquet(gold / "plan_summary.parquet"), "scenario")
    for name in SCENARIOS:
        row = table[name]
        for key, column, digits, scale in (
            ("factor", "revenue_factor", 2, 1.0),
            ("fases", "phases", 0, 1.0),
            ("corte", "cutoff_gpt", 2, 1.0),
            ("mineral", "ore_t", 1, 1e-6),
            ("em", "strip_ratio", 1, 1.0),
            ("koz", "recovered_ounces", 0, 1e-3),
            ("anos", "operating_years", 1, 1.0),
            ("recuperacion_anos", "payback_years", 1, 1.0),
            ("inversion", "capex_usd", 0, 1e-6),
            ("van", "npv_usd", 0, 1e-6),
            ("van_antes", "npv_pretax_usd", 0, 1e-6),
            ("tir", "irr", 1, 100.0),
            ("p10", "npv_total_p10_usd", 0, 1e-6),
            ("p50", "npv_total_p50_usd", 0, 1e-6),
            ("p90", "npv_total_p90_usd", 0, 1e-6),
            ("p10_ley", "npv_grade_p10_usd", 0, 1e-6),
            ("p90_ley", "npv_grade_p90_usd", 0, 1e-6),
            ("negativo", "negative_share", 0, 100.0),
            ("por_precio", "price_share", 0, 100.0),
        ):
            book.add(f"plan.{name}.{key}", row[column], f"{column} del plan {name}", digits, scale)
    sensitivity = pd.read_parquet(gold / "plan_sensitivity.parquet")
    for (parameter, level), row in _by(sensitivity, "parameter", "value").items():
        value = f"{float(level):g}".replace(".", "_")
        key = f"sensibilidad.{parameter}.{value}"
        book.add(key, row["npv_usd"], "VAN del caso, SGS (MUSD)", 0, 1e-6)
    nested = pd.read_parquet(gold / "nested_pits.parquet").query("scenario == 'sgs'")
    flat = nested[nested["revenue_factor"].between(0.549, 1.051)]["npv_plan_usd"]
    book.add("plan.sgs.empate_min", flat.min(), "menor VAN, factores 0.55 a 1.05 (MUSD)", 0, 1e-6)
    book.add("plan.sgs.empate_max", flat.max(), "mayor VAN, factores 0.55 a 1.05 (MUSD)", 0, 1e-6)
    prices = _by(pd.read_parquet(gold / "price_summary.parquet"), "metal", "statistic")
    book.add(
        "precio.ultimo",
        prices[("gold", "last")]["value_usd_oz"],
        "último precio mensual del oro (USD/oz)",
    )
    book.add(
        "precio.promedio_5",
        prices[("gold", "mean_5y")]["value_usd_oz"],
        "promedio de 5 años (USD/oz)",
    )


def _ml(book: _Book, gold: Path) -> None:
    metrics = pd.read_parquet(gold / "ml_grade_metrics.parquet").query("domain == 'TOTAL'")
    averages = metrics.groupby(["model", "scheme"])[["r2", "auc"]].mean().reset_index()
    means = _by(averages, "model", "scheme")
    schemes = {"random": "azar", "hole": "sondaje", "pad": "plataforma", "block": "bloque"}
    models = {
        "kriging": "kriging",
        "domain_mean": "media",
        "geochem": "ml",
        "geochem_position": "ml_posicion",
    }
    for (model, scheme), row in means.items():
        key = f"ml.{models[model]}.{schemes[scheme]}"
        book.add(key, row["r2"], "R² de la ley de Au", 2)
    book.add("ml.auc", means[("geochem", "block")]["auc"], "AUC sobre 0.5 g/t, bloques", 2)
    buffer = pd.read_parquet(gold / "ml_grade_buffer.parquet").query("domain == 'TODOS'")
    averages = buffer.groupby(["model", "buffer_m"])[["r2", "bias", "coverage"]].mean()
    far = _by(averages.reset_index(), "model", "buffer_m")
    row = far[("geochem", 200.0)]
    book.add("ml.lejos.r2", row["r2"], "R² con 200 m sin datos", 2)
    book.add("ml.lejos.sesgo", row["bias"], "sesgo con 200 m sin datos (%)", 0, 100)
    book.add("ml.lejos.cobertura", row["coverage"], "dentro de P10–P90 ídem (%)", 0, 100)
    book.add("ml.lejos.control", far[("geochem_thinned", 200.0)]["r2"], "R² del control", 2)
    bias = _by(pd.read_parquet(gold / "ml_grade_bias.parquet"), "domain")["TOTAL"]
    for key, column in (
        ("sesgo", "bias"),
        ("sesgo_p5", "bias_low"),
        ("sesgo_p95", "bias_high"),
        ("sesgo_sin_tope", "bias_uncapped"),
    ):
        book.add(f"ml.{key}", bias[column], f"{column} (%)", 0, 100)
    domain = _by(pd.read_parquet(gold / "ml_domain_metrics.parquet"), "scheme")
    book.add("ml.dominio.azar", domain["random"]["accuracy"], "aciertos al azar (%)", 0, 100)
    book.add("ml.dominio.bloque", domain["block"]["accuracy"], "ídem, bloques (%)", 0, 100)
    balanced = domain["block"]["balanced_accuracy"]
    book.add("ml.dominio.promedio", balanced, "promedio por dominio, bloques (%)", 0, 100)
    review = pd.read_parquet(gold / "ml_domain_review.parquet")
    book.add("ml.dominio.tramos", len(review), "tramos por revisar")


def _plant(book: _Book, gold: Path) -> None:
    metrics = pd.read_parquet(gold / "plant_metrics.parquet")
    gain = pd.read_parquet(gold / "plant_gain.parquet")
    hours = pd.read_parquet(gold / "plant_hours.parquet").query("status == 'ok'")
    names = {
        "mean": "media",
        "sensors": "sensores",
        "last": "ultimo",
        "lab": "principal",
        "lab_sensors": "con_sensores",
        "iron": "hierro",
        "iron_random": "hierro_azar",
        "sensors_random": "sensores_azar",
    }
    for model, name in names.items():
        book.add(
            f"planta.{name}", metric(metrics, 1, model, "r2"), "R² de la sílice, atraso 1 h", 2
        )
    book.add("planta.principal_4h", metric(metrics, 4, "lab", "r2"), "R² con atraso de 4 h", 2)
    book.add("planta.horas", metric(metrics, 1, "lab", "n"), "horas de prueba")
    for model, name in (("lab", "ganancia"), ("lab_sensors", "sensores_lineal")):
        change = gain_row(gain, 1, model)
        for key, column in (("", "mse_ratio"), ("_p5", "ratio_low"), ("_p95", "ratio_high")):
            what = "cambio del error cuadrático (%)"
            book.add(f"planta.{name}{key}", change[column] - 1, what, 0, 100)
    inside = hours["silica"].between(hours["p10"], hours["p90"])
    book.add("planta.cobertura", inside.mean(), "ensayos dentro de P10–P90 (%)", 0, 100)
    fifth = pd.qcut(hours["lab"], 5, labels=False, duplicates="drop")
    by_level = inside.groupby(fifth).mean()
    book.add("planta.cobertura_baja", by_level.iloc[0], "ídem, quinto más bajo (%)", 0, 100)
    book.add("planta.cobertura_alta", by_level.iloc[-1], "ídem, quinto más alto (%)", 0, 100)


def _grinding(book: _Book, gold: Path) -> None:
    effects = pd.read_parquet(gold / "grinding_effects.parquet")
    row = pd.read_parquet(gold / "grinding_tradeoff.parquet").iloc[0]
    now = _by(effects[effects["lag_h"] == 0], "spec")
    later = _by(effects[(effects["spec"] == "main") & (effects["lag_h"] > 0)], "lag_h")
    for name, found in (("bruto", now["raw"]), ("principal", now["main"]), ("una_hora", later[1])):
        for key, column in (("", "effect"), ("_bajo", "low"), ("_alto", "high")):
            what = "cambio de la recuperación al moler más fino (puntos)"
            book.add(f"molienda.{name}{key}", found[column], what, 2)
    book.add("molienda.horas", now["main"]["n"], "horas con la planta en marcha")
    book.add("molienda.semanas", now["main"]["weeks"], "semanas")
    book.add("molienda.tamano", row["size"], "tamaño mediano (µm)")
    book.add("molienda.tamano_fino", row["new_size"], "ídem, molido más fino (µm)")
    book.add("molienda.energia", row["extra_kwh_t"], "energía adicional (kWh/t)", 1)
    book.add("molienda.tonelaje", -row["throughput_change"], "tonelaje que se pierde (%)", 1, 100)
    book.add("molienda.oro", -row["gold_change"], "oro por hora que se pierde (%)", 1, 100)
    book.add("molienda.ley", row["breakeven_au"], "ley que paga la energía (g/t)", 1)


def _assumptions(book: _Book, root: Path) -> None:
    economics = load_economics_config(root / "configs" / "economics.yaml")
    plan = load_mine_plan_config(root / "configs" / "mine_plan.yaml")
    book.add("supuesto.precio", economics.revenue.price_usd_oz, "precio del oro (USD/oz)")
    book.add("supuesto.talud", economics.pit.slope_deg, "talud global (°)")
    book.add("supuesto.costo_mina", economics.costs.mining_usd_t, "costo de mina (USD/t)", 2)
    book.add("supuesto.costo_planta", economics.costs.processing_usd_t, "costo de planta (USD/t)")
    book.add("supuesto.costo_general", economics.costs.ga_usd_t, "gastos generales (USD/t)")
    book.add("supuesto.planta", plan.schedule.plant_mt_y, "capacidad de planta (Mt/año)")
    book.add("supuesto.mina", plan.schedule.mining_mt_y, "capacidad de mina (Mt/año)")
    book.add("supuesto.descuento", plan.finance.discount_rate, "tasa de descuento (%)", 0, 100)


def key_figures(root: Path) -> dict[str, KeyFigure]:
    """Todas las cifras, leídas de los resultados vigentes.

    Args:
        root: raíz del proyecto, con silver, gold y `configs/`.

    Returns:
        Nombre → cifra.
    """
    paths = load_project_config(root / "configs" / "project.yaml").paths
    silver, gold = paths.resolve("silver", root), paths.resolve("gold", root)
    book = _Book()
    _data(book, silver, gold)
    _estimation(book, gold)
    _simulation(book, gold)
    _resources(book, gold, load_contrast_config(root / "configs" / "contrast.yaml").cutoff_gpt)
    _pit(book, gold, load_solids_config(root / "configs" / "solids.yaml").pad_m)
    _plan(book, gold)
    _ml(book, gold)
    _plant(book, gold)
    _grinding(book, gold)
    _assumptions(book, root)
    return book.figures


def write_figures(figures: Mapping[str, KeyFigure], path: Path) -> None:
    """Guarda las cifras en JSON (UTF-8, una por línea lógica, en orden estable)."""
    content = {key: asdict(figure) for key, figure in figures.items()}
    text = json.dumps(content, ensure_ascii=False, indent=1) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def read_figures(path: Path) -> dict[str, KeyFigure]:
    """Lee `docs/cifras.json`."""
    content = json.loads(path.read_text(encoding="utf-8"))
    return {key: KeyFigure(**figure) for key, figure in content.items()}


def main(argv: Sequence[str] | None = None) -> int:
    """`make cifras`: actualiza `docs/cifras.json`, `docs/latex/cifras.tex` y las páginas."""
    from minetwin.reporting.embed import latex_definitions, marked_pages, update_marked

    argparse.ArgumentParser(description=main.__doc__).parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    root = find_project_root(Path.cwd())
    figures = key_figures(root)
    docs = root / "docs"
    write_figures(figures, docs / FIGURES_FILE)
    (docs / "latex" / "cifras.tex").write_text(
        latex_definitions(figures), encoding="utf-8", newline="\n"
    )
    for page in marked_pages(root):
        text = update_marked(page.read_text(encoding="utf-8"), figures)
        page.write_text(text, encoding="utf-8", newline="\n")
    logging.info("%d cifras en docs/%s", len(figures), FIGURES_FILE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
