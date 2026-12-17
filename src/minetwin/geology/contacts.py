"""Análisis de contactos entre dominios: perfiles de ley y contacto duro o blando (tarea 3.1).

PLAN §6 M2. Diseño en `docs/superpowers/specs/2026-12-17-validacion-dominios-design.md`.

- **Contacto:** cambio de dominio entre dos cuerpos litológicos contiguos de un sondaje (cuerpo =
  tramos seguidos del mismo dominio, sin huecos mayores que la tolerancia).
- **Perfil:** ley media de Au ponderada por largo según la distancia al contacto, medida a lo largo
  del sondaje y solo dentro del cuerpo de cada lado. Para el par `A|B` (orden alfabético) el lado A
  tiene distancia negativa y el lado B positiva; la distancia es el centro de la clase (m).
- **Clasificación:** salto de ley con signo `ln(B / A)` entre las medias de los dos lados, cerca
  del contacto (`|d| ≤ near_m`) y lejos (`near_m < |d| ≤ max_distance_m`); contraste =
  `exp(|salto|)` (razón entre la media mayor y la menor). Retención = salto cerca / salto lejos:
  la fracción del salto lejano que se conserva junto al contacto.
  - **sin contraste:** ni lejos ni cerca hay un contraste ≥ `min_contrast`.
  - **anomalía de contacto:** lejos no hay contraste pero cerca sí (enriquecimiento o
    empobrecimiento solo junto al borde).
  - **invertido:** retención negativa: cerca del borde manda el otro lado.
  - **duro:** retención ≥ `hard_ratio` (puede pasar de 1: realce junto al contacto).
  - **blando:** retención entre 0 y `hard_ratio`: la ley converge hacia el contacto.
  - **sin datos:** menos de `min_contacts` contactos o de `min_metres` m en alguna franja.
- Un tramo de un cuerpo delgado aporta a los dos contactos del cuerpo; si ambos son del mismo par,
  sus metros cuentan dos veces (práctica habitual en perfiles de contacto).

Funciones puras. Unidades: profundidades y distancias en m; Au en g/t.
"""

import math
from typing import Final

import numpy as np
import pandas as pd

from minetwin.config import ContactConfig
from minetwin.geostats.eda import AU, grades

CONTACT_COLUMNS: Final = (
    "hole_id",
    "depth_m",
    "upper",
    "lower",
    "upper_top_m",
    "lower_bottom_m",
)
PROFILE_COLUMNS: Final = ("pair", "domain", "distance_m", "au_gpt", "metres", "n_contacts")
CLASS_COLUMNS: Final = (
    "pair",
    "domain_a",
    "domain_b",
    "n_contacts",
    "near_a_gpt",
    "near_b_gpt",
    "far_a_gpt",
    "far_b_gpt",
    "min_metres",
    "contrast_near",
    "contrast_far",
    "retention",
    "kind",
)
KINDS: Final = (
    "duro",
    "blando",
    "invertido",
    "anomalía de contacto",
    "sin contraste",
    "sin datos",
)


def _bodies(merged: pd.DataFrame, tolerance_m: float) -> pd.DataFrame:
    """Cuerpos litológicos: tramos contiguos del mismo dominio, unidos.

    Columnas `hole_id, top, bottom, domain`, en orden de sondaje y profundidad.
    """
    rock = merged.loc[merged["domain"].notna(), ["hole_id", "depth_from", "depth_to", "domain"]]
    rock = rock.sort_values(["hole_id", "depth_from"]).reset_index(drop=True)
    new_hole = rock["hole_id"].ne(rock["hole_id"].shift())
    gap = (rock["depth_from"] - rock["depth_to"].shift()).abs() > tolerance_m
    changed = rock["domain"].ne(rock["domain"].shift())
    body = (new_hole | gap | changed).cumsum()
    return (
        rock.groupby(body, sort=False)
        .agg(
            hole_id=("hole_id", "first"),
            top=("depth_from", "min"),
            bottom=("depth_to", "max"),
            domain=("domain", "first"),
        )
        .reset_index(drop=True)
    )


def find_contacts(merged: pd.DataFrame, tolerance_m: float) -> pd.DataFrame:
    """Contactos entre cuerpos litológicos contiguos de distinto dominio.

    Args:
        merged: gold `intervals_merged` (`hole_id`, `depth_from`, `depth_to` en m; `domain`).
        tolerance_m: separación máxima entre cuerpos para considerarlos contiguos (m).

    Returns:
        `CONTACT_COLUMNS`: profundidad del contacto (m), dominio de arriba y de abajo, y los
        límites de los dos cuerpos (techo del de arriba, piso del de abajo).
    """
    bodies = _bodies(merged, tolerance_m)
    below = bodies.shift(-1)
    is_contact = (
        bodies["hole_id"].eq(below["hole_id"])
        & bodies["domain"].ne(below["domain"])
        & (below["top"] - bodies["bottom"]).abs().le(tolerance_m)
    )
    upper, lower = bodies[is_contact], below[is_contact]
    out = pd.DataFrame(
        {
            "hole_id": upper["hole_id"].astype(str).to_numpy(),
            "depth_m": upper["bottom"].astype(float).to_numpy(),
            "upper": upper["domain"].astype(str).to_numpy(),
            "lower": lower["domain"].astype(str).to_numpy(),
            "upper_top_m": upper["top"].astype(float).to_numpy(),
            "lower_bottom_m": lower["bottom"].astype(float).to_numpy(),
        }
    )
    return out.loc[:, list(CONTACT_COLUMNS)]


def _pair(a: str, b: str) -> tuple[str, str]:
    first, second = sorted((a, b))
    return first, second


def contact_profiles(
    merged: pd.DataFrame,
    contacts: pd.DataFrame,
    config: ContactConfig,
    factor: float,
    dl_ppb: float,
) -> pd.DataFrame:
    """Perfiles de ley de Au contra la distancia al contacto, por par de dominios.

    Cada tramo ensayado aporta a los contactos de su cuerpo (techo y piso), según la distancia de
    su punto medio al contacto.

    Args:
        merged: gold `intervals_merged` (Au en ppb, `au_below_dl`, `domain`).
        contacts: salida de `find_contacts`.
        config: parámetros del análisis.
        factor: fracción del límite de detección para el Au censurado (adimensional).
        dl_ppb: límite de detección de Au (ppb).

    Returns:
        `PROFILE_COLUMNS`: par `A|B`, dominio del lado, distancia con signo (centro de la clase,
        m), Au medio ponderado por largo (g/t), metros y contactos que aportan a la clase.
    """
    assayed = merged[merged["sample_id"].notna() & merged["domain"].notna()].copy()
    assayed["au_gpt"] = grades(assayed, AU, factor, dl_ppb) / 1000.0
    assayed = assayed[assayed["au_gpt"].notna()]
    assayed["mid"] = (assayed["depth_from"] + assayed["depth_to"]) / 2.0
    assayed["length"] = assayed["depth_to"] - assayed["depth_from"]
    by_hole = {str(h): g for h, g in assayed.groupby("hole_id", sort=False)}
    rows: list[pd.DataFrame] = []
    for index, record in enumerate(contacts.to_dict("records")):
        hole = by_hole.get(str(record["hole_id"]))
        if hole is None:
            continue
        upper, lower = str(record["upper"]), str(record["lower"])
        depth = float(record["depth_m"])
        a, _ = _pair(upper, lower)
        pair = "|".join(_pair(upper, lower))
        sides = (
            (upper, float(record["upper_top_m"]), depth, depth - hole["mid"]),
            (lower, depth, float(record["lower_bottom_m"]), hole["mid"] - depth),
        )
        for domain, top, bottom, distance in sides:
            inside = (hole["mid"] > top) & (hole["mid"] < bottom) & (hole["domain"] == domain)
            inside &= distance <= config.max_distance_m
            part = hole.loc[inside, ["au_gpt", "length"]].copy()
            # La última clase es cerrada: un tramo justo en `max_distance_m` va a ella.
            last = round(config.max_distance_m / config.bin_m) - 1
            bins = np.minimum(np.floor(distance[inside] / config.bin_m), last)
            center = (bins + 0.5) * config.bin_m
            part["distance_m"] = -center if domain == a else center
            part["domain"] = domain
            part["pair"] = pair
            part["contact"] = index
            rows.append(part)
    if not rows:
        return pd.DataFrame(columns=list(PROFILE_COLUMNS))
    points = pd.concat(rows, ignore_index=True)
    points["metal"] = points["au_gpt"] * points["length"]
    grouped = points.groupby(["pair", "domain", "distance_m"], sort=True).agg(
        metal=("metal", "sum"), metres=("length", "sum"), n_contacts=("contact", "nunique")
    )
    out = grouped.reset_index()
    out["au_gpt"] = out["metal"] / out["metres"]
    return out.loc[:, list(PROFILE_COLUMNS)].sort_values(["pair", "distance_m"], ignore_index=True)


def _side_mean(profile: pd.DataFrame, mask: "pd.Series[bool]") -> tuple[float, float]:
    """Media ponderada por metros y metros de las clases elegidas."""
    part = profile[mask]
    metres = float(part["metres"].sum())
    if metres <= 0:
        return float("nan"), 0.0
    return float((part["au_gpt"] * part["metres"]).sum() / metres), metres


def _log_jump(a: float, b: float) -> float:
    """Salto de ley con signo, `ln(b / a)`: positivo si B tiene más ley que A."""
    if math.isnan(a) or math.isnan(b) or min(a, b) <= 0:
        return float("nan")
    return math.log(b / a)


def _kind(jump_near: float, jump_far: float, config: ContactConfig) -> tuple[str, float]:
    """Tipo de contacto y retención (`salto cerca / salto lejos`, con signo)."""
    threshold = math.log(config.min_contrast)
    far_flat = abs(jump_far) < threshold or jump_far == 0.0
    near_flat = abs(jump_near) < threshold or jump_near == 0.0
    if far_flat:
        return ("sin contraste" if near_flat else "anomalía de contacto"), float("nan")
    retention = jump_near / jump_far
    if retention < 0:
        return "invertido", retention
    return ("duro" if retention >= config.hard_ratio else "blando"), retention


def classify_contacts(
    profiles: pd.DataFrame, contacts: pd.DataFrame, config: ContactConfig
) -> pd.DataFrame:
    """Clasifica cada par de dominios en duro, blando, sin contraste o sin datos.

    Args:
        profiles: salida de `contact_profiles`.
        contacts: salida de `find_contacts` (para contar contactos por par).
        config: umbrales de clasificación.

    Returns:
        `CLASS_COLUMNS`, un par por fila, ordenado por número de contactos (descendente).
    """
    counts = (
        contacts.apply(lambda c: "|".join(_pair(c["upper"], c["lower"])), axis=1).value_counts()
        if len(contacts)
        else pd.Series(dtype=int)
    )
    rows = []
    for pair, profile in profiles.groupby("pair", sort=True):
        domain_a, domain_b = str(pair).split("|")
        distance = profile["distance_m"].abs()
        near = distance <= config.near_m
        far = (distance > config.near_m) & (distance <= config.max_distance_m)
        side_a = profile["domain"] == domain_a
        near_a, m_near_a = _side_mean(profile, near & side_a)
        near_b, m_near_b = _side_mean(profile, near & ~side_a)
        far_a, m_far_a = _side_mean(profile, far & side_a)
        far_b, m_far_b = _side_mean(profile, far & ~side_a)
        jump_near, jump_far = _log_jump(near_a, near_b), _log_jump(far_a, far_b)
        contrast_near, contrast_far = math.exp(abs(jump_near)), math.exp(abs(jump_far))
        n = int(counts.get(pair, 0))
        min_metres = min(m_near_a, m_near_b, m_far_a, m_far_b)
        no_data = math.isnan(jump_near) or math.isnan(jump_far)
        if no_data or n < config.min_contacts or min_metres < config.min_metres:
            kind, retention = "sin datos", float("nan")
        else:
            kind, retention = _kind(jump_near, jump_far, config)
        rows.append(
            {
                "pair": pair,
                "domain_a": domain_a,
                "domain_b": domain_b,
                "n_contacts": n,
                "near_a_gpt": near_a,
                "near_b_gpt": near_b,
                "far_a_gpt": far_a,
                "far_b_gpt": far_b,
                "min_metres": min_metres,
                "contrast_near": contrast_near,
                "contrast_far": contrast_far,
                "retention": retention,
                "kind": kind,
            }
        )
    out = pd.DataFrame(rows, columns=list(CLASS_COLUMNS))
    return out.sort_values(["n_contacts", "pair"], ascending=[False, True], ignore_index=True)
