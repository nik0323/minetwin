"""Planta sintética de respuesta conocida, con la forma del dataset de flotación."""

import io
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from minetwin.config import load_plant_config
from minetwin.io.external import download_sources
from minetwin.plant.flotation import RAW_COLUMNS

START = pd.Timestamp("2017-04-01 00:00")


def hourly_truth(hours: int = 1400, seed: int = 0) -> pd.DataFrame:
    """Sílice con memoria de un día más el efecto de la amina de la misma hora."""
    rng = np.random.default_rng(seed)
    slow = np.zeros(hours)
    for k in range(1, hours):
        slow[k] = 0.9 * slow[k - 1] + rng.normal(0, 0.25)
    amine = rng.normal(500, 50, hours)
    silica = np.exp(0.8 + 0.6 * slow - 0.005 * (amine - 500) + rng.normal(0, 0.05, hours))
    return pd.DataFrame(
        {"silica": silica.round(3), "amine": amine},
        index=pd.date_range(START, periods=hours, freq="h"),
    )


def raw_plant(truth: pd.DataFrame, per_hour: int = 3, seed: int = 1) -> pd.DataFrame:
    """Registro con `per_hour` filas por hora, como lo entrega `read_flotation`."""
    rng = np.random.default_rng(seed)
    rows = truth.loc[truth.index.repeat(per_hour)]
    out = pd.DataFrame({"date": rows.index})
    for name in RAW_COLUMNS.values():
        out[name] = rng.normal(300, 10, len(rows))
    out["silica"] = rows["silica"].to_numpy()
    out["amine"] = rows["amine"].to_numpy() + rng.normal(0, 1, len(rows))
    out["iron_concentrate"] = 67 - 0.9 * rows["silica"].to_numpy()
    return out


def register_fake_plant(root: Path) -> None:
    """Registra en `data/external/` una planta sintética corta (sin red)."""
    source = load_plant_config(root / "configs" / "plant.yaml").source
    external = root / "data" / "external"
    external.mkdir(parents=True, exist_ok=True)
    made = root / "planta.zip"
    write_zip(raw_plant(hourly_truth(600), per_hour=1), made)
    content = made.read_bytes()
    made.unlink()
    download_sources([source], external, lambda url: content, date(2026, 12, 17))


def write_zip(raw: pd.DataFrame, path: Path) -> None:
    """Guarda el registro como el original: CSV con coma decimal dentro de un zip."""
    text = io.StringIO()
    original = {name: column for column, name in RAW_COLUMNS.items()}
    raw.rename(columns=original).to_csv(text, index=False, decimal=",")
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("MiningProcess_Flotation_Plant_Database.csv", text.getvalue())
