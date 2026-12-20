"""Compósitos por dominio de estimación, método de mejor ajuste (tarea 3.3, PLAN §6 M3).

Diseño en `docs/superpowers/specs/2026-12-20-compositos-design.md`:

1. **Tramos de dominio** (`domain_runs`): intervalos contiguos del mismo dominio; se cortan en un
   cambio de dominio, en un intervalo sin dominio o en un hueco mayor que la tolerancia.
2. **Mejor ajuste** (`build_composites`): un tramo de largo `T` se divide en
   `n = max(1, ⌊T / L + ½⌋)` compósitos iguales. No hay residuos: todo el metal entra.
3. **Ley** ponderada por el largo ensayado de cada intervalo dentro del compósito, con y sin tope
   (`cap_samples` aplica los topes de la EDA a las muestras antes de componer).
4. **Balance de metal** (`metal_balance`): Σ ley · largo ensayado, muestras frente a compósitos.
"""

from collections.abc import Sequence
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

RUN_COLUMNS: Final = ("hole_id", "run_id", "domain", "depth_from", "depth_to")
_TOUCH_M: Final = 1e-9
"""Traslape mínimo (m) para que un intervalo cuente como parte de un compósito (evita los
traslapes de ~1e-15 m que deja el redondeo de los bordes)."""

FloatArray = NDArray[np.float64]


def _value_columns(elements: Sequence[str]) -> list[str]:
    """Columnas de ley: cada elemento sin tope y con tope (`<elemento>_cap`)."""
    return [c for e in elements for c in (e, f"{e}_cap")]


def domain_runs(intervals: pd.DataFrame, tol_m: float) -> pd.DataFrame:
    """Tramos contiguos de un mismo dominio en cada sondaje.

    Args:
        intervals: `hole_id`, `depth_from`, `depth_to` (m) y `domain` (nulo = sin litología).
        tol_m: hueco máximo entre intervalos que no corta el tramo (m).

    Returns:
        Un tramo por fila (`RUN_COLUMNS`), ordenados por sondaje y profundidad; `run_id` numera
        los tramos de cada sondaje desde 0.
    """
    logged = intervals[intervals["domain"].notna()].sort_values(["hole_id", "depth_from"])
    hole = logged["hole_id"].astype(str).to_numpy()
    domain = logged["domain"].astype(str).to_numpy()
    top = logged["depth_from"].to_numpy(dtype=np.float64)
    bottom = logged["depth_to"].to_numpy(dtype=np.float64)
    # El intervalo sin litología se sacó, así que también deja un hueco y corta el tramo.
    new = np.ones(len(logged), dtype=bool)
    new[1:] = (
        (hole[1:] != hole[:-1]) | (domain[1:] != domain[:-1]) | (top[1:] - bottom[:-1] > tol_m)
    )
    run = np.cumsum(new) - 1
    runs = (
        pd.DataFrame({"hole_id": hole, "domain": domain, "top": top, "bottom": bottom, "run": run})
        .groupby("run", sort=True)
        .agg(
            hole_id=("hole_id", "first"),
            domain=("domain", "first"),
            depth_from=("top", "min"),
            depth_to=("bottom", "max"),
        )
        .reset_index(drop=True)
    )
    runs["run_id"] = runs.groupby("hole_id").cumcount()
    return runs[list(RUN_COLUMNS)]


def cap_samples(samples: pd.DataFrame, caps: pd.DataFrame, elements: Sequence[str]) -> pd.DataFrame:
    """Agrega las leyes con tope (`<elemento>_cap`) y `was_capped`.

    Args:
        samples: intervalos con `domain` (litológico) y las columnas de `elements`.
        caps: gold `grade_caps` (`domain`, `element`, `cap_value`, `cap_effective`); solo se
            aplican los topes efectivos.
        elements: columnas de ley (con unidad, p. ej. `au_ppb`).

    Returns:
        Copia de `samples` con `<elemento>_cap` (= ley, o el tope si lo supera) y `was_capped`
        (alguna ley de la muestra superó su tope).
    """
    out = samples.copy()
    capped = np.zeros(len(out), dtype=bool)
    effective = caps[caps["cap_effective"].astype(bool)]
    for element in elements:
        limits = effective[effective["element"] == element].set_index("domain")["cap_value"]
        limit = out["domain"].map(limits).to_numpy(dtype=np.float64, na_value=np.nan)
        values = out[element].to_numpy(dtype=np.float64, na_value=np.nan)
        over = values > limit  # NaN (sin tope o sin ley) da False
        out[f"{element}_cap"] = np.where(over, limit, values)
        capped |= over
    out["was_capped"] = capped
    return out


def _run_composites(top: float, bottom: float, length_m: float) -> tuple[FloatArray, FloatArray]:
    """Bordes del mejor ajuste: `n = max(1, ⌊T/L + ½⌋)` compósitos iguales."""
    n = max(1, int(np.floor((bottom - top) / length_m + 0.5)))
    edges = np.linspace(top, bottom, n + 1)
    return edges[:-1], edges[1:]


def build_composites(
    intervals: pd.DataFrame,
    elements: Sequence[str],
    length_m: float,
    min_coverage: float,
    tol_m: float,
    min_length_fraction: float = 0.0,
) -> pd.DataFrame:
    """Compósitos de largo regular dentro de cada tramo de dominio.

    Args:
        intervals: `hole_id`, `depth_from`, `depth_to` (m), `domain` (de estimación; nulo = sin
            litología), `sample_id` (nulo = sin muestra), `was_capped` y, por elemento, la ley
            sin tope y con tope (`<elemento>_cap`; NaN = sin dato).
        elements: elementos (el primero define la cobertura; p. ej. `au_ppb`).
        length_m: largo objetivo del compósito (m).
        min_coverage: fracción mínima ensayada del primer elemento para `estimable`.
        tol_m: hueco máximo que no corta un tramo (m).
        min_length_fraction: largo mínimo, como fracción de `length_m`, para `estimable`
            (adimensional); los tramos cortos dan compósitos de soporte muy distinto.

    Returns:
        Un compósito por fila: `hole_id`, `run_id`, `domain`, `depth_from`, `depth_to`,
        `length` (m), las leyes (mismas unidades que la entrada), `len_<elemento>` (m ensayados
        de cada elemento), `n_samples` (muestras distintas, por `sample_id`), `length_coverage`
        (0–1), `was_capped` y `estimable` (cobertura y largo suficientes).

    Raises:
        ValueError: si faltan columnas.
    """
    values = _value_columns(elements)
    required = ["hole_id", "depth_from", "depth_to", "domain", "sample_id", "was_capped", *values]
    missing = [c for c in required if c not in intervals.columns]
    if missing:
        raise ValueError(f"faltan columnas para componer: {missing}")
    runs = domain_runs(intervals, tol_m)
    logged = intervals[intervals["domain"].notna()].sort_values(["hole_id", "depth_from"])
    by_hole = {str(h): g for h, g in logged.groupby("hole_id", sort=False)}

    rows: list[dict[str, object]] = []
    for hole_id, run_id, domain, run_top, run_bottom in zip(
        runs["hole_id"].astype(str),
        runs["run_id"].to_numpy(dtype=np.int64),
        runs["domain"].astype(str),
        runs["depth_from"].to_numpy(dtype=np.float64),
        runs["depth_to"].to_numpy(dtype=np.float64),
        strict=True,
    ):
        hole = by_hole[hole_id]
        inside = hole[
            (hole["depth_to"] > run_top)
            & (hole["depth_from"] < run_bottom)
            & (hole["domain"].astype(str) == domain)
        ]
        top = inside["depth_from"].to_numpy(dtype=np.float64)
        bottom = inside["depth_to"].to_numpy(dtype=np.float64)
        starts, ends = _run_composites(float(run_top), float(run_bottom), length_m)
        overlap = np.clip(
            np.minimum(ends[:, None], bottom[None, :]) - np.maximum(starts[:, None], top[None, :]),
            0.0,
            None,
        )
        touches = overlap > _TOUCH_M
        sample_ids = inside["sample_id"].to_numpy(dtype=object)
        sampled = inside["sample_id"].notna().to_numpy()
        capped = inside["was_capped"].fillna(False).to_numpy(dtype=bool)
        block: dict[str, object] = {
            "hole_id": hole_id,
            "run_id": int(run_id),
            "domain": domain,
            "depth_from": starts,
            "depth_to": ends,
            "length": ends - starts,
        }
        for element in elements:
            known = inside[element].notna().to_numpy()
            weight = overlap * known
            assayed = weight.sum(axis=1)
            block[f"len_{element}"] = assayed
            for column in (element, f"{element}_cap"):
                grade = inside[column].to_numpy(dtype=np.float64, na_value=0.0)
                metal = weight @ np.nan_to_num(grade)
                block[column] = np.divide(
                    metal, assayed, out=np.full(len(starts), np.nan), where=assayed > 0
                )
        # Una muestra partida en un contacto litológico está en dos intervalos: cuenta una vez.
        block["n_samples"] = [len(set(sample_ids[row & sampled])) for row in touches]
        block["was_capped"] = (touches & capped).any(axis=1)
        rows.append(block)

    columns = [
        "hole_id",
        "run_id",
        "domain",
        "depth_from",
        "depth_to",
        "length",
        *values,
        *(f"len_{e}" for e in elements),
        "n_samples",
        "length_coverage",
        "was_capped",
        "estimable",
    ]
    if not rows:
        return pd.DataFrame(columns=columns)
    out = pd.concat([pd.DataFrame(block) for block in rows], ignore_index=True)
    out["length_coverage"] = out[f"len_{elements[0]}"] / out["length"]
    out["estimable"] = (out["length_coverage"] >= min_coverage) & (
        out["length"] >= min_length_fraction * length_m
    )
    out["n_samples"] = out["n_samples"].astype(np.int64)
    return out[columns]


def metal_balance(
    intervals: pd.DataFrame, composites: pd.DataFrame, elements: Sequence[str]
) -> pd.DataFrame:
    """Metal (Σ ley · largo ensayado) por dominio y columna de ley, muestras frente a compósitos.

    Args:
        intervals: entrada de `build_composites` (los intervalos sin dominio no cuentan).
        composites: salida de `build_composites`.
        elements: elementos compuestos.

    Returns:
        `domain`, `element` (columna de ley, con y sin tope), `metal_samples`,
        `metal_composites` (unidad de ley · m) y `relative_error` (adimensional; 0 si no hay
        metal).
    """
    logged = intervals[intervals["domain"].notna()]
    length = (logged["depth_to"] - logged["depth_from"]).to_numpy(dtype=np.float64)
    rows = []
    for element in elements:
        for column in (element, f"{element}_cap"):
            sample_metal = (
                pd.Series(
                    length * logged[column].to_numpy(dtype=np.float64, na_value=0.0),
                    index=logged.index,
                )
                .groupby(logged["domain"].astype(str))
                .sum()
            )
            grade = composites[column].to_numpy(dtype=np.float64, na_value=0.0)
            comp_metal = (
                pd.Series(
                    grade * composites[f"len_{element}"].to_numpy(dtype=np.float64),
                    index=composites.index,
                )
                .groupby(composites["domain"].astype(str))
                .sum()
            )
            for domain in sorted(set(sample_metal.index) | set(comp_metal.index)):
                before = float(sample_metal.get(domain, 0.0))
                after = float(comp_metal.get(domain, 0.0))
                error = abs(after - before) / before if before > 0 else abs(after)
                rows.append((domain, column, before, after, error))
    out = pd.DataFrame(
        rows,
        columns=["domain", "element", "metal_samples", "metal_composites", "relative_error"],
    )
    return out.astype(
        {"metal_samples": np.float64, "metal_composites": np.float64, "relative_error": np.float64}
    )


def cumulative_metal_error(
    intervals: pd.DataFrame, composites: pd.DataFrame, elements: Sequence[str]
) -> float:
    """Control independiente del metal de cada compósito, por metal acumulado a lo largo del pozo.

    Para cada sondaje y columna de ley se arma `F(d)` = metal acumulado (Σ ley · largo) desde el
    collar hasta la profundidad `d`, lineal dentro de cada intervalo. El metal de un compósito debe
    ser `F(hasta) − F(desde)`. A diferencia de `metal_balance`, detecta metal asignado al
    compósito equivocado (p. ej. un corrimiento de bordes dentro de un tramo).

    Args:
        intervals: entrada de `build_composites` (solo cuentan los intervalos con dominio).
        composites: salida de `build_composites`.
        elements: elementos compuestos.

    Returns:
        Máximo, sobre compósitos y columnas, de `|metal − (F(hasta) − F(desde))|` dividido por el
        metal total del sondaje en esa columna (adimensional; 0 si no hay compósitos).
    """
    logged = intervals[intervals["domain"].notna()].sort_values(["hole_id", "depth_from"])
    holes = {str(h): g for h, g in logged.groupby("hole_id", sort=False)}
    worst = 0.0
    for hole_id, comps in composites.groupby(composites["hole_id"].astype(str), sort=False):
        hole = holes[hole_id]
        top = hole["depth_from"].to_numpy(dtype=np.float64)
        bottom = hole["depth_to"].to_numpy(dtype=np.float64)
        depths = np.column_stack([top, bottom]).ravel()
        starts = comps["depth_from"].to_numpy(dtype=np.float64)
        ends = comps["depth_to"].to_numpy(dtype=np.float64)
        for element in elements:
            assayed = comps[f"len_{element}"].to_numpy(dtype=np.float64)
            for column in (element, f"{element}_cap"):
                grade = hole[column].to_numpy(dtype=np.float64, na_value=0.0)
                piece = np.nan_to_num(grade) * (bottom - top)
                after = np.cumsum(piece)
                cumulative = np.column_stack([after - piece, after]).ravel()
                expected = np.interp(ends, depths, cumulative) - np.interp(
                    starts, depths, cumulative
                )
                got = np.nan_to_num(comps[column].to_numpy(dtype=np.float64)) * assayed
                total = float(after[-1]) if len(after) else 0.0
                scale = total if total > 0 else 1.0
                worst = max(worst, float(np.abs(got - expected).max(initial=0.0)) / scale)
    return worst
