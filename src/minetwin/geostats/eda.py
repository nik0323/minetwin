"""EDA de leyes por dominio: estadísticas, desagrupamiento, topes, censurados y correlaciones.

Tarea 2.4 (PLAN §6 M3). Entrada: `intervals_merged` (gold, tarea 2.2); se usan los segmentos con
ensayo y dominio, ponderados por su largo (m). Funciones puras: la E/S está en
`minetwin.geostats.eda_io`.

- **raw:** estadística ponderada por largo, con Au censurado imputado (`factor · DL`).
- **declustered:** pesos de desagrupamiento por celdas con el tamaño que minimiza la media de Au
  del dominio, calculados para cada elemento sobre las filas con dato. Si ninguna celda baja la
  media de Au (`not_needed`), se usan los largos.
- **capped:** leyes topadas según `select_cap` (Parrish + percentil configurado), ponderadas por
  largo. Si Parrish no pide tope, coincide con raw.

Los dominios con menos de `min_samples` muestras, y los elementos con menos de `min_samples` valores
no nulos en un dominio, solo tienen `raw`.
"""

from dataclasses import dataclass
from itertools import combinations
from typing import Final

import numpy as np
import pandas as pd

from minetwin.config import EdaConfig
from minetwin.geostats.capping import CapDecision, select_cap
from minetwin.geostats.declustering import (
    cell_declustering_weights,
    declustering_curve,
    optimal_cell_size,
)
from minetwin.geostats.stats import QUANTILES, UnivariateStats, impute_censored, weighted_stats

BASES: Final = ("raw", "declustered", "capped")
STATS_COLUMNS: Final = (
    "domain",
    "element",
    "basis",
    "n",
    "total_weight_m",
    "mean",
    "std",
    "cv",
    "min",
    *(f"p{q}" for q in QUANTILES),
    "max",
)
CRITERIA_COLUMNS: Final = (
    "top_decile_gt_40pct",
    "top_decile_gt_2_3x_ninth",
    "top_percentile_gt_10pct",
    "top_percentile_gt_1_75x_next",
)
CAPS_COLUMNS: Final = (
    "domain",
    "element",
    "cap_needed",
    "cap_effective",
    "percentile",
    "cap_value",
    "n_capped",
    "metal_removed_pct",
    "mean_before",
    "mean_after",
    "cv_before",
    "cv_after",
    *CRITERIA_COLUMNS,
)
CURVE_COLUMNS: Final = ("domain", "cell_size_m", "declustered_mean", "optimal", "status")
SENSITIVITY_COLUMNS: Final = ("domain", "factor", "mean_au_ppb", "cv_au")
CORRELATION_COLUMNS: Final = ("domain", "element_a", "element_b", "spearman")
UPPER_LIMIT_COLUMNS: Final = ("domain", "element", "n_at_limit")
AU: Final = "au_ppb"
_REQUIRED: Final = ("domain", "sample_id", "x_mid", "y_mid", "z_mid", "length", AU, "au_below_dl")


@dataclass(frozen=True)
class EdaResult:
    """Tablas de la EDA.

    Attributes:
        stats: `domain, element, basis, n, total_weight_m, mean, std, cv, min, p10…p99, max`
            (leyes en la unidad de `element`).
        caps: `domain, element, cap_needed, cap_effective` (el tope topa alguna muestra),
            `percentile, cap_value, n_capped, metal_removed_pct, mean_before, mean_after,
            cv_before, cv_after` y los cuatro criterios de Parrish.
        declustering: `domain, cell_size_m, declustered_mean` (Au, ppb), `optimal`, `status`
            (`applied`, `edge`, `not_needed`).
        censored_sensitivity: `domain, factor, mean_au_ppb, cv_au`.
        correlations: `domain, element_a, element_b, spearman`.
        upper_limit: `domain, element, n_at_limit`: valores en ppm iguales o mayores que el
            límite superior del laboratorio (vienen capeados).
    """

    stats: pd.DataFrame
    caps: pd.DataFrame
    declustering: pd.DataFrame
    censored_sensitivity: pd.DataFrame
    correlations: pd.DataFrame
    upper_limit: pd.DataFrame


def assayed_segments(merged: pd.DataFrame) -> pd.DataFrame:
    """Segmentos con ensayo y dominio.

    Args:
        merged: tabla `intervals_merged`.

    Returns:
        Copia filtrada.
    """
    missing = [c for c in _REQUIRED if c not in merged.columns]
    if missing:
        raise ValueError(f"faltan columnas en intervals_merged: {missing}")
    keep = merged["sample_id"].notna() & merged["domain"].notna()
    return merged.loc[keep].reset_index(drop=True)


def grades(frame: pd.DataFrame, element: str, factor: float, au_dl_ppb: float) -> np.ndarray:
    """Leyes de un elemento; para Au, censuradas imputadas como `factor · DL`.

    Args:
        frame: segmentos con la columna `element` (y `au_below_dl` para Au).
        element: columna de ley (p. ej. `au_ppb`).
        factor: fracción del DL a imputar.
        au_dl_ppb: límite de detección de Au (ppb).

    Returns:
        Arreglo de leyes (NaN = sin dato).
    """
    values = frame[element].to_numpy(dtype=np.float64, na_value=np.nan)
    if element == AU:
        below = frame["au_below_dl"].fillna(False).to_numpy(dtype=bool)
        values = impute_censored(values, below, factor, au_dl_ppb)
    return values


def _stats_row(domain: str, element: str, basis: str, s: UnivariateStats) -> dict[str, object]:
    row: dict[str, object] = {
        "domain": domain,
        "element": element,
        "basis": basis,
        "n": s.n,
        "total_weight_m": s.total_weight,
        "mean": s.mean,
        "std": s.std,
        "cv": s.cv,
        "min": s.minimum,
    }
    row.update({f"p{q}": s.quantiles[q] for q in QUANTILES})
    row["max"] = s.maximum
    return row


def _cap_row(domain: str, element: str, d: CapDecision) -> dict[str, object]:
    return {
        "domain": domain,
        "element": element,
        "cap_needed": d.cap_needed,
        "cap_effective": d.cap_needed and d.effect.n_capped > 0,
        "percentile": d.percentile,
        "cap_value": d.cap_value if d.cap_value is not None else np.nan,
        "n_capped": d.effect.n_capped,
        "metal_removed_pct": d.effect.metal_removed_pct,
        "mean_before": d.effect.mean_before,
        "mean_after": d.effect.mean_after,
        "cv_before": d.effect.cv_before,
        "cv_after": d.effect.cv_after,
        **d.parrish.criteria,
    }


def _spearman(a: pd.Series, b: pd.Series) -> float:
    """Correlación de Spearman sobre los pares completos (rangos promedio en empates).

    Returns:
        Coeficiente en [−1, 1]; NaN con menos de 3 pares o con una variable constante.
    """
    pairs = pd.DataFrame({"a": a, "b": b}).dropna()
    if len(pairs) < 3:
        return float("nan")
    ra, rb = pairs["a"].rank(method="average"), pairs["b"].rank(method="average")
    if ra.std() == 0 or rb.std() == 0:
        return float("nan")
    return float(np.corrcoef(ra.to_numpy(), rb.to_numpy())[0, 1])


def _declustering(
    domain: str,
    coords: np.ndarray,
    lengths: np.ndarray,
    au: np.ndarray | None,
    config: EdaConfig,
    curves: list[pd.DataFrame],
) -> tuple[str | None, float | None]:
    """Curva de desagrupamiento de Au del dominio y decisión.

    Estados: `applied` (el mínimo baja la media y no está en el borde del rango), `edge` (el
    mínimo es la celda más grande probada: conviene ampliar el rango), `not_needed` (ninguna celda
    baja la media ponderada por largo: no hay sobremuestreo de alta ley y se usan los largos).

    Returns:
        `(estado, lado de celda en m)`; `(None, None)` si hay menos de `min_samples` valores de Au.
        Con `not_needed`, el lado es `None`. Agrega la curva a `curves`.
    """
    if au is None:
        return None, None
    valid = ~np.isnan(au)
    if np.count_nonzero(valid) < config.min_samples:
        return None, None
    d = config.declustering
    curve = declustering_curve(
        coords, lengths, au, d.cell_sizes_m, n_offsets=d.n_offsets, anisotropy_z=d.anisotropy_z
    )
    naive = float(np.sum(lengths[valid] * au[valid]) / lengths[valid].sum())
    size = optimal_cell_size(curve)
    lowest = float(curve.loc[curve["cell_size_m"] == size, "declustered_mean"].iloc[0])
    if lowest >= naive * (1 - 1e-9):
        status, best = "not_needed", None
    elif size == max(d.cell_sizes_m):
        status, best = "edge", size
    else:
        status, best = "applied", size
    curve.insert(0, "domain", domain)
    curve["optimal"] = (curve["cell_size_m"] == size) & (status != "not_needed")
    curve["status"] = status
    curves.append(curve)
    return status, best


def build_eda(merged: pd.DataFrame, config: EdaConfig, au_dl_ppb: float) -> EdaResult:
    """EDA completa por dominio y elemento.

    Args:
        merged: tabla `intervals_merged` (leyes en ppb/ppm, coordenadas en m, largo en m).
        config: parámetros de `configs/eda.yaml`.
        au_dl_ppb: límite de detección de Au (ppb, `configs/silver.yaml`).

    Returns:
        Tablas de estadísticas, topes, curvas de desagrupamiento, sensibilidad y correlaciones.
    """
    missing = [e for e in config.elements if e not in merged.columns]
    if missing:
        raise ValueError(f"faltan columnas de ley en intervals_merged: {missing}")
    segments = assayed_segments(merged)
    factor = config.censored.factor
    stats_rows: list[dict[str, object]] = []
    cap_rows: list[dict[str, object]] = []
    curves: list[pd.DataFrame] = []
    sensitivity: list[dict[str, object]] = []
    correlations: list[dict[str, object]] = []
    upper_limit: list[dict[str, object]] = []

    for domain, frame in segments.groupby("domain", sort=True):
        name = str(domain)
        lengths = frame["length"].to_numpy(dtype=np.float64)
        coords = frame[["x_mid", "y_mid", "z_mid"]].to_numpy(dtype=np.float64)
        grades_by = {e: grades(frame, e, factor, au_dl_ppb) for e in config.elements}
        grades_by = {e: v for e, v in grades_by.items() if not np.all(np.isnan(v))}
        large = len(frame) >= config.min_samples

        status, best = _declustering(name, coords, lengths, grades_by.get(AU), config, curves)

        for element, values in grades_by.items():
            if element.endswith("_ppm"):
                at_limit = int(np.count_nonzero(values >= config.upper_limit_ppm))
                if at_limit:
                    upper_limit.append({"domain": name, "element": element, "n_at_limit": at_limit})
            stats_rows.append(_stats_row(name, element, "raw", weighted_stats(values, lengths)))
            valid = ~np.isnan(values)
            if not large or np.count_nonzero(valid) < config.min_samples:
                continue
            if status is not None:
                # Pesos sobre las filas con dato de este elemento (metros reales del elemento).
                weights = (
                    lengths[valid]
                    if best is None
                    else cell_declustering_weights(
                        coords[valid],
                        lengths[valid],
                        cell_size=best,
                        n_offsets=config.declustering.n_offsets,
                        anisotropy_z=config.declustering.anisotropy_z,
                    )
                )
                stats_rows.append(
                    _stats_row(name, element, "declustered", weighted_stats(values[valid], weights))
                )
            decision = select_cap(values, lengths, config.capping.percentile_for(name))
            cap_rows.append(_cap_row(name, element, decision))
            cap = decision.cap_value if decision.cap_value is not None else np.inf
            stats_rows.append(
                _stats_row(
                    name, element, "capped", weighted_stats(np.minimum(values, cap), lengths)
                )
            )

        if AU in grades_by:
            raw_au = frame[AU].to_numpy(dtype=np.float64, na_value=np.nan)
            below = frame["au_below_dl"].fillna(False).to_numpy(dtype=bool)
            for f in config.censored.sensitivity_factors:
                s = weighted_stats(impute_censored(raw_au, below, f, au_dl_ppb), lengths)
                sensitivity.append(
                    {"domain": name, "factor": f, "mean_au_ppb": s.mean, "cv_au": s.cv}
                )

        table = pd.DataFrame(grades_by)
        for a, b in combinations(list(grades_by), 2):
            rho = _spearman(table[a], table[b])
            if not np.isnan(rho):
                correlations.append(
                    {"domain": name, "element_a": a, "element_b": b, "spearman": rho}
                )

    curve_frame = (
        pd.concat(curves, ignore_index=True) if curves else pd.DataFrame(columns=CURVE_COLUMNS)
    )
    return EdaResult(
        stats=pd.DataFrame(stats_rows, columns=STATS_COLUMNS),
        caps=pd.DataFrame(cap_rows, columns=CAPS_COLUMNS),
        declustering=curve_frame,
        censored_sensitivity=pd.DataFrame(sensitivity, columns=SENSITIVITY_COLUMNS),
        correlations=pd.DataFrame(correlations, columns=CORRELATION_COLUMNS),
        upper_limit=pd.DataFrame(upper_limit, columns=UPPER_LIMIT_COLUMNS),
    )
