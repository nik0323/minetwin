"""Contraste del proyecto con modelos ley-tonelaje públicos del USGS (tarea 2.5).

Funciones puras (salvo la lectura de las tablas de origen). Las tablas de depósitos se normalizan
a `DEPOSIT_COLUMNS`:

- `deposit`: nombre del depósito.
- `model`: modelo del USGS (`MODELS`).
- `au_gpt`, `ag_gpt`: ley media del depósito (g/t); `ag_gpt` NaN = no reportada.
- `tonnage_mt`: tonelaje del depósito (producción + reservas/recursos, Mt).
- `lists_as`: la fuente lista As entre sus indicadores geoquímicos (booleano anulable; NA si la
  fuente no lo informa).

Fuentes: Berger y otros (2014), USGS OFR 2014-1074 (sedimentario: general, Carlin y chino) y
Theodore y otros (1991), USGS Bulletin 1930, tabla 2 (Au-skarn, transcrita a mano).
"""

import io
import warnings
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike, NDArray

from minetwin.config import EdaConfig
from minetwin.geostats.declustering import (
    cell_declustering_weights,
    declustering_curve,
    optimal_cell_size,
)
from minetwin.geostats.eda import AU, assayed_segments, grades

DEPOSIT_COLUMNS: Final = ("deposit", "model", "au_gpt", "ag_gpt", "tonnage_mt", "lists_as")
MODELS: Final = ("au_skarn", "sediment_hosted", "sediment_hosted_carlin", "sediment_hosted_chinese")
POSITION_COLUMNS: Final = (
    "model",
    "kind",
    "label",
    "au_gpt",
    "percentile",
    "n_deposits",
    "model_median_au_gpt",
)
SEGMENT_COLUMNS: Final = (
    "hole_id",
    "domain",
    "x_mid",
    "y_mid",
    "z_mid",
    "length",
    "au_gpt",
    "ag_gpt",
)
SEDIMENT_HOSTED_MEMBER: Final = "ofr2014-1074_appendixes/Appendix 2. Sediment-hosted Au DB.xlsx"


_NOT_DETERMINED: Final = frozenset({"", "n.d.", "nd", "n.d"})


def _lists_as(indicators: object) -> object:
    # Celda vacía o "n.d." (no determinado) = no se sabe, no "sin As".
    if not isinstance(indicators, str) or indicators.strip().lower() in _NOT_DETERMINED:
        return pd.NA
    return "As" in {item.strip() for item in indicators.split(",")}


def read_sediment_hosted(archive: Path) -> pd.DataFrame:
    """Depósitos de oro en sedimentos del USGS OFR 2014-1074 (apéndice 2).

    Cada depósito aparece en el modelo general (`sediment_hosted`) y en el de su subtipo
    (`sediment_hosted_carlin` o `sediment_hosted_chinese`). Se excluyen los depósitos sin ley de Au.
    `AgToGrade` = 0 significa "no reportada" (NaN).

    Args:
        archive: zip de los apéndices (`ofr2014-1074_appendixes.zip`).

    Returns:
        Tabla con `DEPOSIT_COLUMNS`.
    """
    with zipfile.ZipFile(archive) as zf, warnings.catch_warnings():
        # El xlsx del USGS no trae estilo por defecto; openpyxl avisa y usa el suyo (inofensivo).
        warnings.filterwarnings("ignore", message="Workbook contains no default style")
        raw = pd.read_excel(io.BytesIO(zf.read(SEDIMENT_HOSTED_MEMBER)))
    raw = raw[raw["AuToGrade"].notna()]
    base = pd.DataFrame(
        {
            "deposit": raw["NameDeposit"].astype(str).str.strip(),
            "au_gpt": raw["AuToGrade"].astype(float),
            "ag_gpt": raw["AgToGrade"].astype(float).replace(0.0, np.nan),
            "tonnage_mt": raw["TotalTonnage"].astype(float),
            "lists_as": pd.Series(
                [_lists_as(v) for v in raw["GeochemicalIndicators"]],
                index=raw.index,
                dtype="boolean",
            ),
        }
    )
    subtype = raw["Subtype"].astype(str).str.strip().str.lower()
    general = base.assign(model="sediment_hosted")
    by_subtype = base.assign(model="sediment_hosted_" + subtype.to_numpy())
    out = pd.concat([general, by_subtype], ignore_index=True)
    return out.loc[:, list(DEPOSIT_COLUMNS)]


def read_au_skarn(csv: Path) -> pd.DataFrame:
    """Depósitos Au-skarn del USGS Bulletin 1930 (tabla 2, transcrita a mano).

    Args:
        csv: tabla `deposit, au_gpt, ag_gpt (vacío = no cuantificada), tonnage_t, source_page`;
            las líneas que empiezan con `#` son comentarios.

    Returns:
        Tabla con `DEPOSIT_COLUMNS` (`tonnage_mt` = `tonnage_t` / 1e6; `lists_as` NA).
    """
    raw = pd.read_csv(csv, comment="#")
    out = pd.DataFrame(
        {
            "deposit": raw["deposit"].astype(str),
            "model": "au_skarn",
            "au_gpt": raw["au_gpt"].astype(float),
            "ag_gpt": raw["ag_gpt"].astype(float),
            "tonnage_mt": raw["tonnage_t"].astype(float) / 1e6,
            "lists_as": pd.Series([pd.NA] * len(raw), index=raw.index, dtype="boolean"),
        }
    )
    return out.loc[:, list(DEPOSIT_COLUMNS)]


@dataclass(frozen=True)
class CutoffGrade:
    """Ley "tipo depósito" del proyecto sobre una ley de corte.

    Attributes:
        cutoff_gpt: ley de corte (g/t Au).
        mean_au_gpt: media ponderada de Au de los segmentos sobre el corte (g/t; NaN si no hay).
        mean_ag_gpt: media ponderada de Ag de esos segmentos con dato de Ag (g/t; NaN si no hay).
        metres: largo de los segmentos sobre el corte (m).
        fraction_metres: `metres` / largo de todos los segmentos (adimensional).
    """

    cutoff_gpt: float
    mean_au_gpt: float
    mean_ag_gpt: float
    metres: float
    fraction_metres: float


def percentile_rank(value: float, reference: ArrayLike) -> float:
    """Porcentaje de depósitos con ley menor o igual a `value`.

    Args:
        value: ley del proyecto (misma unidad que `reference`).
        reference: leyes de los depósitos del modelo (se ignoran los NaN).

    Returns:
        Percentil empírico (0–100); NaN si `value` es NaN o la referencia está vacía.
    """
    ref = np.asarray(reference, dtype=np.float64)
    ref = ref[~np.isnan(ref)]
    if np.isnan(value) or ref.size == 0:
        return float("nan")
    return float(100.0 * np.count_nonzero(ref <= value) / ref.size)


def _domain_caps(caps: pd.DataFrame, element: str, domains: pd.Series) -> NDArray[np.float64]:
    effective = caps[(caps["element"] == element) & caps["cap_effective"].astype(bool)]
    limit = domains.map(dict(zip(effective["domain"], effective["cap_value"], strict=True)))
    return limit.to_numpy(dtype=np.float64, na_value=np.inf)


def capped_segments(
    merged: pd.DataFrame, caps: pd.DataFrame, factor: float, au_dl_ppb: float
) -> pd.DataFrame:
    """Segmentos ensayados con Au y Ag topados por dominio, en g/t.

    Args:
        merged: tabla `intervals_merged` (Au en ppb, Ag en ppm).
        caps: tabla `grade_caps` (`domain, element, cap_effective, cap_value` en la unidad del
            elemento); se aplican los topes de `au_ppb` y `ag_ppm` con `cap_effective`.
        factor: fracción del límite de detección para los censurados (adimensional).
        au_dl_ppb: límite de detección de Au (ppb).

    Returns:
        `SEGMENT_COLUMNS` (largo en m; Au y Ag en g/t), sin las filas sin Au.
    """
    frame = assayed_segments(merged)
    au_ppb = grades(frame, AU, factor, au_dl_ppb)
    ag_ppm = frame["ag_ppm"].to_numpy(dtype=np.float64, na_value=np.nan)
    out = frame.loc[:, ["hole_id", "domain", "x_mid", "y_mid", "z_mid", "length"]].copy()
    out["au_gpt"] = np.minimum(au_ppb, _domain_caps(caps, AU, frame["domain"])) / 1000.0
    out["ag_gpt"] = np.minimum(ag_ppm, _domain_caps(caps, "ag_ppm", frame["domain"]))
    keep = out["au_gpt"].notna()
    return out.loc[keep].reset_index(drop=True)


def global_declustering_weights(
    segments: pd.DataFrame, config: EdaConfig
) -> tuple[NDArray[np.float64], float | None]:
    """Pesos de desagrupamiento (Au) de un conjunto de segmentos (grilla de `configs/eda.yaml`).

    Mismo criterio que la EDA: el tamaño de celda que minimiza la media de Au.

    Args:
        segments: salida de `capped_segments` (todo el proyecto o un dominio).
        config: parámetros de la EDA (tamaños de celda, orígenes, anisotropía).

    Returns:
        `(pesos en m, lado de celda en m)`. Si ninguna celda baja la media de Au ponderada por
        largo, los pesos son los largos y el lado es `None`.
    """
    coords = segments[["x_mid", "y_mid", "z_mid"]].to_numpy(dtype=np.float64)
    lengths = segments["length"].to_numpy(dtype=np.float64)
    au = segments["au_gpt"].to_numpy(dtype=np.float64)
    d = config.declustering
    curve = declustering_curve(
        coords, lengths, au, d.cell_sizes_m, n_offsets=d.n_offsets, anisotropy_z=d.anisotropy_z
    )
    size = optimal_cell_size(curve)
    lowest = float(curve.loc[curve["cell_size_m"] == size, "declustered_mean"].iloc[0])
    naive = float(np.sum(lengths * au) / lengths.sum())
    if lowest >= naive * (1 - 1e-9):
        return lengths, None
    weights = cell_declustering_weights(
        coords, lengths, cell_size=size, n_offsets=d.n_offsets, anisotropy_z=d.anisotropy_z
    )
    return weights, size


def _weighted_mean(values: NDArray[np.float64], weights: NDArray[np.float64]) -> float:
    keep = ~np.isnan(values)
    if not keep.any():
        return float("nan")
    return float(np.sum(values[keep] * weights[keep]) / weights[keep].sum())


def deposit_type_grade(
    segments: pd.DataFrame, weights: NDArray[np.float64], cutoff_gpt: float
) -> CutoffGrade:
    """Ley "tipo depósito": media ponderada de los segmentos con Au ≥ corte.

    Args:
        segments: `length` (m), `au_gpt`, `ag_gpt` (g/t).
        weights: peso de cada segmento (m; largos o desagrupados).
        cutoff_gpt: ley de corte (g/t Au).

    Returns:
        Ley sobre el corte; NaN y 0 m si ningún segmento lo supera.
    """
    au = segments["au_gpt"].to_numpy(dtype=np.float64)
    ag = segments["ag_gpt"].to_numpy(dtype=np.float64)
    lengths = segments["length"].to_numpy(dtype=np.float64)
    above = au >= cutoff_gpt
    w = np.asarray(weights, dtype=np.float64)
    metres = float(lengths[above].sum())
    return CutoffGrade(
        cutoff_gpt=cutoff_gpt,
        mean_au_gpt=_weighted_mean(au[above], w[above]),
        mean_ag_gpt=_weighted_mean(ag[above], w[above]),
        metres=metres,
        fraction_metres=metres / float(lengths.sum()),
    )


def domain_reference_grades(segments: pd.DataFrame, config: EdaConfig) -> pd.DataFrame:
    """Ley B por dominio: media de Au topada y desagrupada dentro del dominio, sin corte.

    Los dominios con menos de `config.min_samples` segmentos no se desagrupan (pesos = largos),
    como en la EDA.

    Args:
        segments: salida de `capped_segments`.
        config: parámetros de la EDA (desagrupamiento y `min_samples`).

    Returns:
        `domain` (orden alfabético), `au_gpt` (g/t), `cell_size_m` (m; NaN = sin desagrupar).
    """
    rows = []
    for domain, group in segments.groupby("domain", sort=True):
        if len(group) >= config.min_samples:
            weights, size = global_declustering_weights(group, config)
        else:
            weights, size = group["length"].to_numpy(dtype=np.float64), None
        au = group["au_gpt"].to_numpy(dtype=np.float64)
        rows.append(
            {
                "domain": str(domain),
                "au_gpt": _weighted_mean(au, weights),
                "cell_size_m": float("nan") if size is None else size,
            }
        )
    return pd.DataFrame(rows, columns=["domain", "au_gpt", "cell_size_m"])


def au_ag_ratio(au_gpt: ArrayLike, ag_gpt: ArrayLike) -> float:
    """Mediana de la razón Au/Ag sobre los pares con Ag reportada (> 0).

    Args:
        au_gpt: leyes de Au (g/t).
        ag_gpt: leyes de Ag (g/t); NaN o 0 = no reportada.

    Returns:
        Mediana de Au/Ag (adimensional); NaN si no hay pares.
    """
    au = np.asarray(au_gpt, dtype=np.float64)
    ag = np.asarray(ag_gpt, dtype=np.float64)
    keep = ~np.isnan(au) & ~np.isnan(ag) & (ag > 0)
    if not keep.any():
        return float("nan")
    return float(np.median(au[keep] / ag[keep]))


def model_positions(
    grade_a: Mapping[float, CutoffGrade], grade_b: pd.DataFrame, deposits: pd.DataFrame
) -> pd.DataFrame:
    """Posición percentil de las leyes A (por corte) y B (por dominio y base) en cada modelo.

    Args:
        grade_a: ley tipo depósito por corte (g/t).
        grade_b: salida de `domain_reference_grades` (`domain`, `au_gpt`).
        deposits: tablas del USGS (`DEPOSIT_COLUMNS`).

    Returns:
        `POSITION_COLUMNS`: `kind` = `A` (`label` = corte en g/t) o `B` (`label` = dominio);
        `percentile` 0–100; mediana y n del modelo.
    """
    candidates: list[tuple[str, str, float]] = [
        ("A", f"{cutoff:g}", grade.mean_au_gpt) for cutoff, grade in grade_a.items()
    ]
    candidates += [
        ("B", str(domain), float(au))
        for domain, au in zip(grade_b["domain"], grade_b["au_gpt"].astype(float), strict=True)
    ]
    rows = []
    for model, group in deposits.groupby("model", sort=True):
        reference = group["au_gpt"].to_numpy(dtype=np.float64)
        for kind, label, value in candidates:
            rows.append(
                {
                    "model": model,
                    "kind": kind,
                    "label": label,
                    "au_gpt": value,
                    "percentile": percentile_rank(value, reference),
                    "n_deposits": len(group),
                    "model_median_au_gpt": float(np.median(reference)),
                }
            )
    return pd.DataFrame(rows, columns=list(POSITION_COLUMNS))
