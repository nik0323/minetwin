"""Figuras de impresión del informe y de las páginas de metodología (tarea 11.1).

La web dibuja en el navegador; aquí se dibuja en matplotlib sobre blanco, en PDF para LaTeX y
en PNG para el sitio. Colores: paleta categórica de referencia en su versión clara.
"""

import argparse
import json
import logging
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Final

import matplotlib as mpl

mpl.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap, LogNorm
from matplotlib.figure import Figure

from minetwin.config import find_project_root, load_project_config
from minetwin.geostats.variography import VariogramModel, unit_vector, variogram_value
from minetwin.plant.plant_io import metric, number

BLUE: Final = "#257de0"
ORANGE: Final = "#f47230"
AQUA: Final = "#00b894"
INK: Final = "#191919"
SOFT: Final = "#666666"
GRID: Final = "#e2e2e2"
NEUTRAL: Final = "#b4b4b4"
GRADE_MAP: Final = LinearSegmentedColormap.from_list(
    "ley", ["#ece7da", "#dcc48a", "#c8963a", "#8f5a12", "#4a2a05"]
)
"""Rampa secuencial de un tono para la ley de Au: más oscuro, más ley."""
WIDTH_IN: Final = 6.3
"""Ancho de la caja de texto del informe (pulgadas)."""

STYLE: Final[Any] = {
    "font.family": "DejaVu Sans",
    "font.size": 8,
    "axes.titlesize": 8.5,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.edgecolor": NEUTRAL,
    "axes.labelcolor": SOFT,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "text.color": INK,
    "xtick.color": SOFT,
    "ytick.color": SOFT,
    "legend.frameon": False,
    "lines.linewidth": 1.6,
    "pdf.fonttype": 42,
}


def _figure(height_in: float, columns: int = 1, sharey: bool = False) -> tuple[Figure, list[Axes]]:
    fig, axes = plt.subplots(
        1, columns, figsize=(WIDTH_IN, height_in), layout="constrained", sharey=sharey
    )
    return fig, list(np.atleast_1d(axes))


def drillholes(collars: pd.DataFrame, traces: pd.DataFrame) -> Figure:
    """Planta de sondajes: trazas y collares con su ley media.

    Args:
        collars: tabla `viewer_collars`.
        traces: tabla `drillhole_traces` (coordenadas en m).

    Returns:
        Figura.
    """
    fig, (ax,) = _figure(2.95)
    x0, y0 = collars["x_m"].min(), collars["y_m"].min()
    for _, hole in traces.groupby("hole_id"):
        ax.plot(hole["x"] - x0, hole["y"] - y0, color=NEUTRAL, linewidth=0.6, zorder=1)
    grade = collars["au_ppb_wavg"].clip(10, 3000) / 1000
    order = grade.fillna(0).argsort()
    dots = ax.scatter(
        (collars["x_m"] - x0).iloc[order],
        (collars["y_m"] - y0).iloc[order],
        c=grade.iloc[order],
        cmap=GRADE_MAP,
        norm=LogNorm(0.01, 3),
        s=16,
        edgecolor=INK,
        linewidth=0.3,
        zorder=2,
    )
    ax.set_aspect("equal")
    ax.set_xlabel("Este local (m)")
    ax.set_ylabel("Norte local (m)")
    bar = fig.colorbar(dots, ax=ax, orientation="horizontal", shrink=0.45, aspect=35, pad=0.03)
    bar.set_label("Au medio del sondaje (g/t)")
    bar.set_ticks([0.01, 0.1, 1, 3], labels=["0.01", "0.1", "1", "3"])
    bar.ax.minorticks_off()
    return fig


def _model_of(models: pd.DataFrame, domain: str, variable: str) -> VariogramModel:
    """Modelo ajustado de un dominio y una variable, desde la tabla `variogram_models`.

    Raises:
        KeyError: si no hay modelo.
    """
    row = models[(models["domain"] == domain) & (models["variable"] == variable)]
    if row.empty:
        raise KeyError(f"sin modelo para {domain} / {variable}")
    return VariogramModel.from_dict(json.loads(str(row["model_json"].iloc[0])))


def variograms(experimental: pd.DataFrame, models: pd.DataFrame, min_pairs: int = 30) -> Figure:
    """Variograma direccional de BX y MB en normal scores, con su modelo.

    Args:
        experimental: tabla `variogram_experimental`.
        models: tabla `variogram_models`.
        min_pairs: clases con menos pares no se dibujan.

    Returns:
        Figura.
    """
    variable = "au_ppb_cap_ns"
    fig, axes = _figure(2.7, 2, sharey=True)
    distance = np.linspace(0.0, 200.0, 200)
    for ax, domain in zip(axes, ("BX", "MB"), strict=True):
        model = _model_of(models, domain, variable)
        rows = experimental[
            (experimental["domain"] == domain)
            & (experimental["variable"] == variable)
            & (experimental["n_pairs"] >= min_pairs)
        ]
        for name, color, marker, azimuth, dip in (
            ("mayor", BLUE, "o", model.azimuth_deg, 0.0),
            ("menor", ORANGE, "s", model.azimuth_deg + 90.0, 0.0),
            ("vertical", AQUA, "^", 0.0, -90.0),
        ):
            part = rows[rows["direction"] == name]
            ax.scatter(part["mean_distance_m"], part["gamma"], s=11, color=color, marker=marker)
            steps = distance[:, None] * unit_vector(azimuth, dip)[None, :]
            ax.plot(distance, variogram_value(model, steps), color=color, label=name.capitalize())
        ax.axhline(1.0, color=SOFT, linewidth=0.8, linestyle=":")
        ax.set_title(domain)
        ax.set_xlabel("Distancia (m)")
        ax.set_xlim(0, 205)
        ax.set_ylim(0, 1.6)
    axes[0].set_ylabel("γ (normal scores)")
    axes[1].legend(title="Dirección", loc="lower right")
    return fig


def swaths(table: pd.DataFrame) -> Figure:
    """Ley media por franja de cota: kriging contra vecino más cercano, en BX y MB.

    Args:
        table: tabla `validation_swaths`.

    Returns:
        Figura.
    """
    fig, axes = _figure(2.6, 2)
    for ax, domain in zip(axes, ("BX", "MB"), strict=True):
        part = table[(table["domain"] == domain) & (table["axis"] == "z")]
        ax.plot(part["band_center"], part["nn_mean"] / 1000, color=ORANGE, label="Vecino cercano")
        ax.plot(part["band_center"], part["ok_mean"] / 1000, color=BLUE, label="Kriging")
        ax.set_title(domain)
        ax.set_xlabel("Cota (msnm)")
        ax.set_ylim(bottom=0)
    axes[0].set_ylabel("Au medio (g/t)")
    axes[1].legend(loc="upper right")
    return fig


def section(blocks: pd.DataFrame, surface: pd.DataFrame, scenario: str = "sgs") -> Figure:
    """Sección vertical con la ley estimada, el terreno y el rajo.

    El corte es el que suma más profundidad extraída.

    Args:
        blocks: `block_model` (columnas x, y, z y `au_ppb_ok`).
        surface: tabla `pit_surface`.
        scenario: rajo que se dibuja.

    Returns:
        Figura.
    """
    floor = surface[f"{scenario}_m"]
    depth = (surface["terrain_m"] - floor).groupby(surface["y"]).sum()
    cut = float(depth.index.to_numpy(dtype=np.float64)[depth.to_numpy().argmax()])
    ys = np.sort(blocks["y"].unique())
    part = blocks[blocks["y"] == ys[np.abs(ys - cut).argmin()]].dropna(subset=["au_ppb_ok"])
    line = surface[surface["y"] == cut].sort_values("x")
    mined = line[line[f"{scenario}_m"] < line["terrain_m"]]
    x0 = float(surface["x"].min())
    grid = part.pivot_table(index="z", columns="x", values="au_ppb_ok") / 1000
    grid = grid.reindex(
        index=np.arange(grid.index.min(), grid.index.max() + 1, 5.0),
        columns=np.arange(grid.columns.min(), grid.columns.max() + 1, 10.0),
        method="nearest",
        tolerance=0.5,
    )
    fig, (ax,) = _figure(2.75)
    edges_x = np.append(grid.columns - 5.0, grid.columns[-1] + 5.0) - x0
    edges_z = np.append(grid.index - 2.5, grid.index[-1] + 2.5)
    image = ax.pcolormesh(
        edges_x,
        edges_z,
        np.ma.masked_invalid(grid.to_numpy(dtype=np.float64)).clip(0.02, 5),
        cmap=GRADE_MAP,
        norm=LogNorm(0.02, 5),
        rasterized=True,
    )
    # Lo que queda sobre el terreno supuesto es aire para el cálculo: se ve apagado.
    ax.fill_between(
        line["x"] - x0, line["terrain_m"], 3000, color="white", alpha=0.75, linewidth=0, zorder=1.5
    )
    ax.plot(line["x"] - x0, line["terrain_m"], color=INK, linewidth=1.0, label="Terreno supuesto")
    ax.plot(
        line["x"] - x0,
        line[f"{scenario}_m"].where(
            line["x"].between(mined["x"].min() - 25, mined["x"].max() + 25)
        ),
        color=BLUE,
        linewidth=1.8,
        drawstyle="steps-mid",
        label="Rajo óptimo sin descontar",
    )
    left = min(float(edges_x[0]), float(mined["x"].min()) - x0) - 60
    right = max(float(edges_x[-1]), float(mined["x"].max()) - x0) + 60
    ax.set_xlim(left, right)
    ax.set_ylim(float(line[f"{scenario}_m"].min()) - 60, float(line["terrain_m"].max()) + 60)
    ax.set_aspect("equal")
    ax.set_xlabel("Este local (m)")
    ax.set_ylabel("Cota (msnm)")
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=2, borderaxespad=0.2)
    bar = fig.colorbar(image, ax=ax, shrink=0.8, aspect=25, pad=0.01)
    bar.set_label("Au, kriging (g/t)")
    bar.set_ticks([0.02, 0.1, 0.5, 2, 5], labels=["0.02", "0.1", "0.5", "2", "5"])
    bar.ax.minorticks_off()
    return fig


def grade_tonnage(table: pd.DataFrame, cutoff_gpt: float = 0.5) -> Figure:
    """Curvas tonelaje-ley del total clasificado: SGS con banda y kriging.

    Args:
        table: tabla `grade_tonnage_summary`.
        cutoff_gpt: ley de corte que se marca (g/t).

    Returns:
        Figura.
    """
    rows = table[
        (table["domain"] == "TOTAL")
        & (table["category"] == "Clasificado")
        & table["cutoff_gpt"].between(0.1, 3.0)
    ]
    fig, axes = _figure(2.7, 2)
    for ax, column, scale, label in (
        (axes[0], "tonnes", 1e-6, "Tonelaje sobre el corte (Mt)"),
        (axes[1], "ounces", 1e-6, "Oro sobre el corte (Moz)"),
    ):
        x = rows["cutoff_gpt"]
        low, high = rows[f"{column}_p10"] * scale, rows[f"{column}_p90"] * scale
        ax.fill_between(x, low, high, color=BLUE, alpha=0.25, linewidth=0, label="P10–P90")
        ax.plot(x, rows[f"{column}_p50"] * scale, color=BLUE, label="Simulación, P50")
        ax.plot(x, rows[f"{column}_ok"] * scale, color=ORANGE, label="Kriging")
        ax.axvline(cutoff_gpt, color=SOFT, linewidth=0.8, linestyle=":")
        ax.set_title(label)
        ax.set_xlabel("Ley de corte (g/t)")
        ax.set_ylim(bottom=0)
    axes[0].legend(loc="upper right")
    return fig


def nested_pits(table: pd.DataFrame, scenario: str = "sgs") -> Figure:
    """Valor de cada rajo anidado: sin descontar y como VAN del mejor plan.

    Args:
        table: tabla `nested_pits`.
        scenario: escenario.

    Returns:
        Figura.
    """
    rows = table[table["scenario"] == scenario]
    fig, (ax,) = _figure(2.7)
    x = rows["revenue_factor"]
    ax.plot(x, rows["value_usd"] / 1e6, color=NEUTRAL, marker="o", markersize=3)
    ax.plot(x, rows["npv_plan_usd"] / 1e6, color=BLUE, marker="o", markersize=3)
    ax.axhline(0, color=SOFT, linewidth=0.8)
    best = rows.sort_values("npv_plan_usd").iloc[-1]
    ax.scatter([best["revenue_factor"]], [best["npv_plan_usd"] / 1e6], s=45, color=BLUE, zorder=3)
    ax.annotate(
        f"elegido: {best['npv_plan_usd'] / 1e6:.0f}",
        (best["revenue_factor"], best["npv_plan_usd"] / 1e6),
        xytext=(0, 9),
        textcoords="offset points",
        ha="center",
    )
    last = rows.iloc[-1]
    for column, label, color, shift in (
        ("value_usd", "Valor sin descontar ni invertir", SOFT, -14),
        ("npv_plan_usd", "VAN después de impuestos", INK, -16),
    ):
        ax.annotate(
            label,
            (last["revenue_factor"], last[column] / 1e6),
            xytext=(0, shift),
            textcoords="offset points",
            ha="right",
            va="center",
            color=color,
        )
    ax.set_xlabel("Factor de ingreso (precio del rajo / precio base)")
    ax.set_ylabel("MUSD")
    return fig


def npv_risk(distribution: pd.DataFrame, summary: pd.DataFrame, scenario: str = "sgs") -> Figure:
    """Distribución del VAN con ley y precio inciertos, y solo con la ley.

    Args:
        distribution: tabla `npv_distribution`.
        summary: tabla `plan_summary`.
        scenario: escenario.

    Returns:
        Figura.
    """
    rows = distribution[distribution["scenario"] == scenario]
    plan = summary[summary["scenario"] == scenario].iloc[0]
    fig, axes = _figure(2.6, 2)
    for ax, risk, title in (
        (axes[0], "total", "Ley y precio inciertos"),
        (axes[1], "grade", "Solo la ley incierta"),
    ):
        part = rows[rows["risk"] == risk]
        negative = part["high_usd"] <= 0
        ax.bar(
            part["low_usd"] / 1e6,
            part["share"] * 100,
            width=(part["high_usd"] - part["low_usd"]) / 1e6,
            align="edge",
            color=np.where(negative, ORANGE, BLUE).tolist(),
            edgecolor="white",
            linewidth=0.5,
        )
        ax.axvline(plan["npv_usd"] / 1e6, color=INK, linewidth=1.0, linestyle="--")
        ax.set_title(title)
        ax.set_xlabel("VAN (MUSD)")
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("Casos (%)")
    axes[0].annotate(
        "caso base",
        (plan["npv_usd"] / 1e6, axes[0].get_ylim()[1]),
        xytext=(4, -8),
        textcoords="offset points",
    )
    return fig


SENSITIVITY_LABELS: Final[dict[str, tuple[str, Callable[[float], str]]]] = {
    "price_usd_oz": ("Precio del oro", lambda v: f"{number(v)} USD/oz"),
    "cost_factor": ("Costos", lambda v: f"× {v:g}"),
    "discount_rate": ("Tasa de descuento", lambda v: f"{100 * v:g} %"),
    "max_benches_y": ("Bancos por fase y año", lambda v: f"{v:g}"),
    "capex_factor": ("Inversión", lambda v: f"× {v:g}"),
    "plant_mt_y": ("Planta", lambda v: f"{v:g} Mt/año"),
    "mining_mt_y": ("Mina", lambda v: f"{v:g} Mt/año"),
}


def tornado(table: pd.DataFrame) -> Figure:
    """Cuánto mueve el VAN cada supuesto, uno a la vez.

    Args:
        table: tabla `plan_sensitivity`.

    Returns:
        Figura.
    """
    base = float(table.loc[table["current"], "npv_usd"].iloc[0]) / 1e6
    cases = table[~table["current"]].assign(npv=lambda d: d["npv_usd"] / 1e6)
    spread = cases.groupby("parameter")["npv"].agg(lambda v: v.max() - v.min()).sort_values()
    fig, (ax,) = _figure(3.0)
    for row, name in enumerate(spread.index):
        label, style = SENSITIVITY_LABELS[str(name)]
        part = cases[cases["parameter"] == name].sort_values("npv")
        for case, sign in ((part.iloc[0], -1), (part.iloc[-1], 1)):
            change = (float(case["npv"]) - base) * sign
            if change <= 0:
                continue  # los dos valores probados quedan del mismo lado
            ax.barh(row, change * sign, left=base, color=BLUE if sign > 0 else ORANGE, height=0.6)
            ax.annotate(
                style(float(case["value"])),
                (case["npv"], row),
                xytext=(4 * sign, 0),
                textcoords="offset points",
                ha="left" if sign > 0 else "right",
                va="center",
                color=SOFT,
                fontsize=7,
            )
        ax.text(-0.01, row, label, transform=ax.get_yaxis_transform(), ha="right", va="center")
    ax.axvline(base, color=INK, linewidth=1.0)
    ax.set_yticks([])
    ax.set_xlabel(f"VAN después de impuestos (MUSD); caso base: {base:.0f}")
    ax.margins(x=0.28)
    ax.grid(axis="y", visible=False)
    return fig


def ml_schemes(metrics: pd.DataFrame) -> Figure:
    """R² de la ley de Au según qué se deja fuera al validar.

    Args:
        metrics: tabla `ml_grade_metrics`.

    Returns:
        Figura.
    """
    means = metrics[metrics["domain"] == "TOTAL"].groupby(["model", "scheme"])["r2"].mean()
    schemes = {"random": "Al azar", "hole": "Sondaje", "pad": "Plataforma", "block": "Bloque"}
    fig, (ax,) = _figure(2.6)
    for offset, (model, label, color) in enumerate(
        (
            ("kriging", "Kriging", ORANGE),
            ("domain_mean", "Media del dominio", NEUTRAL),
            ("geochem", "ML con geoquímica", BLUE),
        )
    ):
        values = [float(means[(model, scheme)]) for scheme in schemes]
        x = np.arange(4) + (offset - 1) * 0.27
        bars = ax.bar(x, values, width=0.25, color=color, label=label)
        ax.bar_label(bars, fmt="%.2f", fontsize=7, color=SOFT, padding=1)
    ax.set_xticks(range(4), labels=list(schemes.values()))
    ax.set_xlabel("Qué se deja fuera del entrenamiento")
    ax.set_ylabel("R²")
    ax.set_ylim(0, 0.95)
    ax.grid(axis="x", visible=False)
    ax.legend(ncols=3, loc="upper right")
    return fig


PLANT_BARS: Final = (
    ("sensors", "Solo sensores", NEUTRAL),
    ("last", "Repetir el último ensayo", NEUTRAL),
    ("lab_sensors", "Ensayos anteriores y sensores", NEUTRAL),
    ("lab", "Ensayos anteriores (elegido)", BLUE),
    ("iron", "Con el hierro del mismo ensayo", ORANGE),
    ("iron_random", "Lo mismo, con las horas al azar", ORANGE),
)


def plant_models(metrics: pd.DataFrame) -> Figure:
    """R² de la sílice según la información que usa el modelo; en naranjo, las trampas.

    Args:
        metrics: tabla `plant_metrics`.

    Returns:
        Figura.
    """
    fig, (ax,) = _figure(2.3)
    values = [metric(metrics, 1, name, "r2") for name, _, _ in PLANT_BARS]
    bars = ax.barh(range(len(values)), values, color=[c for *_, c in PLANT_BARS], height=0.65)
    ax.bar_label(bars, labels=[number(v, 2) for v in values], padding=3, fontsize=7)
    ax.set_yticks(range(len(values)), labels=[label for _, label, _ in PLANT_BARS])
    ax.tick_params(axis="y", length=0, labelcolor=INK)
    ax.axvline(0, color=SOFT, linewidth=0.8)
    ax.invert_yaxis()
    ax.set_xlim(-0.2, 0.85)
    ax.set_xlabel("R² de la sílice del concentrado")
    ax.grid(axis="y", visible=False)
    return fig


def _tables(gold: Path) -> Callable[..., pd.DataFrame]:
    def read(name: str, columns: list[str] | None = None) -> pd.DataFrame:
        return pd.read_parquet(gold / f"{name}.parquet", columns=columns)

    return read


def build_figures(gold: Path) -> dict[str, Figure]:
    """Todas las figuras, por nombre de archivo.

    Args:
        gold: carpeta de gold.

    Returns:
        Nombre → figura.
    """
    read = _tables(gold)
    with mpl.rc_context(STYLE):
        return {
            "sondajes": drillholes(read("viewer_collars"), read("drillhole_traces")),
            "variogramas": variograms(read("variogram_experimental"), read("variogram_models")),
            "franjas": swaths(read("validation_swaths")),
            "seccion": section(
                read("block_model", ["x", "y", "z", "au_ppb_ok"]), read("pit_surface")
            ),
            "tonelaje-ley": grade_tonnage(read("grade_tonnage_summary")),
            "rajos-anidados": nested_pits(read("nested_pits")),
            "riesgo-van": npv_risk(read("npv_distribution"), read("plan_summary")),
            "sensibilidad": tornado(read("plan_sensitivity")),
            "ml-validacion": ml_schemes(read("ml_grade_metrics")),
            "planta-modelos": plant_models(read("plant_metrics")),
        }


def main(argv: Sequence[str] | None = None) -> int:
    """`make cifras`: figuras en `docs/latex/figuras` (PDF) y `docs/img/informe` (PNG)."""
    argparse.ArgumentParser(description=main.__doc__).parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    root = find_project_root(Path.cwd())
    gold = load_project_config(root / "configs" / "project.yaml").paths.resolve("gold", root)
    pdf, png = root / "docs" / "latex" / "figuras", root / "docs" / "img" / "informe"
    png.mkdir(parents=True, exist_ok=True)
    pdf.mkdir(parents=True, exist_ok=True)
    figures = build_figures(gold)
    for name, figure in figures.items():
        # Sin fecha: el archivo solo cambia si cambia la figura.
        figure.savefig(pdf / f"{name}.pdf", metadata={"CreationDate": None}, dpi=200)
        figure.savefig(png / f"{name}.png", metadata={"Software": None}, dpi=170)
        plt.close(figure)
    logging.info("%d figuras en %s", len(figures), pdf.relative_to(root).as_posix())
    return 0


if __name__ == "__main__":
    sys.exit(main())
