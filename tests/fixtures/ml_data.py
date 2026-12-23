"""Datos sintéticos para los casos de ML: plataformas separadas y Au que depende del As."""

import numpy as np
import pandas as pd

ROCKS = {"BX": "MXBX", "MB": "MRWH", "SK": "SKN"}


def ml_composites(pads: int = 12, per_hole: int = 30, seed: int = 0) -> pd.DataFrame:
    """Compósitos de 2 m en `pads` plataformas a 300 m, con dos sondajes cada una.

    Cada sondaje tiene un tramo de cada dominio; cada dominio tiene su propio Cu y su propio As.
    """
    rng = np.random.default_rng(seed)
    rows = []
    for pad in range(pads):
        for twin in range(2):
            for k in range(per_hole):
                domain = tuple(ROCKS)[3 * k // per_hole]
                arsenic = 10 ** (rng.normal(1.5, 0.5) + 0.5 * (domain == "BX"))
                rows.append(
                    {
                        "hole_id": f"H{pad:02d}{'AB'[twin]}",
                        "domain": domain,
                        "depth_from": 2.0 * k,
                        "depth_to": 2.0 * k + 2.0,
                        "x_mid": 300.0 * pad + 5.0 * twin,
                        "y_mid": 0.0,
                        "z_mid": 1000.0 - 2.0 * k,
                        "au_ppb_cap": 3.0 * arsenic * 10 ** rng.normal(0, 0.1),
                        "ag_ppm_cap": 10 ** rng.normal(-0.5, 0.2),
                        "as_ppm_cap": arsenic,
                        "cu_ppm_cap": 10 ** (rng.normal(1, 0.1) + (domain == "SK")),
                        "zn_ppm_cap": 10 ** (rng.normal(1, 0.1) + (domain == "MB")),
                        "estimable": True,
                    }
                )
    out = pd.DataFrame(rows)
    # El tope recorta las leyes más altas: sin él, el Au medio es mayor.
    rich = out["au_ppb_cap"] > out["au_ppb_cap"].quantile(0.95)
    out["au_ppb"] = out["au_ppb_cap"].where(~rich, 1.5 * out["au_ppb_cap"])
    return out


def ml_intervals(composites: pd.DataFrame) -> pd.DataFrame:
    """Muestras de 1 m (dos por compósito) con su roca, como `intervals_merged`."""
    names = ("au_ppb", "ag_ppm", "as_ppm", "cu_ppm", "zn_ppm")
    top = composites.assign(
        depth_to=composites["depth_from"] + 1,
        rock_type=composites["domain"].map(ROCKS),
        **{name: composites[f"{name}_cap"] for name in names},
    )
    bottom = top.assign(depth_from=top["depth_from"] + 1, depth_to=top["depth_to"] + 1)
    out = pd.concat([top, bottom]).sort_values(["hole_id", "depth_from"], ignore_index=True)
    out["sample_id"] = [f"M{k:05d}" for k in range(len(out))]
    keep = ["hole_id", "depth_from", "depth_to", "sample_id", "rock_type", "domain", *names]
    return out[keep]
