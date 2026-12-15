"""Esquemas pandera de la capa silver (PLAN §5.1, tarea 1.3).

Son la validación final de `minetwin.silver.tables.build_silver`: las reglas Q1–Q15 ya mandaron a
cuarentena todo lo que no cumple, así que una falla aquí indica un error de programación, no de
datos (DoD de la Fase 1: 0 filas con violaciones fuera de cuarentena).

Unidades: profundidades, coordenadas X/Y y largos en m; Z en msnm; ángulos en grados (azimut
0–360 horario desde el N; dip negativo hacia abajo); Au en ppb; Ag, As, Cu, Zn en ppm.
"""

import pandas as pd
import pandera.pandas as pa

from minetwin.drillholes.intervals import find_overlaps

RULE_CODES: tuple[str, ...] = (
    "TYPE",
    "RANGE",
    "PK",
    "FK",
    "LENGTH",
    "Q5",
    "Q6",
    "Q8",
    "Q9",
    "Q14",
    "Q15",
)
"""Códigos de regla de la cuarentena: Qn = auditoría §2.3; el resto, reglas de esquema."""


def _stripped(series: "pd.Series[str]") -> "pd.Series[bool]":
    """Q1: el texto no tiene espacios de relleno."""
    return series.isna() | (series == series.str.strip())


def _text(*, nullable: bool = False, unique: bool = False) -> pa.Column:
    return pa.Column(
        str, pa.Check(_stripped, name="sin_espacios_de_relleno"), nullable=nullable, unique=unique
    )


def _positive_length(df: pd.DataFrame) -> "pd.Series[bool]":
    return df["depth_to"] > df["depth_from"]


def _no_overlaps(df: pd.DataFrame) -> bool:
    return find_overlaps(df, tol=0.0).empty


_LINEAGE = {"load_id": _text(), "source_row": pa.Column("int64", pa.Check.ge(1))}
_INTERVAL_CHECKS = [
    pa.Check(_positive_length, name="depth_to_mayor_que_depth_from"),
    pa.Check(_no_overlaps, name="sin_traslapes", element_wise=False),
]

COLLAR = pa.DataFrameSchema(
    {
        "hole_id": _text(unique=True),
        "x": pa.Column(float),
        "y": pa.Column(float),
        "z": pa.Column(float),
        "campaign": pa.Column("Int64", pa.Check.in_range(2000, 2099), nullable=True),
        "hole_type": _text(nullable=True),
        "max_depth": pa.Column(float, pa.Check.ge(0), nullable=True),
        "coord_quality": pa.Column(str, pa.Check.isin(["ok", "suspect"])),
        "source_file": _text(),
        **_LINEAGE,
    },
    strict=True,
    ordered=True,
    name="collar",
)

SURVEY = pa.DataFrameSchema(
    {
        "hole_id": _text(),
        "depth": pa.Column(float, pa.Check.ge(0)),
        "azimuth": pa.Column(float, pa.Check.in_range(0, 360)),
        "dip": pa.Column(float, pa.Check.in_range(-90, 90)),
        "upward": pa.Column(bool),
        **_LINEAGE,
    },
    strict=True,
    ordered=True,
    unique=["hole_id", "depth"],
    name="survey",
)

_ELEMENT = pa.Column(float, pa.Check.ge(0), nullable=True)

ASSAY = pa.DataFrameSchema(
    {
        "sample_id": _text(unique=True),
        "hole_id": _text(),
        "depth_from": pa.Column(float, pa.Check.ge(0)),
        "depth_to": pa.Column(float),
        "au_ppb": pa.Column(float, pa.Check.ge(0)),
        "au_below_dl": pa.Column(bool),
        "au_dl": pa.Column(float, pa.Check.gt(0)),
        "ag_ppm": _ELEMENT,
        "as_ppm": _ELEMENT,
        "cu_ppm": _ELEMENT,
        "zn_ppm": _ELEMENT,
        **_LINEAGE,
    },
    checks=_INTERVAL_CHECKS,
    strict=True,
    ordered=True,
    name="assay",
)

LITHOLOGY = pa.DataFrameSchema(
    {
        "hole_id": _text(),
        "depth_from": pa.Column(float, pa.Check.ge(0)),
        "depth_to": pa.Column(float),
        "rock_type": _text(),
        "description": _text(nullable=True),
        "rock_code": pa.Column("int64"),
        "domain": _text(),
        "domain_group": _text(),
        **_LINEAGE,
    },
    checks=_INTERVAL_CHECKS,
    strict=True,
    ordered=True,
    unique=["hole_id", "depth_from"],
    name="lithology",
)

QUARANTINE = pa.DataFrameSchema(
    {
        "table_name": _text(),
        "record_key": _text(),
        "rule": pa.Column(str, pa.Check.isin(list(RULE_CODES))),
        "detail": _text(),
        **_LINEAGE,
    },
    strict=True,
    ordered=True,
    unique=["table_name", "source_row"],
    name="quarantine",
)

INTERVAL_GAPS = pa.DataFrameSchema(
    {
        "table_name": _text(),
        "hole_id": _text(),
        "gap_from": pa.Column(float, pa.Check.ge(0)),
        "gap_to": pa.Column(float),
    },
    checks=pa.Check(lambda df: df["gap_to"] > df["gap_from"], name="gap_to_mayor_que_gap_from"),
    strict=True,
    ordered=True,
    name="interval_gaps",
)

_COUNT = pa.Column("int64", pa.Check.ge(0))

LOAD_AUDIT = pa.DataFrameSchema(
    {
        "table_name": _text(unique=True),
        "load_id": _text(),
        "source_file": _text(),
        "source_sha256": pa.Column(str, pa.Check.str_matches(r"^[0-9a-f]{64}$")),
        "rows_in": _COUNT,
        "rows_ok": _COUNT,
        "rows_quarantined": _COUNT,
    },
    checks=pa.Check(
        lambda df: df["rows_in"] == df["rows_ok"] + df["rows_quarantined"],
        name="filas_cuadran",
    ),
    strict=True,
    ordered=True,
    name="load_audit",
)
