"""Pruebas del análisis de contactos entre dominios (`minetwin.geology.contacts`)."""

import numpy as np
import pandas as pd
import pytest

from minetwin.config import ContactConfig
from minetwin.geology.contacts import (
    CLASS_COLUMNS,
    CONTACT_COLUMNS,
    PROFILE_COLUMNS,
    classify_contacts,
    contact_profiles,
    find_contacts,
)

CONFIG = ContactConfig(
    bin_m=2.0,
    max_distance_m=10.0,
    near_m=4.0,
    hard_ratio=0.7,
    min_contrast=1.5,
    min_contacts=1,
    min_metres=4.0,
)


def _hole(hole: str, top_domain: str, bottom_domain: str, grade: "np.ndarray") -> pd.DataFrame:
    """Sondaje de 40 m en tramos de 2 m: 0–20 m `top_domain`, 20–40 m `bottom_domain`."""
    depth_from = np.arange(0.0, 40.0, 2.0)
    return pd.DataFrame(
        {
            "hole_id": hole,
            "depth_from": depth_from,
            "depth_to": depth_from + 2.0,
            "sample_id": [f"{hole}-{i}" for i in range(20)],
            "au_ppb": grade,
            "au_below_dl": False,
            "domain": [top_domain] * 10 + [bottom_domain] * 10,
        }
    )


def _step() -> pd.DataFrame:
    return _hole("H1", "Marble", "Breccia", np.array([100.0] * 10 + [2000.0] * 10))


def _gradual() -> pd.DataFrame:
    # La ley sube en log de forma continua a través del contacto (de 100 a 2000 ppb).
    return _hole("H2", "Marble", "Breccia", np.geomspace(100.0, 2000.0, 20))


def test_find_contacts() -> None:
    merged = pd.concat([_step(), _hole("H3", "QDP", "QDP", np.full(20, 50.0))])
    contacts = find_contacts(merged, tolerance_m=0.001)
    assert tuple(contacts.columns) == CONTACT_COLUMNS
    assert contacts.to_dict("records") == [
        {
            "hole_id": "H1",
            "depth_m": 20.0,
            "upper": "Marble",
            "lower": "Breccia",
            "upper_top_m": 0.0,
            "lower_bottom_m": 40.0,
        }
    ]


def test_find_contacts_ignores_gaps_and_missing_lithology() -> None:
    hole = _step()
    hole.loc[9, "domain"] = None  # 18–20 m sin litología: el contacto deja de ser contiguo
    assert find_contacts(hole, tolerance_m=0.001).empty


def test_contact_profiles_signed_by_alphabetical_side() -> None:
    merged = _step()
    profiles = contact_profiles(merged, find_contacts(merged, 0.001), CONFIG, factor=0.5, dl_ppb=5)
    assert tuple(profiles.columns) == PROFILE_COLUMNS
    # Breccia < Marble: Breccia (abajo) va con distancia negativa.
    breccia = profiles[profiles["distance_m"] < 0]
    marble = profiles[profiles["distance_m"] > 0]
    assert set(breccia["domain"]) == {"Breccia"}
    assert breccia["au_gpt"].tolist() == pytest.approx([2.0] * 5)
    assert marble["au_gpt"].tolist() == pytest.approx([0.1] * 5)
    assert sorted(profiles["distance_m"]) == [-9, -7, -5, -3, -1, 1, 3, 5, 7, 9]
    assert set(profiles["pair"]) == {"Breccia|Marble"}
    assert profiles["metres"].sum() == pytest.approx(20.0)  # 10 m por lado dentro de 10 m


def test_step_contact_is_hard() -> None:
    merged = _step()
    classes = _classify(merged)
    assert tuple(classes.columns) == CLASS_COLUMNS
    row = classes.iloc[0]
    assert row["kind"] == "duro"
    assert row["contrast_far"] == pytest.approx(20.0)
    assert row["contrast_near"] == pytest.approx(20.0)


def test_gradual_contact_is_soft() -> None:
    row = _classify(_gradual()).iloc[0]
    assert row["kind"] == "blando"
    assert row["contrast_near"] < row["contrast_far"]


def test_similar_grades_have_no_contrast() -> None:
    merged = _hole("H4", "Marble", "Carbonates", np.full(20, 300.0))
    assert _classify(merged).iloc[0]["kind"] == "sin contraste"


def test_few_contacts_are_not_classified() -> None:
    merged = _step()
    config = CONFIG.model_copy(update={"min_contacts": 2})
    profiles = contact_profiles(merged, find_contacts(merged, 0.001), config, factor=0.5, dl_ppb=5)
    row = classify_contacts(profiles, find_contacts(merged, 0.001), config).iloc[0]
    assert row["kind"] == "sin datos"
    assert row["n_contacts"] == 1


def test_profiles_stop_at_the_next_contact() -> None:
    # Marble 0–20, Breccia 20–26, QDP 26–40: del lado Breccia solo hay 6 m.
    merged = _step()
    merged.loc[merged["depth_from"] >= 26, "domain"] = "QDP"
    contacts = find_contacts(merged, 0.001)
    profiles = contact_profiles(merged, contacts, CONFIG, factor=0.5, dl_ppb=5)
    breccia_marble = profiles[(profiles["pair"] == "Breccia|Marble") & (profiles["distance_m"] < 0)]
    assert breccia_marble["metres"].sum() == pytest.approx(6.0)


def test_censored_gold_is_imputed() -> None:
    merged = _step()
    merged.loc[:9, ["au_ppb", "au_below_dl"]] = [2.5, True]
    profiles = contact_profiles(merged, find_contacts(merged, 0.001), CONFIG, factor=0.5, dl_ppb=5)
    marble = profiles[profiles["domain"] == "Marble"]
    assert marble["au_gpt"].tolist() == pytest.approx([0.0025] * 5)


def _classify(merged: pd.DataFrame) -> pd.DataFrame:
    contacts = find_contacts(merged, 0.001)
    profiles = contact_profiles(merged, contacts, CONFIG, factor=0.5, dl_ppb=5)
    return classify_contacts(profiles, contacts, CONFIG)


def test_contacts_without_assays_give_empty_tables() -> None:
    merged = _step().assign(sample_id=None)
    contacts = find_contacts(merged, 0.001)
    profiles = contact_profiles(merged, contacts, CONFIG, factor=0.5, dl_ppb=5)
    assert profiles.empty
    assert tuple(profiles.columns) == PROFILE_COLUMNS
    classes = classify_contacts(profiles, contacts, CONFIG)
    assert classes.empty
    assert tuple(classes.columns) == CLASS_COLUMNS


def test_side_without_far_data_is_not_classified() -> None:
    # Breccia solo 20–24 m (todo "cerca"): sin datos lejos de ese lado, aunque min_metres sea 0.
    merged = _step()
    merged.loc[merged["depth_from"] >= 24, "domain"] = "QDP"
    config = CONFIG.model_copy(update={"min_metres": 0.0})
    contacts = find_contacts(merged, 0.001)
    profiles = contact_profiles(merged, contacts, config, factor=0.5, dl_ppb=5)
    classes = classify_contacts(profiles, contacts, config).set_index("pair")
    assert classes.loc["Breccia|Marble", "kind"] == "sin datos"


def test_distance_equal_to_max_falls_in_last_class() -> None:
    # Tramos de 4 m: puntos medios a 2, 6, 10, 14 y 18 m del contacto (20 m); el de 10 m cae
    # justo en el máximo y debe ir a la última clase (8–10 m), no a una clase de 10–12 m.
    depth_from = np.arange(0.0, 40.0, 4.0)
    merged = pd.DataFrame(
        {
            "hole_id": "H5",
            "depth_from": depth_from,
            "depth_to": depth_from + 4.0,
            "sample_id": [f"s{i}" for i in range(10)],
            "au_ppb": 100.0,
            "au_below_dl": False,
            "domain": ["Marble"] * 5 + ["Breccia"] * 5,
        }
    )
    profiles = contact_profiles(merged, find_contacts(merged, 0.001), CONFIG, factor=0.5, dl_ppb=5)
    assert profiles["distance_m"].abs().max() == pytest.approx(9.0)


def test_inverted_contact_is_flagged() -> None:
    # Lejos: Breccia 0.1 y Marble 2.0; junto al contacto se invierte (Breccia 2.0, Marble 0.1).
    # Marble arriba (0–20 m, índices 0–9), Breccia abajo (20–40 m, índices 10–19).
    grade = np.array([2000.0] * 8 + [100.0] * 2 + [2000.0] * 2 + [100.0] * 8)
    row = _classify(_hole("H6", "Marble", "Breccia", grade)).iloc[0]
    assert row["kind"] == "invertido"
    assert row["retention"] < 0


def test_contrast_only_at_the_contact_is_not_no_contrast() -> None:
    # Lejos ambas leyes iguales (0.2); junto al contacto Breccia sube a 4.0.
    grade = np.array([200.0] * 20)
    grade[10:12] = 4000.0
    row = _classify(_hole("H7", "Marble", "Breccia", grade)).iloc[0]
    assert row["kind"] == "anomalía de contacto"


def test_equal_grades_with_min_contrast_one_do_not_divide_by_zero() -> None:
    merged = _hole("H8", "Marble", "Carbonates", np.full(20, 300.0))
    contacts = find_contacts(merged, 0.001)
    config = CONFIG.model_copy(update={"min_contrast": 1.0})
    profiles = contact_profiles(merged, contacts, config, factor=0.5, dl_ppb=5)
    assert classify_contacts(profiles, contacts, config).iloc[0]["kind"] == "sin contraste"
