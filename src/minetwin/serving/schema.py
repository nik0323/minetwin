"""Tablas de la capa de servicio (PLAN §5.3, ADR-036).

`serving` se rehace completo en cada carga. `app` guarda lo que produce la API y sobrevive a las
cargas. Las coordenadas son la grilla local en metros: las geometrías llevan SRID 0. La unidad de
cada columna va en su nombre o en su comentario, que también queda en la base.
"""

from typing import Any, Final

from sqlalchemy import (
    REAL,
    Boolean,
    Column,
    DateTime,
    Double,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    PrimaryKeyConstraint,
    SmallInteger,
    Table,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import UserDefinedType

SERVING: Final = "serving"
APP: Final = "app"


class Geometry(UserDefinedType[str]):
    """Columna `geometry` de PostGIS; se escribe como EWKT."""

    cache_ok = True

    def __init__(self, kind: str) -> None:
        """Tipo de geometría, p. ej. `PointZ`."""
        self.kind = kind

    def get_col_spec(self, **_: Any) -> str:
        """DDL del tipo: grilla local, sin sistema de referencia."""
        return f"geometry({self.kind}, 0)"


serving = MetaData(schema=SERVING)
app = MetaData(schema=APP)

load_info = Table(
    "load_info",
    serving,
    Column("load_id", Text, primary_key=True, comment="huella de las tablas gold cargadas"),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("config", JSONB, nullable=False, comment="configuración económica con que se calculó"),
    comment="Qué datos hay cargados. Una fila.",
)

drillhole = Table(
    "drillhole",
    serving,
    Column("hole_id", Text, primary_key=True),
    Column("campaign", SmallInteger, comment="año"),
    Column("hole_type", Text),
    Column("x", Double, nullable=False, comment="Este (m)"),
    Column("y", Double, nullable=False, comment="Norte (m)"),
    Column("z", Double, nullable=False, comment="msnm"),
    Column("max_depth_m", Double),
    Column("au_gpt", Double, comment="Au medio ponderado por largo (g/t)"),
    Column("main_domain", Text, comment="dominio registrado con más metros"),
    Column("geom", Geometry("PointZ"), nullable=False),
    Column("trace", Geometry("LineStringZ"), comment="nulo si hay un solo punto"),
    Index("drillhole_geom", "geom", postgresql_using="gist"),
    Index("drillhole_trace", "trace", postgresql_using="gist"),
)

station = Table(
    "station",
    serving,
    Column("hole_id", Text, nullable=False),
    Column("depth_m", Double, nullable=False),
    Column("azimuth_deg", Double, comment="0–360, horario desde el Norte"),
    Column("dip_deg", Double, comment="negativo hacia abajo"),
    Column("x", Double, nullable=False),
    Column("y", Double, nullable=False),
    Column("z", Double, nullable=False),
    PrimaryKeyConstraint("hole_id", "depth_m"),
    comment="Trazas desurveyadas.",
)

interval = Table(
    "interval",
    serving,
    Column("hole_id", Text, nullable=False),
    Column("depth_from_m", Double, nullable=False),
    Column("depth_to_m", Double, nullable=False),
    Column("sample_id", Text),
    Column("au_gpt", Double, comment="g/t"),
    Column("au_below_dl", Boolean, comment="bajo el límite de detección"),
    Column("ag_ppm", Double),
    Column("as_ppm", Double),
    Column("cu_ppm", Double),
    Column("zn_ppm", Double),
    Column("rock_type", Text),
    Column("domain", Text, comment="dominio registrado"),
    PrimaryKeyConstraint("hole_id", "depth_from_m"),
)

composite = Table(
    "composite",
    serving,
    Column("id", Integer, primary_key=True),
    Column("hole_id", Text, nullable=False),
    Column("domain", Text, nullable=False, comment="dominio de estimación"),
    Column("depth_from_m", Double, nullable=False),
    Column("depth_to_m", Double, nullable=False),
    Column("x", Double, nullable=False),
    Column("y", Double, nullable=False),
    Column("z", Double, nullable=False),
    Column("au_gpt", Double, comment="sin tope (g/t)"),
    Column("au_capped_gpt", Double, comment="con tope (g/t)"),
    Column("ag_ppm", Double),
    Column("as_ppm", Double),
    Column("cu_ppm", Double),
    Column("zn_ppm", Double),
    Column("geom", Geometry("PointZ"), nullable=False),
    Index("composite_hole", "hole_id"),
    Index("composite_domain_au", "domain", "au_gpt"),
    Index("composite_geom", "geom", postgresql_using="gist"),
)

variogram = Table(
    "variogram",
    serving,
    Column("domain", Text, nullable=False),
    Column("variable", Text, nullable=False),
    Column("samples", Integer, nullable=False),
    Column("variance", Double, nullable=False),
    Column("model", JSONB, nullable=False, comment="pepita, ángulos y estructuras"),
    PrimaryKeyConstraint("domain", "variable"),
)

variogram_point = Table(
    "variogram_point",
    serving,
    Column("domain", Text, nullable=False),
    Column("variable", Text, nullable=False),
    Column("direction", Text, nullable=False),
    Column("lag", SmallInteger, nullable=False),
    Column("distance_m", Double),
    Column("gamma", Double),
    Column("pairs", Integer, nullable=False),
    PrimaryKeyConstraint("domain", "variable", "direction", "lag"),
)

block = Table(
    "block",
    serving,
    Column("k", SmallInteger, nullable=False),
    Column("j", SmallInteger, nullable=False),
    Column("i", SmallInteger, nullable=False),
    Column("x", Double, nullable=False),
    Column("y", Double, nullable=False),
    Column("z", Double, nullable=False),
    Column("domain", Text, nullable=False),
    Column("category", Text),
    Column("tonnes", REAL, comment="t"),
    Column("au_ok", REAL, comment="kriging ordinario (g/t)"),
    Column("au_sgs", REAL, comment="media de las simulaciones (g/t)"),
    Column("p10", REAL, comment="g/t"),
    Column("p50", REAL, comment="g/t"),
    Column("p90", REAL, comment="g/t"),
    Column("prob_above", REAL, comment="probabilidad de superar la ley de corte (0–1)"),
    Column("as_ppm", REAL),
    Column("recovery", REAL, comment="fracción"),
    Column("margin_usd_t", REAL, comment="margen de planta con la ley media simulada (USD/t)"),
    Column("in_pit", Boolean, comment="dentro del rajo del escenario sgs"),
    PrimaryKeyConstraint("k", "j", "i"),
    Index("block_i", "i"),
    Index("block_j", "j"),
    comment="Modelo de bloques. En `real`: 7 cifras bastan y ocupa la mitad.",
)

block_plane = Table(
    "block_plane",
    serving,
    Column("axis", Text, nullable=False, comment="x, y o z"),
    Column("level", SmallInteger, nullable=False, comment="índice i, j o k"),
    Column("at", Double, nullable=False, comment="centro de los bloques (m o msnm)"),
    PrimaryKeyConstraint("axis", "level"),
    comment="Planos del modelo de bloques: ubican un banco o una sección sin recorrerlo.",
)

block_summary = Table(
    "block_summary",
    serving,
    Column("domain", Text, primary_key=True),
    Column("blocks", Integer, nullable=False),
    Column("estimated_blocks", Integer, nullable=False),
    Column("volume_m3", Double, nullable=False),
    Column("composites", Integer, nullable=False),
    Column("declustered_au_gpt", Double, comment="media desagrupada de los compósitos (g/t)"),
    Column("au_ok_gpt", Double, comment="media del kriging ordinario (g/t)"),
)

resource = Table(
    "resource",
    serving,
    Column("domain", Text, nullable=False),
    Column("category", Text, nullable=False),
    Column("cutoff_gpt", Double, nullable=False),
    *(
        Column(f"{quantity}_{statistic}", Double)
        for quantity in ("tonnes", "grade_gpt", "ounces")
        for statistic in ("p10", "p50", "p90", "ok")
    ),
    PrimaryKeyConstraint("domain", "category", "cutoff_gpt"),
)

npv_bin = Table(
    "npv_bin",
    serving,
    Column("scenario", Text, nullable=False),
    Column("risk", Text, nullable=False, comment="total, grade o price"),
    Column("low_usd", Double, nullable=False),
    Column("high_usd", Double, nullable=False),
    Column("share", Double, nullable=False, comment="fracción de los casos"),
    PrimaryKeyConstraint("scenario", "risk", "low_usd"),
)

plan = Table(
    "plan",
    serving,
    Column("scenario", Text, primary_key=True),
    Column("npv_usd", Double, nullable=False),
    Column("npv_p10_usd", Double, nullable=False),
    Column("npv_p50_usd", Double, nullable=False),
    Column("npv_p90_usd", Double, nullable=False),
    Column("negative_share", Double, nullable=False, comment="fracción de casos con VAN negativo"),
    Column("npv_pretax_usd", Double, nullable=False, comment="antes de royalty minero y renta"),
    Column("irr", Double, comment="después de impuestos"),
    Column("ore_t", Double, nullable=False),
    Column("total_t", Double, nullable=False),
    Column("operating_years", Double, nullable=False),
)

plan_case_block = Table(
    "plan_case_block",
    serving,
    Column("id", Integer, primary_key=True),
    Column("shell", SmallInteger, nullable=False),
    Column("bench", SmallInteger, nullable=False),
    Column("tonnes", Double, nullable=False),
    Column("au_gpt", Double, nullable=False),
    Column("as_ppm", Double),
    comment="Bloques para rehacer el plan (minetwin.economics.plan.CaseInputs).",
)

plan_case_bench = Table(
    "plan_case_bench",
    serving,
    Column("shell", SmallInteger, nullable=False),
    Column("bench", SmallInteger, nullable=False),
    Column("rock_t", Double, nullable=False),
    Column("haul_usd", Double, nullable=False),
    PrimaryKeyConstraint("shell", "bench"),
)

web_table = Table(
    "web_table",
    serving,
    Column("dataset", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("version", Text, nullable=False, comment="huella del contenido"),
    Column("rows", Integer, nullable=False),
    Column("bytes", Integer, nullable=False),
    Column("content", LargeBinary, nullable=False, comment="Parquet"),
    PrimaryKeyConstraint("dataset", "name"),
)

published_model = Table(
    "published_model",
    app,
    Column("version", Integer, primary_key=True, autoincrement=False, comment="la de MLflow"),
    Column("created", DateTime(timezone=True), nullable=False),
    Column("run_id", Text, nullable=False),
    Column("r2_block", Double, nullable=False, comment="R² en bloques que el modelo no vio"),
    Column("evaluation", Text, nullable=False, comment="huella de los datos y la validación"),
    Column("content", LargeBinary, nullable=False, comment="zip de GradeModel.save"),
    comment="Modelo de ley para servir sin MLflow, en una sola fila.",
)

economics_run = Table(
    "economics_run",
    app,
    Column("id", Uuid, primary_key=True),
    Column("load_id", Text, nullable=False, comment="datos con que se calculó"),
    Column("params", JSONB, nullable=False),
    Column("params_key", Text, nullable=False, comment="huella de `params`"),
    Column("status", Text, nullable=False, comment="queued, running, done o failed"),
    Column("result", JSONB),
    Column("error", Text),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("finished_at", DateTime(timezone=True)),
    Index("economics_run_case", "load_id", "params_key", unique=True),
    Index("economics_run_created", "created_at"),
)
