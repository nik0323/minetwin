"""Pruebas del mapeo litología → dominio (tarea 1.4; auditoría Q10, Q14)."""

from pathlib import Path

import pandas as pd
import pytest
from pandera.errors import SchemaError, SchemaErrors

from minetwin.config import find_project_root
from minetwin.geology.domains import (
    assign_domains,
    check_domain_assignment,
    compare_with_codification,
    load_domain_mapping,
    parse_codification_table,
)

MAPPING_CSV = """\
description,rock_type,domain,domain_code,domain_group
Marble White,MRWH,Marble,4,Host_Rock
Marble Banded,MRBA,Marble,4,Host_Rock
Marble Breccia,MRBX,Breccia,6,Breccia
Mixed Breccia,MXBX,Breccia,6,Breccia
Quartz diorte porphy,QDP,QDP,7,Intrusive
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "domain_mapping.csv"
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def mapping(tmp_path: Path) -> pd.DataFrame:
    return load_domain_mapping(write(tmp_path, MAPPING_CSV))


# --- carga y validación del CSV ------------------------------------------------------------------


def test_load_domain_mapping_types(mapping: pd.DataFrame) -> None:
    assert list(mapping.columns) == [
        "description",
        "rock_type",
        "domain",
        "domain_code",
        "domain_group",
    ]
    assert mapping["domain_code"].dtype == "int64"
    assert mapping.loc[mapping["description"] == "Marble Breccia", "domain"].item() == "Breccia"


@pytest.mark.parametrize(
    ("bad_line", "reason"),
    [
        ("Marble White,MRW2,Marble,4,Host_Rock", "descripción repetida"),
        ("Otra,MRWH,Marble,4,Host_Rock", "rock_type repetido"),
        ("Otra,OTR,Marble,9,Host_Rock", "un dominio con dos códigos"),
        ("Otra,OTR,Breccia,6,Host_Rock", "un dominio en dos grupos"),
        ("Otra,OTR,Nuevo,4,Host_Rock", "un código con dos dominios"),
        ("Otra ,OTR,Marble,4,Host_Rock", "espacios de relleno"),
    ],
)
def test_invalid_mapping_is_rejected(tmp_path: Path, bad_line: str, reason: str) -> None:
    with pytest.raises((SchemaError, SchemaErrors)):
        load_domain_mapping(write(tmp_path, MAPPING_CSV + bad_line + "\n"))


def test_repository_mapping_is_valid() -> None:
    root = find_project_root(Path(__file__).parent)
    mapping = load_domain_mapping(root / "configs" / "domain_mapping.csv")
    assert len(mapping) == 26
    assert dict(zip(mapping["domain"], mapping["domain_code"], strict=True)) == {
        "Coarse-clastic": 1,
        "Fine-clastic": 2,
        "Carbonates": 3,
        "Marble": 4,
        "Skarn": 5,
        "Breccia": 6,
        "QDP": 7,
        "N.R": 8,
    }
    # Q10: Marble Breccia (Rock_Code 13 en los datos) pertenece a Breccia
    assert mapping.loc[mapping["description"] == "Marble Breccia", "domain"].item() == "Breccia"


# --- asignación (Q10) y conflictos (Q14) ---------------------------------------------------------


def litho(rows: list[tuple[str | None, str | None]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["rock_type", "description"], dtype="str")


def test_assign_domains_by_description(mapping: pd.DataFrame) -> None:
    df = litho(
        [("MRWH", "Marble White"), ("MRBX", "Marble Breccia"), ("QDP", "Quartz diorte porphy")]
    )
    out = assign_domains(df, mapping)
    assert out["domain"].tolist() == ["Marble", "Breccia", "QDP"]
    assert out["domain_group"].tolist() == ["Host_Rock", "Breccia", "Intrusive"]
    assert out.index.equals(df.index)


def test_check_accepts_code_typo_with_same_domain(mapping: pd.DataFrame) -> None:
    # MRBX es el código de Marble Breccia; con "Mixed Breccia" el dominio sigue siendo Breccia.
    df = litho([("MRBX", "Mixed Breccia"), ("MRWH", "Marble White")])
    assert check_domain_assignment(df, mapping).isna().all()


def test_check_rejects_conflicting_code_and_description(mapping: pd.DataFrame) -> None:
    df = litho([("MRBA", "Marble Breccia"), ("MRBA", "Marble Banded")])
    details = check_domain_assignment(df, mapping).tolist()
    assert details[0] == (
        "rock_type MRBA (Marble Banded → Marble) contradice la descripción "
        "'Marble Breccia' (→ Breccia)"
    )
    assert pd.isna(details[1])


def test_check_rejects_unknown_description(mapping: pd.DataFrame) -> None:
    df = litho([("XX", "Basalto"), ("MRWH", None)])
    details = check_domain_assignment(df, mapping).tolist()
    assert details == [
        "descripción 'Basalto' sin dominio en domain_mapping.csv",
        "descripción vacía: no se puede asignar dominio",
    ]


def test_check_accepts_unknown_rock_type_with_known_description(mapping: pd.DataFrame) -> None:
    assert check_domain_assignment(litho([("ZZZ", "Marble White")]), mapping).isna().all()


# --- contraste con la tabla de codificación original (Q14) ---------------------------------------

WIDE_COLUMNS = [
    "short_description",
    "DOMAINS",
    "Host_Rock",
    "DOMAINS_2",
    "Minz_Host",
    "DOMAINS_3",
    "Breccia",
    "DOMAINS_4",
    "Intrusive",
    "DOMAINS_5",
    "Others",
]


def wide_table() -> pd.DataFrame:
    n = None
    rows = [
        [
            n,
            "Marble",
            "Marble White",
            "Skarn",
            "Skarn",
            "Breccia",
            "Marble Breccia",
            "Q.D.P",
            "Quartz diorte porphy",
            "N.R",
            "No Recovery",
        ],
        [n, n, "Marble Banded", n, n, n, "Mixed Breccia", n, n, n, n],
        [n, n, n, n, n, n, n, n, n, n, n],
        [n, "Old_Domains", "25", n, n, "Marble", "4", n, n, n, n],
        [n, "New_Domains", "8", n, n, "Skarn", "5", n, n, n, n],
        [n, n, n, n, n, "Breccia", "6", n, n, n, n],
        [n, n, n, n, n, "QDP", "7", n, n, n, n],
        [n, n, n, n, n, "N.R", "8", n, n, n, n],
    ]
    return pd.DataFrame(rows, columns=WIDE_COLUMNS, dtype="str")


def test_parse_codification_table() -> None:
    parsed = parse_codification_table(wide_table())
    assert list(parsed.itertuples(index=False, name=None)) == [
        ("Marble White", "Marble", 4, "Host_Rock"),
        ("Marble Banded", "Marble", 4, "Host_Rock"),
        ("Skarn", "Skarn", 5, "Minz_Host"),
        ("Marble Breccia", "Breccia", 6, "Breccia"),
        ("Mixed Breccia", "Breccia", 6, "Breccia"),
        ("Quartz diorte porphy", "QDP", 7, "Intrusive"),
        ("No Recovery", "N.R", 8, "Others"),
    ]


def test_parse_codification_rejects_unknown_domain() -> None:
    wide = wide_table()
    wide.loc[0, "DOMAINS_5"] = "Basalto"
    with pytest.raises(ValueError, match="Basalto"):
        parse_codification_table(wide)


def test_compare_with_codification_lists_differences(mapping: pd.DataFrame) -> None:
    parsed = parse_codification_table(wide_table())
    differences = compare_with_codification(mapping, parsed)
    assert differences == [
        "falta en domain_mapping.csv: 'No Recovery' (N.R, 8, Others)",
        "falta en domain_mapping.csv: 'Skarn' (Skarn, 5, Minz_Host)",
    ]
    changed = mapping.copy()
    changed.loc[changed["description"] == "Mixed Breccia", "domain"] = "Marble"
    assert compare_with_codification(changed, parsed)[0] == (
        "distinto para 'Mixed Breccia': mapping (Marble, 6, Breccia) ≠ "
        "codificación (Breccia, 6, Breccia)"
    )
    assert compare_with_codification(parsed.assign(rock_type="X"), parsed) == []


def test_compare_with_codification_reports_extra_rows(mapping: pd.DataFrame) -> None:
    parsed = parse_codification_table(wide_table())
    only_marble = parsed[parsed["domain"] == "Marble"]
    assert compare_with_codification(mapping, only_marble) == [
        "sobra en domain_mapping.csv: 'Marble Breccia'",
        "sobra en domain_mapping.csv: 'Mixed Breccia'",
        "sobra en domain_mapping.csv: 'Quartz diorte porphy'",
    ]
