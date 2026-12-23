"""Pruebas del armado de silver desde bronze: reglas, cuarentena y contabilidad (tarea 1.3)."""

from collections.abc import Sequence

import pandas as pd
import pytest

from minetwin.config import SilverConfig
from minetwin.silver.tables import (
    QUARANTINE_COLUMNS,
    SilverTables,
    _audit,
    _concat_quarantine,
    build_silver,
)

CONFIG = SilverConfig.model_validate(
    {
        "coordinates": {"x": "eastwest_decimal", "y": "northsouth_decimal", "z": "elevation"},
        "au_detection_limit_ppb": 5.0,
        "interval_tolerance_m": 0.001,
        "length_tolerance_m": 0.01,
        "suspect_collars": {
            "min_points": 5,
            "tolerance_m": 0.01,
            "exclude_from_estimation": True,
        },
        "domain_mapping_csv": "configs/domain_mapping.csv",
        "positive_dip_is_down": False,
        "duplicate_samples_seed": None,
        "description_overrides": [],
    }
)

COLLAR_COLS = ["HOLE_NUMBER", "northsouth_decimal", "eastwest_decimal", "elevation"]
SURVEY_COLS = ["HOLE_NUMBER", "DEPTH", "azimuth_decimal", "dip_decimal"]
ASSAY_COLS = [
    "HOLE_NUMBER",
    "depth_from",
    "depth_to",
    "Length",
    "Ag_ppm_Lab",
    "Au_ppb_Lab",
    "As_ppm_Lab",
    "Cu_ppm_Lab",
    "Zn_ppm_Lab",
    "SAMPLE_NUMBER",
]
LITHO_COLS = [
    "HOLE_NUMBER",
    "depth_from",
    "depth_to",
    "rock_type",
    "short_description",
    "Rock_Domain",
    "Rock_Code",
    *[f"unnamed_{i}" for i in range(7, 13)],
]


def bronze(table: str, columns: list[str], rows: Sequence[Sequence[str | None]]) -> pd.DataFrame:
    df = pd.DataFrame([list(r) for r in rows], columns=columns, dtype="str")
    df["_load_id"] = pd.Series([f"{table}-abc"] * len(df), dtype="str")
    df["_source_file"] = pd.Series([f"{table}.csv"] * len(df), dtype="str")
    df["_source_row"] = pd.Series(range(2, len(df) + 2), dtype="int64")
    return df


def litho_row(
    hole: str,
    f: str,
    t: str,
    code: str = "4",
    domain: str | None = "Marble",
    rock: tuple[str, str] = ("MRWH", "Marble White"),
) -> list[str | None]:
    return [hole, f, t, rock[0], rock[1], domain, code, *[None] * 6]


MAPPING = pd.DataFrame(
    {
        "description": ["Marble White", "Marble Banded", "Marble Breccia"],
        "rock_type": ["MRWH", "MRBA", "MRBX"],
        "domain": ["Marble", "Marble", "Breccia"],
        "domain_code": pd.array([4, 4, 6], dtype="int64"),
        "domain_group": ["Host_Rock", "Host_Rock", "Breccia"],
    }
).astype({"description": "str", "rock_type": "str", "domain": "str", "domain_group": "str"})


def assay_row(
    hole: str, f: str, t: str, sample: str, au: str = "120", ag: str | None = "1.5"
) -> list[str | None]:
    length = str(round(float(t) - float(f), 2))
    return [hole, f, t, length, ag, au, "30", "12", None, sample]


def base_bronze() -> dict[str, pd.DataFrame]:
    return {
        "collar": bronze(
            "collar",
            COLLAR_COLS,
            [
                ["05QD-179", "2534802.48", "6713823.27", "2033.06"],
                ["06QD-300", "2534900", "6713900", "2040"],
            ],
        ),
        "survey": bronze(
            "survey",
            SURVEY_COLS,
            [
                ["05QD-179", "0", "228", "-60"],
                ["05QD-179", "20", "228.6", "-61"],
                ["06QD-300", "0", "90", "12"],
            ],
        ),
        "assay": bronze(
            "assay",
            ASSAY_COLS,
            [
                assay_row("05QD-179", "0", "2", "S1", au="5", ag=None),
                assay_row("05QD-179", "2", "4", "S2"),
                assay_row("05QD-179", "6", "8", "S3", au="2.5"),
            ],
        ),
        "lithology": bronze(
            "lithology",
            LITHO_COLS,
            [
                litho_row("05QD-179", "0", "5"),
                litho_row(  # Q10: Rock_Code 13 sin Rock_Domain → Breccia por la descripción
                    "05QD-179", "5", "9.5", code="13", domain=None, rock=("MRBX", "Marble Breccia")
                ),
            ],
        ),
    }


SHA = {t: "a" * 64 for t in ("collar", "survey", "assay", "lithology")}


def build(tables: dict[str, pd.DataFrame], config: SilverConfig = CONFIG) -> SilverTables:
    return build_silver(tables, SHA, config, MAPPING)


def quarantined(result: SilverTables, table: str) -> pd.DataFrame:
    q = result.quarantine
    return q[q["table_name"] == table].reset_index(drop=True)


# --- camino feliz --------------------------------------------------------------------------------


def test_clean_input_has_no_quarantine_and_typed_columns() -> None:
    result = build(base_bronze())
    assert result.quarantine.empty
    collar = result.collar.set_index("hole_id")
    assert collar.loc["05QD-179", "x"] == 6713823.27  # Q13: x = eastwest
    assert collar.loc["05QD-179", "y"] == 2534802.48
    assert collar.loc["05QD-179", "campaign"] == 2005
    assert collar.loc["05QD-179", "hole_type"] == "QD"
    assert collar.loc["05QD-179", "coord_quality"] == "ok"
    assert result.collar["source_file"].tolist() == ["collar.csv", "collar.csv"]
    assert result.collar["load_id"].tolist() == ["collar-abc", "collar-abc"]


def test_max_depth_is_deepest_record_of_the_hole() -> None:
    collar = build(base_bronze()).collar.set_index("hole_id")
    assert (
        collar.loc["05QD-179", "max_depth"] == 20.0
    )  # survey a 20 m > assay 8 m > litología 9.5 m
    assert collar.loc["06QD-300", "max_depth"] == 0.0


def test_survey_flags_upward_dip_q11() -> None:
    survey = build(base_bronze()).survey
    assert survey.loc[survey["hole_id"] == "06QD-300", "upward"].tolist() == [True]
    assert not survey.loc[survey["hole_id"] == "05QD-179", "upward"].any()


def test_assay_censoring_and_missing_elements_q3_q4() -> None:
    assay = build(base_bronze()).assay.set_index("sample_id")
    assert assay.loc["S1", "au_below_dl"]
    assert assay.loc["S3", "au_below_dl"]
    assert not assay.loc["S2", "au_below_dl"]
    assert assay.loc["S3", "au_ppb"] == 2.5  # se conserva el valor de laboratorio
    assert (assay["au_dl"] == 5.0).all()
    assert pd.isna(assay.loc["S1", "ag_ppm"])
    assert assay["zn_ppm"].isna().all()


def test_lithology_drops_unnamed_columns_q15_and_assigns_domains_q10() -> None:
    litho = build(base_bronze()).lithology
    assert not any(c.startswith("unnamed_") for c in litho.columns)
    assert "rock_domain" not in litho.columns
    assert litho["rock_code"].tolist() == [4, 13]
    assert litho["domain"].tolist() == ["Marble", "Breccia"]
    assert litho["domain_group"].tolist() == ["Host_Rock", "Breccia"]


def test_domain_mapping_is_a_silver_table() -> None:
    pd.testing.assert_frame_equal(build(base_bronze()).domain_mapping, MAPPING)


def test_interval_gaps_are_recorded_q7() -> None:
    gaps = build(base_bronze()).interval_gaps
    assert list(gaps.itertuples(index=False, name=None)) == [("assay", "05QD-179", 4.0, 6.0)]


# --- contabilidad --------------------------------------------------------------------------------


def dirty_bronze() -> dict[str, pd.DataFrame]:
    tables = base_bronze()
    tables["collar"] = bronze(
        "collar",
        COLLAR_COLS,
        [
            ["05QD-179", "2534802.48", "6713823.27", "2033.06"],
            ["06QD-300", "2534900", "6713900", "2040"],
            ["07QD-463", "2535128.01", "6713367", "2060"],  # Q9: sin survey
            ["07QD-463", "2535128.01", "6713367", "2060"],  # Q8: duplicado idéntico
            ["07QD-500", "1", "2", "3"],  # PK: mismo id, coordenadas distintas
            ["07QD-500", "1", "2", "4"],
            ["07QD-501", "abc", "2", "3"],  # TYPE
        ],
    )
    tables["survey"] = bronze(
        "survey",
        SURVEY_COLS,
        [
            ["05QD-179", "0", "228", "-60"],
            ["05QD-179", "20", "228.6", "-61"],
            ["06QD-300", "0", "90", "12"],
            ["07QD-459", "0", "NULL", "NULL"],  # TYPE (texto "NULL")
            ["06QD-300", "10", "90", "95"],  # RANGE
            ["07QD-500", "0", "0", "-90"],
            ["07QD-501", "0", "0", "-90"],
            ["09QD-999", "0", "0", "-90"],  # FK: sin collar
        ],
    )
    tables["assay"] = bronze(
        "assay",
        ASSAY_COLS,
        [
            assay_row("05QD-179", "0", "2", "S1"),
            assay_row("05QD-179", "2", "4", "S2"),
            assay_row("05QD-179", "4", "6", "S3"),
            assay_row("05QD-179", "4", "6", "S4"),  # Q6 mismo intervalo que S3
            ["05QD-179", "50.6", "25.3", "-25.3", "1", "1", "1", "1", "1", "S5"],  # Q5
            ["05QD-179", "8", "10", "3", "1", "1", "1", "1", "1", "S6"],  # LENGTH
            assay_row("05QD-179", "10", "12", "S1"),  # PK sample_id
            assay_row("07QD-463", "0", "2", "S7"),  # FK: collar en cuarentena por Q9
            assay_row("05QD-179", "12", "14", "S8", au="-1"),  # RANGE
        ],
    )
    tables["lithology"] = bronze(
        "lithology",
        LITHO_COLS,
        [
            litho_row("05QD-179", "0", "5"),
            litho_row("05QD-179", "4", "9"),  # Q6 parcial con la anterior
            [*litho_row("05QD-179", "9", "12")[:7], "x", *[None] * 5],  # Q15
            litho_row("05QD-179", "12", "13", code="X"),  # TYPE
            litho_row("05QD-179", "13", "14", code="2", rock=("MRBA", "Marble Breccia")),  # Q14
        ],
    )
    return tables


def test_every_bronze_row_ends_in_silver_or_quarantine_exactly_once() -> None:
    tables = dirty_bronze()
    result = build(tables)
    silver = {
        "collar": result.collar,
        "survey": result.survey,
        "assay": result.assay,
        "lithology": result.lithology,
    }
    for name, df in tables.items():
        in_silver = set(silver[name]["source_row"])
        in_quarantine = set(quarantined(result, name)["source_row"])
        assert not in_silver & in_quarantine, name
        assert in_silver | in_quarantine == set(df["_source_row"]), name
        assert len(quarantined(result, name)) == len(in_quarantine), name
    audit = result.load_audit.set_index("table_name")
    assert (audit["rows_in"] == audit["rows_ok"] + audit["rows_quarantined"]).all()
    assert audit.loc["assay", "rows_in"] == 9
    assert audit.loc["assay", "source_sha256"] == "a" * 64


def rules_by_key(result: SilverTables, table: str) -> dict[str, str]:
    q = quarantined(result, table)
    return {
        f"{k}@{r}": rule
        for k, r, rule in zip(q["record_key"], q["source_row"], q["rule"], strict=True)
    }


def test_collar_rules() -> None:
    result = build(dirty_bronze())
    assert rules_by_key(result, "collar") == {
        "07QD-463@4": "Q9",
        "07QD-463@5": "Q8",
        "07QD-500@6": "PK",
        "07QD-500@7": "PK",
        "07QD-501@8": "TYPE",
    }
    assert sorted(result.collar["hole_id"]) == ["05QD-179", "06QD-300"]


def test_survey_rules() -> None:
    assert rules_by_key(build(dirty_bronze()), "survey") == {
        "07QD-459@0@5": "TYPE",
        "06QD-300@10@6": "RANGE",
        "07QD-500@0@7": "FK",
        "07QD-501@0@8": "FK",
        "09QD-999@0@9": "FK",
    }


def test_assay_rules() -> None:
    assert rules_by_key(build(dirty_bronze()), "assay") == {
        "S3@4": "Q6",
        "S4@5": "Q6",
        "S5@6": "Q5",
        "S6@7": "LENGTH",
        "S1@2": "PK",
        "S1@8": "PK",
        "S7@9": "FK",
        "S8@10": "RANGE",
    }


def test_positive_dip_is_down_flips_sign_and_keeps_flag() -> None:
    config = CONFIG.model_copy(update={"positive_dip_is_down": True})
    survey = build(base_bronze(), config).survey
    row = survey[survey["hole_id"] == "06QD-300"]
    assert row["dip"].tolist() == [-12.0]
    assert row["upward"].tolist() == [True]  # se registra que venía positivo
    assert (survey["dip"] <= 0).all()


def test_duplicate_samples_keep_one_at_random() -> None:
    config = CONFIG.model_copy(update={"duplicate_samples_seed": 3})
    tables = build(dirty_bronze(), config)
    rules = rules_by_key(tables, "assay")
    dropped = [k for k in ("S3@4", "S4@5") if rules.get(k) == "Q6"]
    assert len(dropped) == 1
    kept = {"S3@4": "S4", "S4@5": "S3"}[dropped[0]]
    assert kept in set(tables.assay["sample_id"])
    q = quarantined(tables, "assay")
    detail = q.loc[q["record_key"] == dropped[0].split("@")[0], "detail"]
    assert "elegida al azar" in detail.iloc[0]


def test_description_override_resolves_q14() -> None:
    config = SilverConfig.model_validate(
        {
            **CONFIG.model_dump(),
            "description_overrides": [{"hole_id": "05QD-179", "depth_from": 13.0}],
        }
    )
    tables = build(dirty_bronze(), config)
    assert "05QD-179@13@6" not in rules_by_key(tables, "lithology")
    row = tables.lithology[tables.lithology["depth_from"] == 13.0]
    assert row["domain"].tolist() == ["Breccia"]


def test_lithology_rules() -> None:
    assert rules_by_key(build(dirty_bronze()), "lithology") == {
        "05QD-179@0@2": "Q6",
        "05QD-179@4@3": "Q6",
        "05QD-179@9@4": "Q15",
        "05QD-179@12@5": "TYPE",
        "05QD-179@13@6": "Q14",
    }


def test_gaps_ignore_holes_left_by_q6_and_pk_quarantine() -> None:
    # S3/S4 (4–6 m, Q6) y S1 (10–12 m, PK) se muestrearon: no son gaps. S6 (LENGTH) y S8 (RANGE)
    # no tienen un intervalo confiable, así que 6–10 m y 12+ m sí cuentan como no muestreados.
    gaps = build(dirty_bronze()).interval_gaps
    # En litología, 9–13 m solo tenía filas rechazadas por forma (Q15, TYPE); el Q14 (13–14 m)
    # sí es un intervalo registrado.
    assert list(gaps.itertuples(index=False, name=None)) == [
        ("assay", "05QD-179", 6.0, 10.0),
        ("lithology", "05QD-179", 9.0, 13.0),
    ]


def test_fk_detail_explains_parent_quarantine() -> None:
    q = quarantined(build(dirty_bronze()), "assay")
    detail = q.loc[q["record_key"] == "S7", "detail"].item()
    assert detail == "sondaje 07QD-463 no está en collar silver (collar en cuarentena: Q9)"
    q = quarantined(build(dirty_bronze()), "survey")
    detail = q.loc[q["record_key"] == "09QD-999@0", "detail"].item()
    assert detail == "sondaje 09QD-999 no está en collar silver (no existe en collar)"


def test_quarantine_schema_and_order() -> None:
    q = build(dirty_bronze()).quarantine
    assert list(q.columns) == list(QUARANTINE_COLUMNS)
    ordered = q.sort_values(["table_name", "source_row"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(q, ordered)


# --- Q12 -----------------------------------------------------------------------------------------


def test_suspect_collars_q12() -> None:
    tables = base_bronze()
    rows = [["05QD-179", "2534802.48", "6713823.27", "2033.06"]]
    for k in range(6):
        rows.append(
            [
                f"08QPD-01{k}",
                f"{2536719.32 + 290.35 * k:.2f}",
                f"{6713320.92 + 8.87 * k:.2f}",
                f"{1945.65 + 4.47 * k:.2f}",
            ]
        )
    tables["collar"] = bronze("collar", COLLAR_COLS, rows)
    tables["survey"] = bronze("survey", SURVEY_COLS, [[r[0], "0", "0", "-90"] for r in rows])
    collar = build(tables).collar.set_index("hole_id")
    assert collar.loc["05QD-179", "coord_quality"] == "ok"
    assert (collar.drop(index="05QD-179")["coord_quality"] == "suspect").all()


# --- errores de contrato -------------------------------------------------------------------------


def test_missing_bronze_column_is_an_error() -> None:
    tables = base_bronze()
    tables["collar"] = tables["collar"].drop(columns=["elevation"])
    with pytest.raises(ValueError, match="elevation"):
        build(tables)


def test_bronze_table_with_two_loads_is_an_error() -> None:
    tables = base_bronze()
    tables["survey"].loc[0, "_load_id"] = "survey-otra"
    with pytest.raises(ValueError, match="una sola carga"):
        build(tables)


def test_audit_guard_detects_rows_that_do_not_add_up() -> None:
    bronze_df = base_bronze()["survey"]
    with pytest.raises(RuntimeError, match="en cuarentena"):
        _audit("survey", bronze_df, bronze_df.iloc[:1], _concat_quarantine([]), "a" * 64)


def test_missing_bronze_table_is_an_error() -> None:
    tables = base_bronze()
    del tables["survey"]
    with pytest.raises(ValueError, match="survey"):
        build(tables)
