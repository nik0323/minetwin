"""Esquemas pandera de la capa gold (PLAN §5.2).

Unidades: profundidades y coordenadas X/Y en m; Z en msnm; azimut 0–360° horario desde el N;
dip en grados, negativo hacia abajo.
"""

import pandas as pd
import pandera.pandas as pa

from minetwin.drillholes.intervals import find_overlaps

DRILLHOLE_TRACES = pa.DataFrameSchema(
    {
        "hole_id": pa.Column(str),
        "depth": pa.Column(float, pa.Check.ge(0)),
        "x": pa.Column(float),
        "y": pa.Column(float),
        "z": pa.Column(float),
        "azimuth": pa.Column(float, pa.Check.in_range(0, 360)),
        "dip": pa.Column(float, pa.Check.in_range(-90, 90)),
    },
    strict=True,
    ordered=True,
    unique=["hole_id", "depth"],
    name="drillhole_traces",
)
"""Estaciones desurveyadas (curvatura mínima), desde el collar hasta la profundidad final."""


def _length_matches(df: pd.DataFrame) -> "pd.Series[bool]":
    return (df["length"] - (df["depth_to"] - df["depth_from"])).abs() < 1e-9


def _positive_length(df: pd.DataFrame) -> "pd.Series[bool]":
    return df["depth_to"] > df["depth_from"]


def _no_overlaps(df: pd.DataFrame) -> bool:
    return find_overlaps(df, tol=0.0).empty


_GRADE = pa.Column(float, pa.Check.ge(0), nullable=True)
_COORD = pa.Column(float)

INTERVALS_MERGED = pa.DataFrameSchema(
    {
        "hole_id": pa.Column(str),
        "depth_from": pa.Column(float, pa.Check.ge(0)),
        "depth_to": pa.Column(float),
        "length": pa.Column(float),
        "x_mid": _COORD,
        "y_mid": _COORD,
        "z_mid": _COORD,
        "sample_id": pa.Column(str, nullable=True),
        "au_ppb": _GRADE,
        "au_below_dl": pa.Column("boolean", nullable=True),
        "ag_ppm": _GRADE,
        "as_ppm": _GRADE,
        "cu_ppm": _GRADE,
        "zn_ppm": _GRADE,
        "rock_type": pa.Column(str, nullable=True),
        "rock_code": pa.Column("Int64", nullable=True),
        "domain": pa.Column(str, nullable=True),
        "domain_group": pa.Column(str, nullable=True),
    },
    checks=[
        pa.Check(_positive_length, name="depth_to_mayor_que_depth_from"),
        pa.Check(_length_matches, name="length_igual_a_to_menos_from"),
        pa.Check(_no_overlaps, name="sin_traslapes", element_wise=False),
    ],
    strict=True,
    ordered=True,
    unique=["hole_id", "depth_from"],
    name="intervals_merged",
)
"""Intervalos comunes assay ∪ litología, divididos en cada contacto, con su punto medio 3D.

Leyes nulas = tramo sin ensayo (o ensayo en cuarentena); dominio nulo = tramo sin litología.
Unidades: Au en ppb; Ag, As, Cu, Zn en ppm.
"""

_PRICE = pa.Column(float, pa.Check.gt(0), nullable=True)

GOLD_PRICE_MONTHLY = pa.DataFrameSchema(
    {
        "month": pa.Column("datetime64[ns]"),
        "gold_usd_oz": _PRICE,
        "silver_usd_oz": _PRICE,
    },
    strict=True,
    ordered=True,
    unique=["month"],
    name="gold_price_monthly",
)
"""Precio mensual nominal del oro y la plata (USD/oz troy), Pink Sheet del Banco Mundial.

`month` es el primer día del mes; nulo = mes sin dato en la fuente.
"""


_ELEMENTS = ("au_ppb", "ag_ppm", "as_ppm", "cu_ppm", "zn_ppm")
_LENGTH = pa.Column(float, pa.Check.ge(0))

COMPOSITES = pa.DataFrameSchema(
    {
        "hole_id": pa.Column(str),
        "run_id": pa.Column("int64", pa.Check.ge(0)),
        "domain": pa.Column(str),
        "depth_from": pa.Column(float, pa.Check.ge(0)),
        "depth_to": pa.Column(float),
        "length": pa.Column(float, pa.Check.gt(0)),
        "x_mid": _COORD,
        "y_mid": _COORD,
        "z_mid": _COORD,
        **{c: _GRADE for e in _ELEMENTS for c in (e, f"{e}_cap")},
        **{f"len_{e}": _LENGTH for e in _ELEMENTS},
        "n_samples": pa.Column("int64", pa.Check.ge(0)),
        "length_coverage": pa.Column(float, pa.Check.in_range(0, 1 + 1e-9)),
        "was_capped": pa.Column(bool),
        "estimable": pa.Column(bool),
    },
    checks=[
        pa.Check(_positive_length, name="depth_to_mayor_que_depth_from"),
        pa.Check(_length_matches, name="length_igual_a_to_menos_from"),
        pa.Check(_no_overlaps, name="sin_traslapes", element_wise=False),
        pa.Check(
            lambda df: (df["au_ppb_cap"] <= df["au_ppb"] + 1e-9) | df["au_ppb"].isna(),
            name="ley_con_tope_no_supera_sin_tope",
        ),
    ],
    strict=True,
    ordered=True,
    unique=["hole_id", "depth_from"],
    name="composites",
)
"""Compósitos de largo regular por dominio de estimación (tarea 3.3), `composites_<L>m`.

Leyes ponderadas por el largo ensayado (Au en ppb con censurados imputados; Ag, As, Cu, Zn en
ppm); `<elemento>_cap` con los topes de la EDA; `len_<elemento>` = m ensayados de cada elemento;
`length_coverage` = fracción del largo con ensayo de Au; NaN = sin ensayo.
"""
