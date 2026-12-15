"""Esquemas pandera de la capa gold (PLAN §5.2).

Unidades: profundidades y coordenadas X/Y en m; Z en msnm; azimut 0–360° horario desde el N;
dip en grados, negativo hacia abajo.
"""

import pandera.pandas as pa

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
