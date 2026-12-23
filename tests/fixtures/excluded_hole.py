"""Sondaje con coordenadas sospechosas para probar que no entra a la estimación (Q12)."""

import pandas as pd

EXCLUDED_HOLE = "ZZ-Q12"


def usable(merged: pd.DataFrame) -> pd.DataFrame:
    """`merged` con todos sus tramos aptos para la estimación."""
    return merged.assign(for_estimation=True)


def with_excluded_hole(merged: pd.DataFrame) -> pd.DataFrame:
    """Agrega un sondaje no apto que, si entrara, cambiaría leyes, dominios y posiciones.

    Es una copia del primer sondaje corrida en planta y en cota, con 50 veces la ley de Au.

    Args:
        merged: `intervals_merged` de prueba, sin `for_estimation`.

    Returns:
        Los tramos de `merged` (aptos) y los del sondaje nuevo (no aptos).
    """
    first = merged[merged["hole_id"] == merged["hole_id"].iloc[0]]
    offsets = {"x_mid": 7.0, "y_mid": 3.0, "z_mid": 5.0}
    shifts = {c: first[c] + d for c, d in offsets.items() if c in first}
    if "au_ppb" in first:
        shifts["au_ppb"] = first["au_ppb"] * 50
    bad = first.assign(hole_id=EXCLUDED_HOLE, for_estimation=False, **shifts)
    out: pd.DataFrame = pd.concat([usable(merged), bad], ignore_index=True)
    return out
