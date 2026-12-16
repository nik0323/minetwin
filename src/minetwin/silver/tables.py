"""Armado de las tablas silver desde bronze (funciones puras; PLAN §5.1, ADR-020).

Cada tabla aplica una secuencia de reglas (`minetwin.silver.rules`). La primera regla que falla
manda la fila a cuarentena y la saca de las reglas siguientes, así que **cada fila de bronze
termina exactamente una vez en silver o en `quarantine`**; `load_audit` lo verifica por tabla.

Litología recibe su dominio desde `configs/domain_mapping.csv` (Q10, Q14; ADR-021).
Orden: survey, assay y lithology se limpian solos; collar usa los sondajes con survey válido (Q9);
al final, las filas hijas cuyo sondaje no quedó en collar van a cuarentena (FK).
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import pandas as pd

from minetwin.config import SilverConfig
from minetwin.drillholes.intervals import GAP_COLUMNS, find_gaps
from minetwin.geology.domains import DOMAIN_MAPPING, assign_domains, check_domain_assignment
from minetwin.io.bronze import make_load_id
from minetwin.schemas import silver as schemas
from minetwin.silver.rules import (
    check_duplicate_key,
    check_empty_columns,
    check_exact_duplicates,
    check_in_set,
    check_length_matches,
    check_numeric,
    check_overlaps,
    check_positive_length,
    check_range,
    check_required,
    flag_below_detection,
    flag_constant_spacing,
    join_details,
    parse_hole_id,
    parse_numeric,
)

TABLES: tuple[str, ...] = ("collar", "survey", "assay", "lithology")
QUARANTINE_COLUMNS: tuple[str, ...] = tuple(schemas.QUARANTINE.columns)

_SURVEY_COLUMNS = ("HOLE_NUMBER", "DEPTH", "azimuth_decimal", "dip_decimal")
_ASSAY_ELEMENTS = {
    "Ag_ppm_Lab": "ag_ppm",
    "As_ppm_Lab": "as_ppm",
    "Cu_ppm_Lab": "cu_ppm",
    "Zn_ppm_Lab": "zn_ppm",
}
_ASSAY_COLUMNS = (
    "HOLE_NUMBER",
    "depth_from",
    "depth_to",
    "Length",
    "Au_ppb_Lab",
    "SAMPLE_NUMBER",
    *_ASSAY_ELEMENTS,
)
_LITHO_COLUMNS = (
    "HOLE_NUMBER",
    "depth_from",
    "depth_to",
    "rock_type",
    "short_description",
    "Rock_Domain",
    "Rock_Code",
)
_META_COLUMNS = ("_load_id", "_source_file", "_source_row")

Check = Callable[[pd.DataFrame], "pd.Series[str]"]


@dataclass(frozen=True)
class SilverTables:
    """Resultado de bronze → silver; cada tabla cumple su esquema de `minetwin.schemas.silver`."""

    collar: pd.DataFrame
    survey: pd.DataFrame
    assay: pd.DataFrame
    lithology: pd.DataFrame
    quarantine: pd.DataFrame
    interval_gaps: pd.DataFrame
    load_audit: pd.DataFrame
    domain_mapping: pd.DataFrame

    def as_dict(self) -> dict[str, pd.DataFrame]:
        """Tablas por nombre (el nombre del archivo Parquet en `data/02_silver/`)."""
        return {
            "collar": self.collar,
            "survey": self.survey,
            "assay": self.assay,
            "lithology": self.lithology,
            "quarantine": self.quarantine,
            "interval_gaps": self.interval_gaps,
            "load_audit": self.load_audit,
            "domain_mapping": self.domain_mapping,
        }


@dataclass(frozen=True)
class _Stage:
    kept: pd.DataFrame
    quarantine: pd.DataFrame
    intervals: pd.DataFrame | None = None
    """Intervalos con forma válida (antes de PK/Q6/FK): base para los gaps (Q7)."""


def _require_columns(df: pd.DataFrame, columns: Sequence[str], table: str) -> None:
    missing = [c for c in (*columns, *_META_COLUMNS) if c not in df.columns]
    if missing:
        msg = f"bronze {table}: faltan columnas {missing}"
        raise ValueError(msg)


def _start(bronze: pd.DataFrame, record_key: "pd.Series[str]") -> pd.DataFrame:
    """Tabla de trabajo: columnas de bronze + clave legible + linaje."""
    work = bronze.drop(columns=list(_META_COLUMNS)).copy()
    work["record_key"] = record_key.astype("str")
    work["load_id"] = bronze["_load_id"].astype("str")
    work["source_file"] = bronze["_source_file"].astype("str")
    work["source_row"] = bronze["_source_row"].astype("int64")
    return work


def _apply(work: pd.DataFrame, steps: Sequence[tuple[str, Check]], table: str) -> _Stage:
    """Aplica reglas en orden; la primera que falla manda la fila a cuarentena."""
    kept = work
    rejected: list[pd.DataFrame] = []
    for rule, check in steps:
        detail = check(kept)
        bad = detail.notna()
        if bad.any():
            rejected.append(
                pd.DataFrame(
                    {
                        "table_name": table,
                        "record_key": kept.loc[bad, "record_key"],
                        "rule": rule,
                        "detail": detail[bad].astype("str"),
                        "load_id": kept.loc[bad, "load_id"],
                        "source_row": kept.loc[bad, "source_row"],
                    }
                )
            )
        kept = kept.loc[~bad]
    return _Stage(kept=kept, quarantine=_concat_quarantine(rejected))


def _concat_quarantine(frames: Sequence[pd.DataFrame]) -> pd.DataFrame:
    empty = pd.DataFrame(
        {
            "table_name": pd.Series(dtype="str"),
            "record_key": pd.Series(dtype="str"),
            "rule": pd.Series(dtype="str"),
            "detail": pd.Series(dtype="str"),
            "load_id": pd.Series(dtype="str"),
            "source_row": pd.Series(dtype="int64"),
        }
    )
    out = pd.concat([empty, *frames], ignore_index=True) if frames else empty
    return out.astype({c: "str" for c in QUARANTINE_COLUMNS if c != "source_row"}).astype(
        {"source_row": "int64"}
    )


def _numbers(work: pd.DataFrame, mapping: Mapping[str, str]) -> pd.DataFrame:
    """Agrega columnas numéricas (nombre silver) a partir de columnas de texto de bronze."""
    out = work.copy()
    for raw, name in mapping.items():
        out[name] = parse_numeric(out[raw])[0]
    return out


def _type_check(text_required: Sequence[str], numeric: Mapping[str, bool]) -> Check:
    def check(df: pd.DataFrame) -> "pd.Series[str]":
        parts = [check_required(df, text_required), check_numeric(df, numeric)]
        return join_details(df.index, parts)

    return check


def _ranges(*bounds: tuple[str, float | None, float | None]) -> Check:
    def check(df: pd.DataFrame) -> "pd.Series[str]":
        parts = [check_range(df, column, low, high) for column, low, high in bounds]
        return join_details(df.index, parts)

    return check


def _build_survey(bronze: pd.DataFrame, config: SilverConfig) -> _Stage:
    _require_columns(bronze, _SURVEY_COLUMNS, "survey")
    work = _start(bronze, bronze["HOLE_NUMBER"] + "@" + bronze["DEPTH"])
    work["hole_id"] = work["HOLE_NUMBER"]
    work = _numbers(work, {"DEPTH": "depth", "azimuth_decimal": "azimuth", "dip_decimal": "dip"})
    steps: list[tuple[str, Check]] = [
        (
            "TYPE",
            _type_check(
                ["HOLE_NUMBER"], {"DEPTH": True, "azimuth_decimal": True, "dip_decimal": True}
            ),
        ),
        ("RANGE", _ranges(("depth", 0.0, None), ("azimuth", 0.0, 360.0), ("dip", -90.0, 90.0))),
        ("PK", lambda df: check_duplicate_key(df, ["hole_id", "depth"])),
    ]
    stage = _apply(work, steps, "survey")
    kept = stage.kept.assign(upward=lambda df: df["dip"] > 0)  # Q11: se marca
    if config.positive_dip_is_down:
        # Q11: dip positivo = hacia abajo (confirmado por el usuario, 2026-12-16).
        kept = kept.assign(dip=lambda df: -df["dip"].abs())
    return _Stage(kept=kept, quarantine=stage.quarantine)


def _build_assay(bronze: pd.DataFrame, config: SilverConfig) -> _Stage:
    _require_columns(bronze, _ASSAY_COLUMNS, "assay")
    work = _start(bronze, bronze["SAMPLE_NUMBER"].fillna("(sin SAMPLE_NUMBER)"))
    work["hole_id"] = work["HOLE_NUMBER"]
    work["sample_id"] = work["SAMPLE_NUMBER"]
    work = _numbers(
        work,
        {
            "depth_from": "depth_from",
            "depth_to": "depth_to",
            "Length": "length",
            "Au_ppb_Lab": "au_ppb",
            **_ASSAY_ELEMENTS,
        },
    )
    numeric = {"depth_from": True, "depth_to": True, "Length": True, "Au_ppb_Lab": True}
    numeric |= dict.fromkeys(_ASSAY_ELEMENTS, False)  # Q3: nulo = sin dato
    element_ranges = [(name, 0.0, None) for name in ("au_ppb", *_ASSAY_ELEMENTS.values())]
    shape: list[tuple[str, Check]] = [
        ("TYPE", _type_check(["HOLE_NUMBER", "SAMPLE_NUMBER"], numeric)),
        ("RANGE", _ranges(("depth_from", 0.0, None), *element_ranges)),
        ("Q5", check_positive_length),
        ("LENGTH", lambda df: check_length_matches(df, tol=config.length_tolerance_m)),
    ]
    integrity: list[tuple[str, Check]] = [
        ("PK", lambda df: check_duplicate_key(df, ["sample_id"])),
        (
            "Q6",
            lambda df: check_overlaps(
                df,
                key="sample_id",
                tol=config.interval_tolerance_m,
                keep_seed=config.duplicate_samples_seed,
            ),
        ),
    ]
    stage = _apply_in_two_phases(work, shape, integrity, "assay")
    dl = config.au_detection_limit_ppb
    kept = stage.kept.assign(
        au_below_dl=flag_below_detection(stage.kept["au_ppb"], dl),  # Q4
        au_dl=dl,
    )
    return _Stage(kept=kept, quarantine=stage.quarantine, intervals=stage.intervals)


def _apply_in_two_phases(
    work: pd.DataFrame,
    shape: Sequence[tuple[str, Check]],
    integrity: Sequence[tuple[str, Check]],
    table: str,
) -> _Stage:
    """Reglas de forma (tipo, rango, largo) y luego de integridad (claves, traslapes).

    Los intervalos que pasan la primera fase son la base de los gaps (Q7): si un par de
    duplicados va a cuarentena por Q6, ese tramo sí fue muestreado y no es un gap.
    """
    first = _apply(work, shape, table)
    second = _apply(first.kept, integrity, table)
    return _Stage(
        kept=second.kept,
        quarantine=_concat_quarantine([first.quarantine, second.quarantine]),
        intervals=first.kept,
    )


def _integer_codes(df: pd.DataFrame) -> "pd.Series[str]":
    messages = [
        None if code == round(code) else f"Rock_Code: no es entero {raw!r}"
        for code, raw in zip(df["rock_code"].tolist(), df["Rock_Code"].tolist(), strict=True)
    ]
    return pd.Series(messages, index=df.index, dtype=object)


def _q14(df: pd.DataFrame, mapping: pd.DataFrame, config: SilverConfig) -> "pd.Series[str]":
    """Q14 con las excepciones de `description_overrides` (la descripción manda)."""
    messages = check_domain_assignment(df, mapping)
    tol = config.interval_tolerance_m
    for override in config.description_overrides:
        hit = (df["hole_id"] == override.hole_id) & (
            (df["depth_from"] - override.depth_from).abs() <= tol
        )
        messages[hit] = None
    return messages


def _build_lithology(
    bronze: pd.DataFrame, config: SilverConfig, domain_mapping: pd.DataFrame
) -> _Stage:
    _require_columns(bronze, _LITHO_COLUMNS, "lithology")
    work = _start(bronze, bronze["HOLE_NUMBER"] + "@" + bronze["depth_from"])
    work["hole_id"] = work["HOLE_NUMBER"]
    work["description"] = work["short_description"]
    work = _numbers(
        work, {"depth_from": "depth_from", "depth_to": "depth_to", "Rock_Code": "rock_code"}
    )
    unnamed = [c for c in bronze.columns if c.startswith("unnamed_")]
    type_check = _type_check(
        ["HOLE_NUMBER", "rock_type"], {"depth_from": True, "depth_to": True, "Rock_Code": True}
    )
    shape: list[tuple[str, Check]] = [
        ("Q15", lambda df: check_empty_columns(df, unnamed)),
        ("TYPE", type_check),
        ("TYPE", _integer_codes),
        ("RANGE", _ranges(("depth_from", 0.0, None))),
        ("Q5", check_positive_length),
    ]
    integrity: list[tuple[str, Check]] = [
        ("PK", lambda df: check_duplicate_key(df, ["hole_id", "depth_from"])),
        ("Q6", lambda df: check_overlaps(df, key="record_key", tol=config.interval_tolerance_m)),
        ("Q14", lambda df: _q14(df, domain_mapping, config)),
    ]
    stage = _apply_in_two_phases(work, shape, integrity, "lithology")
    # Q10: el dominio sale de la descripción (domain_mapping.csv), no de Rock_Domain/Rock_Code.
    domains = assign_domains(stage.kept, domain_mapping)
    kept = stage.kept.assign(
        rock_code=stage.kept["rock_code"].astype("int64"),
        domain=domains["domain"],
        domain_group=domains["domain_group"],
    )
    return _Stage(kept=kept, quarantine=stage.quarantine, intervals=stage.intervals)


def _build_collar(bronze: pd.DataFrame, survey_holes: set[str], config: SilverConfig) -> _Stage:
    coords = config.coordinates
    _require_columns(bronze, ("HOLE_NUMBER", coords.x, coords.y, coords.z), "collar")
    work = _start(bronze, bronze["HOLE_NUMBER"].fillna("(sin HOLE_NUMBER)"))
    work["hole_id"] = work["HOLE_NUMBER"]
    work = _numbers(work, {coords.x: "x", coords.y: "y", coords.z: "z"})  # Q13 [SUPUESTO]
    data_columns = [c for c in bronze.columns if c not in _META_COLUMNS]
    steps: list[tuple[str, Check]] = [
        ("TYPE", _type_check(["HOLE_NUMBER"], {coords.x: True, coords.y: True, coords.z: True})),
        ("Q8", lambda df: check_exact_duplicates(df, data_columns)),
        ("PK", lambda df: check_duplicate_key(df, ["hole_id"])),
        ("Q9", lambda df: check_in_set(df, "hole_id", survey_holes, "sondaje sin survey (Q9)")),
    ]
    stage = _apply(work, steps, "collar")
    kept = stage.kept.sort_values("source_row")
    suspect = flag_constant_spacing(  # Q12: se marca, no se excluye de silver
        kept,
        min_points=config.suspect_collars.min_points,
        tol=config.suspect_collars.tolerance_m,
    )
    parsed = parse_hole_id(kept["hole_id"])
    kept = kept.assign(
        campaign=parsed["campaign"],
        hole_type=parsed["hole_type"],
        coord_quality=suspect.map({True: "suspect", False: "ok"}).astype("str"),
    )
    return _Stage(kept=kept, quarantine=stage.quarantine)


def _enforce_parent(stage: _Stage, table: str, collar: _Stage) -> _Stage:
    """FK: las filas hijas cuyo sondaje no quedó en collar silver van a cuarentena."""
    valid = set(collar.kept["hole_id"])
    parent_rules: dict[str, list[str]] = {}
    for key, rule in zip(collar.quarantine["record_key"], collar.quarantine["rule"], strict=True):
        parent_rules.setdefault(key, [])
        if rule not in parent_rules[key]:
            parent_rules[key].append(rule)

    def reason(hole: str) -> str:
        rules = parent_rules.get(hole)
        if not rules:
            return "no existe en collar"
        decisive = [r for r in rules if r != "Q8"] or rules  # Q8 solo descarta la copia
        return f"collar en cuarentena: {', '.join(decisive)}"

    def check(df: pd.DataFrame) -> "pd.Series[str]":
        messages = [
            None if hole in valid else f"sondaje {hole} no está en collar silver ({reason(hole)})"
            for hole in df["hole_id"].tolist()
        ]
        return pd.Series(messages, index=df.index, dtype=object)

    fk = _apply(stage.kept, [("FK", check)], table)
    return _Stage(
        kept=fk.kept,
        quarantine=_concat_quarantine([stage.quarantine, fk.quarantine]),
        intervals=stage.intervals,
    )


def _max_depth(
    collar: pd.DataFrame, children: Sequence[tuple[pd.DataFrame, str]]
) -> "pd.Series[float]":
    depths = pd.concat(
        [df[["hole_id", column]].rename(columns={column: "depth"}) for df, column in children]
    )
    deepest = depths.groupby("hole_id")["depth"].max()
    return collar["hole_id"].map(deepest).astype(float)


def _gaps(table: str, stage: _Stage, tol: float) -> pd.DataFrame:
    intervals = stage.intervals if stage.intervals is not None else stage.kept
    gaps = find_gaps(intervals, tol=tol)
    gaps.insert(0, "table_name", table)
    return gaps.astype({"table_name": "str"})


def _audit(
    table: str,
    bronze: pd.DataFrame,
    kept: pd.DataFrame,
    quarantine: pd.DataFrame,
    sha256: str,
) -> dict[str, object]:
    load_ids = bronze["_load_id"].unique().tolist()
    files = bronze["_source_file"].unique().tolist()
    if len(load_ids) > 1 or len(files) > 1:
        msg = f"bronze {table}: se esperaba una sola carga, hay {load_ids}"
        raise ValueError(msg)
    rows_in, rows_ok, rows_q = (
        len(bronze),
        len(kept),
        int((quarantine["table_name"] == table).sum()),
    )
    if rows_in != rows_ok + rows_q:
        msg = f"{table}: {rows_in} filas de bronze ≠ {rows_ok} en silver + {rows_q} en cuarentena"
        raise RuntimeError(msg)
    return {
        "table_name": table,
        "load_id": load_ids[0] if load_ids else make_load_id(table, sha256),
        "source_file": files[0] if files else "(vacío)",
        "source_sha256": sha256,
        "rows_in": rows_in,
        "rows_ok": rows_ok,
        "rows_quarantined": rows_q,
    }


def _select(df: pd.DataFrame, schema_columns: Sequence[str], order: Sequence[str]) -> pd.DataFrame:
    return df.sort_values(list(order), kind="stable")[list(schema_columns)].reset_index(drop=True)


def build_silver(
    bronze: Mapping[str, pd.DataFrame],
    source_sha256: Mapping[str, str],
    config: SilverConfig,
    domain_mapping: pd.DataFrame,
) -> SilverTables:
    """Construye silver desde las tablas bronze (función pura).

    Args:
        bronze: tablas bronze por nombre (`collar`, `survey`, `assay`, `lithology`), con todas las
            columnas como texto más `_load_id`, `_source_file` y `_source_row`.
        source_sha256: SHA-256 del CSV de origen de cada tabla (para `load_audit`).
        config: parámetros de silver (`configs/silver.yaml`).
        domain_mapping: mapeo litología → dominio (`minetwin.geology.domains.load_domain_mapping`).

    Returns:
        Tablas silver, cuarentena, gaps (Q7) y auditoría de carga; cada una validada con su
        esquema pandera.

    Raises:
        ValueError: si falta una tabla o una columna de bronze.
        pandera.errors.SchemaErrors: si una tabla no cumple su esquema (error de programación).
    """
    missing = [t for t in TABLES if t not in bronze or t not in source_sha256]
    if missing:
        msg = f"faltan tablas bronze (o su SHA-256): {missing}"
        raise ValueError(msg)
    survey = _build_survey(bronze["survey"], config)
    assay = _build_assay(bronze["assay"], config)
    lithology = _build_lithology(bronze["lithology"], config, domain_mapping)
    collar = _build_collar(bronze["collar"], set(survey.kept["hole_id"]), config)
    survey = _enforce_parent(survey, "survey", collar)
    assay = _enforce_parent(assay, "assay", collar)
    lithology = _enforce_parent(lithology, "lithology", collar)

    collar_kept = collar.kept.assign(
        max_depth=_max_depth(
            collar.kept,
            [(survey.kept, "depth"), (assay.kept, "depth_to"), (lithology.kept, "depth_to")],
        )
    )
    quarantine = _concat_quarantine(
        [collar.quarantine, survey.quarantine, assay.quarantine, lithology.quarantine]
    )
    quarantine = quarantine.sort_values(["table_name", "source_row"], kind="stable").reset_index(
        drop=True
    )
    tol = config.interval_tolerance_m
    gaps = pd.concat(
        [_gaps("assay", assay, tol), _gaps("lithology", lithology, tol)],
        ignore_index=True,
    )
    kept = {
        "collar": collar_kept,
        "survey": survey.kept,
        "assay": assay.kept,
        "lithology": lithology.kept,
    }
    audit = pd.DataFrame(
        [_audit(t, bronze[t], kept[t], quarantine, source_sha256[t]) for t in TABLES]
    ).astype({"rows_in": "int64", "rows_ok": "int64", "rows_quarantined": "int64"})

    tables = SilverTables(
        collar=_select(collar_kept, list(schemas.COLLAR.columns), ["hole_id"]),
        survey=_select(survey.kept, list(schemas.SURVEY.columns), ["hole_id", "depth"]),
        assay=_select(
            assay.kept, list(schemas.ASSAY.columns), ["hole_id", "depth_from", "sample_id"]
        ),
        lithology=_select(
            lithology.kept, list(schemas.LITHOLOGY.columns), ["hole_id", "depth_from"]
        ),
        quarantine=quarantine,
        interval_gaps=gaps[["table_name", *GAP_COLUMNS]],
        load_audit=audit,
        domain_mapping=domain_mapping.reset_index(drop=True),
    )
    validate_silver(tables)
    return tables


def validate_silver(tables: SilverTables) -> None:
    """Valida cada tabla contra su esquema pandera (todas las fallas juntas).

    Args:
        tables: tablas silver.

    Raises:
        pandera.errors.SchemaErrors: con el detalle de cada violación.
    """
    schemas.COLLAR.validate(tables.collar, lazy=True)
    schemas.SURVEY.validate(tables.survey, lazy=True)
    schemas.ASSAY.validate(tables.assay, lazy=True)
    schemas.LITHOLOGY.validate(tables.lithology, lazy=True)
    schemas.QUARANTINE.validate(tables.quarantine, lazy=True)
    schemas.INTERVAL_GAPS.validate(tables.interval_gaps, lazy=True)
    schemas.LOAD_AUDIT.validate(tables.load_audit, lazy=True)
    DOMAIN_MAPPING.validate(tables.domain_mapping, lazy=True)
