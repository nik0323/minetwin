"""Pruebas de la lectura y normalización de las tablas ley-tonelaje del USGS."""

import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from minetwin.geology.benchmark import (
    DEPOSIT_COLUMNS,
    SEDIMENT_HOSTED_MEMBER,
    read_au_skarn,
    read_sediment_hosted,
)


def _sediment_zip(tmp_path: Path) -> Path:
    table = pd.DataFrame(
        {
            "NameDeposit": ["Uno", "Dos", "Tres", "Cuatro", "Sin ley", "Cinco"],
            "Subtype": ["Carlin", "Carlin ", "Chinese", "Chinese", "Carlin", "Carlin"],
            "AuToGrade": [2.0, 4.0, 5.0, 3.0, np.nan, 1.0],
            "AgToGrade": [0.0, 1.5, 0.0, 0.0, 0.0, 0.0],
            "TotalTonnage": [10.0, 2.0, 3.0, 4.0, 1.0, 1.0],
            "GeochemicalIndicators": [
                "Au, As, Sb, Hg",
                "Au, Hg",
                None,
                "Au, Sb, As ",
                "As",
                "n.d.",
            ],
        }
    )
    xlsx = tmp_path / "db.xlsx"
    table.to_excel(xlsx, index=False)
    archive = tmp_path / "appendixes.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.write(xlsx, SEDIMENT_HOSTED_MEMBER)
    return archive


def test_sediment_hosted_duplicates_by_subtype(tmp_path: Path) -> None:
    deposits = read_sediment_hosted(_sediment_zip(tmp_path))
    assert tuple(deposits.columns) == DEPOSIT_COLUMNS
    counts = deposits["model"].value_counts().to_dict()
    assert counts == {
        "sediment_hosted": 5,
        "sediment_hosted_carlin": 3,
        "sediment_hosted_chinese": 2,
    }
    general = deposits[deposits["model"] == "sediment_hosted"].set_index("deposit")
    assert general.loc["Uno", "tonnage_mt"] == 10.0
    assert general.loc["Dos", "au_gpt"] == 4.0


def test_deposits_without_gold_grade_are_dropped(tmp_path: Path) -> None:
    deposits = read_sediment_hosted(_sediment_zip(tmp_path))
    assert "Sin ley" not in set(deposits["deposit"])


def test_zero_silver_means_not_reported(tmp_path: Path) -> None:
    general = read_sediment_hosted(_sediment_zip(tmp_path)).query("model == 'sediment_hosted'")
    ag = general.set_index("deposit")["ag_gpt"]
    assert np.isnan(ag["Uno"])
    assert ag["Dos"] == 1.5


def test_lists_as_parsed(tmp_path: Path) -> None:
    general = read_sediment_hosted(_sediment_zip(tmp_path)).query("model == 'sediment_hosted'")
    lists_as = general.set_index("deposit")["lists_as"]
    assert lists_as["Uno"] == True  # noqa: E712 (booleano anulable de pandas)
    assert lists_as["Dos"] == False  # noqa: E712
    assert lists_as["Cuatro"] == True  # noqa: E712
    assert pd.isna(lists_as["Tres"])
    assert pd.isna(lists_as["Cinco"])  # "n.d." = no determinado, no "sin As"


def test_au_skarn_csv_units(tmp_path: Path) -> None:
    csv = tmp_path / "skarn.csv"
    csv.write_text(
        "# comentario de fuente\n"
        "deposit,au_gpt,ag_gpt,tonnage_t,source_page\n"
        "A,8.0,5.0,250000,41\n"
        "B,2.0,,1500000,43\n",
        encoding="utf-8",
    )
    deposits = read_au_skarn(csv)
    assert tuple(deposits.columns) == DEPOSIT_COLUMNS
    assert set(deposits["model"]) == {"au_skarn"}
    assert deposits["tonnage_mt"].tolist() == [0.25, 1.5]
    assert np.isnan(deposits["ag_gpt"].iloc[1])
    assert deposits["lists_as"].isna().all()
