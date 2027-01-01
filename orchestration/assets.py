"""Assets Dagster: raw → bronze → silver → DuckDB + reporte → gold (PLAN §9.1).

Solo orquesta (CLAUDE.md): cada asset llama a `minetwin.*` y publica metadata (filas, `load_id`,
hash, rutas). Dagster registra además la duración de cada paso.

- `raw_files`: resume `data/00_raw/`; su check bloqueante `coincide_con_manifiesto` impide que
  corra nada aguas abajo si un archivo crudo cambió (PLAN §3.4).
- `bronze_<tabla>`: una tabla por CSV de `configs/ingest.yaml`.
- `silver_<tabla>`: tablas silver, cuarentena, gaps, auditoría y mapeo de dominios; checks
  `filas_cuadran` y `esquemas_pandera` sobre `silver_load_audit`.
- `silver_duckdb`: base DuckDB con todas las tablas silver.
- `data_quality_report`: `reports/data_quality.md`.
- `drillhole_traces`: trazas desurveyadas por curvatura mínima (gold, tarea 2.1).
- `intervals_merged`: assay ∪ litología divididos en contactos, con punto medio 3D (gold, 2.2).
- `eda_stats`, `grade_caps`, `eda_report`: EDA por dominio, topes y `reports/eda.md` (2.4).
- `public_contrast`, `public_contrast_report`: contraste con datos públicos (2.5). Leen
  `data/external/`, que se descarga aparte con `make external` (ADR-025): sin esas fuentes, o si no
  calzan con su SHA-256, el asset falla con un mensaje que lo dice.
- `price_files`: descarga las planillas de precios. Usa la red, como `plant_files` y
  `grinding_files`: queda fuera del job `pipeline` y lo corre el job `precios`, programado cada
  mes (6.4, ADR-031).
- `gold_price_monthly`, `price_summary`, `price_crosscheck`, `price_sources`, `price_report`:
  precios desde las planillas registradas, con tres checks que avisan sin bloquear (6.4).
- `viewer_segments`, `viewer_collars`: tablas del visor 3D de la web (2.6).
- `domain_contacts`, `contact_profiles`, `contact_classes`, `domain_grade_stats`,
  `domain_report`: validación de dominios y contactos duros/blandos (3.1).
- `composites_<L>m`, `composite_stats`, `composite_metal_balance`, `composites_report`:
  compósitos por dominio de estimación (3.3). `write_composites` no escribe nada si el metal no
  se conserva, y el check bloqueante `conserva_metal` cuelga del compósito principal.
- `variogram_fan`, `variogram_sections`: variografía por azimut y en planos verticales (9.3).
- `variogram_experimental`, `variogram_maps`, `variogram_models`, `variography_report`:
  variografía por dominio sobre los compósitos principales (4.1).
- `block_model`, `block_model_summary`, `kriging_report`: modelo de bloques por kriging
  ordinario y simple (4.2).
- `validation_*`, `validation_report`: validación del modelo de bloques (4.3).
- `ik_*`, `block_model_ik`, `ik_report`: kriging de indicadores de la mediana (4.4).
- `block_model_sgs` (Zarr), `block_model_sgs_summary`, `sgs_realizations`, `sgs_summary`,
  `sgs_report`: simulación gaussiana secuencial (5.1).
- `sgs_validation_*`, `sgs_validation_report`: validación de las realizaciones (5.2).
- `block_class`, `grade_tonnage`, `grade_tonnage_summary`, `probability_tonnage`,
  `resources_report`: clasificación y curvas tonelaje-ley con bandas (5.3).
- `ml_*`, `ml_report`: ley de Au, dominio y ensayos anómalos con validación espacial (7.1).
- `plant_files`, `plant_*`, `plant_report`: descarga y sensor virtual de sílice (10.1).
- `grinding_files`, `grinding_*`, `grinding_report`: molienda de una planta de oro (10.3).
- `ml_grade_model`: modelo de ley en el registro de MLflow, si hay servidor (7.2).
- `serving_database`: gold en PostgreSQL + PostGIS para la API y la web, si hay base (8.1 y 8.2).
- `domain_solids`, `domain_cells`, `solids_report`: sólidos de dominio por modelamiento
  implícito, con sus VTK en `data/03_gold/solids/` y la partición en celdas (3.2).

Los modelos dbt gold (2.3) están en `orchestration.dbt_assets`.
"""

import os
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import dagster as dg
from pandera.errors import SchemaErrors

from minetwin.block_model.resources_io import CLASS_TABLE, write_resources
from minetwin.block_model.resources_io import REPORT_NAME as RESOURCES_REPORT_NAME
from minetwin.block_model.resources_io import TABLES as RESOURCES_TABLES
from minetwin.config import find_project_root, load_composites_config, load_ingest_config
from minetwin.drillholes.compositing_io import BALANCE_TABLE as COMPOSITE_BALANCE_TABLE
from minetwin.drillholes.compositing_io import MAX_RELATIVE_ERROR, check_metal, write_composites
from minetwin.drillholes.compositing_io import REPORT_NAME as COMPOSITES_REPORT_NAME
from minetwin.drillholes.compositing_io import STATS_TABLE as COMPOSITE_STATS_TABLE
from minetwin.drillholes.merged import MERGED_TABLE, write_intervals_merged
from minetwin.drillholes.traces import TRACES_TABLE, holes_above_collar, write_traces
from minetwin.economics.pit_io import REPORT_NAME as PIT_REPORT_NAME
from minetwin.economics.pit_io import TABLES as PIT_TABLES
from minetwin.economics.pit_io import result_frames as pit_frames
from minetwin.economics.pit_io import write_pits
from minetwin.economics.plan_io import REPORT_NAME as PLAN_REPORT_NAME
from minetwin.economics.plan_io import TABLES as PLAN_TABLES
from minetwin.economics.plan_io import result_frames as plan_frames
from minetwin.economics.plan_io import write_plans
from minetwin.economics.prices_io import (
    PRICES_TABLE,
    price_status,
    refresh_prices,
    write_prices,
)
from minetwin.economics.prices_io import REPORT_NAME as PRICE_REPORT_NAME
from minetwin.economics.prices_io import TABLES as PRICE_TABLES
from minetwin.economics.prices_io import result_frames as price_frames
from minetwin.geology.contrast_io import POSITIONS_TABLE, write_contrast
from minetwin.geology.contrast_io import REPORT_NAME as CONTRAST_REPORT_NAME
from minetwin.geology.domain_validation import REPORT_NAME as DOMAINS_REPORT_NAME
from minetwin.geology.domain_validation import TABLES as DOMAIN_TABLES
from minetwin.geology.domain_validation import write_domain_validation
from minetwin.geology.domains import load_domain_mapping
from minetwin.geology.solids_io import CELLS_TABLE, SOLIDS_DIR, write_domain_solids
from minetwin.geology.solids_io import REPORT_NAME as SOLIDS_REPORT_NAME
from minetwin.geology.solids_io import TABLE as SOLIDS_TABLE
from minetwin.geomet.geomet_io import REPORT_NAME as GEOMET_REPORT_NAME
from minetwin.geomet.geomet_io import TABLES as GEOMET_TABLES
from minetwin.geomet.geomet_io import result_frames as geomet_frames
from minetwin.geomet.geomet_io import write_geomet
from minetwin.geostats.eda_io import CAPS_TABLE, STATS_TABLE, write_eda
from minetwin.geostats.eda_io import REPORT_NAME as EDA_REPORT_NAME
from minetwin.geostats.ik_io import REPORT_NAME as IK_REPORT_NAME
from minetwin.geostats.ik_io import TABLES as IK_TABLES
from minetwin.geostats.ik_io import write_ik
from minetwin.geostats.kriging_io import BLOCK_TABLE, SUMMARY_TABLE, write_kriging
from minetwin.geostats.kriging_io import REPORT_NAME as KRIGING_REPORT_NAME
from minetwin.geostats.sgs_io import REPORT_NAME as SGS_REPORT_NAME
from minetwin.geostats.sgs_io import TABLES as SGS_TABLES
from minetwin.geostats.sgs_io import ZARR_NAME as SGS_ZARR_NAME
from minetwin.geostats.sgs_io import write_sgs
from minetwin.geostats.sgs_validation_io import REPORT_NAME as SGS_VALIDATION_REPORT_NAME
from minetwin.geostats.sgs_validation_io import TABLES as SGS_VALIDATION_TABLES
from minetwin.geostats.sgs_validation_io import write_sgs_validation
from minetwin.geostats.validation_io import REPORT_NAME as VALIDATION_REPORT_NAME
from minetwin.geostats.validation_io import TABLES as VALIDATION_TABLES
from minetwin.geostats.validation_io import write_validation
from minetwin.geostats.variography_io import REPORT_NAME as VARIOGRAPHY_REPORT_NAME
from minetwin.geostats.variography_io import TABLES as VARIOGRAM_TABLES
from minetwin.geostats.variography_io import tables as variography_tables
from minetwin.geostats.variography_io import write_variography
from minetwin.geostats.variography_views import TABLES as VARIOGRAPHY_VIEW_TABLES
from minetwin.geostats.variography_views import write_views
from minetwin.grinding.grinding_io import REPORT_NAME as GRINDING_REPORT_NAME
from minetwin.grinding.grinding_io import TABLES as GRINDING_TABLES
from minetwin.grinding.grinding_io import result_frames as grinding_frames
from minetwin.grinding.grinding_io import write_grinding
from minetwin.io.bronze import ingest_bronze
from minetwin.io.external import download_sources
from minetwin.io.manifest import read_manifest, verify_raw
from minetwin.ml.ml_io import REPORT_NAME as ML_REPORT_NAME
from minetwin.ml.ml_io import TABLES as ML_TABLES
from minetwin.ml.ml_io import read_inputs, write_result
from minetwin.ml.ml_io import result_frames as ml_frames
from minetwin.plant.plant_io import REPORT_NAME as PLANT_REPORT_NAME
from minetwin.plant.plant_io import TABLES as PLANT_TABLES
from minetwin.plant.plant_io import result_frames as plant_frames
from minetwin.plant.plant_io import write_plant
from minetwin.serving.database import connect_engine, database_url
from minetwin.serving.frames import sources
from minetwin.serving.load import load_project
from minetwin.silver.build import SILVER_TABLES, build_silver_from_bronze
from minetwin.silver.duckdb_load import DUCKDB_NAME, load_silver_duckdb
from minetwin.silver.report import REPORT_NAME, read_silver_tables, write_quality_report
from minetwin.silver.tables import TABLES, validate_silver
from minetwin.viz.viewer_data import COLLARS_TABLE, SEGMENTS_TABLE, write_viewer_data
from orchestration.resources import HttpClient, ProjectPaths

# Las claves de los assets se fijan al cargar las definiciones, con las tablas de
# `configs/ingest.yaml` del repositorio (montado en el contenedor de Dagster).
_DEFINITIONS_ROOT = find_project_root(Path(__file__).parent)
BRONZE_TABLES: tuple[str, ...] = tuple(
    sorted(load_ingest_config(_DEFINITIONS_ROOT / "configs" / "ingest.yaml").tables)
)
BRONZE_KEYS: tuple[dg.AssetKey, ...] = tuple(dg.AssetKey(f"bronze_{t}") for t in BRONZE_TABLES)
SILVER_KEYS: tuple[dg.AssetKey, ...] = tuple(dg.AssetKey(f"silver_{t}") for t in SILVER_TABLES)

_COMPOSITES = load_composites_config(_DEFINITIONS_ROOT / "configs" / "composites.yaml")
COMPOSITE_TABLES: tuple[str, ...] = tuple(_COMPOSITES.table_name(v) for v in _COMPOSITES.lengths_m)
COMPOSITE_DEFAULT_TABLE: str = _COMPOSITES.table_name(_COMPOSITES.default_length_m)

_RAW_CHECK = "coincide_con_manifiesto"


@dg.asset(
    group_name="raw",
    check_specs=[dg.AssetCheckSpec(_RAW_CHECK, asset="raw_files", blocking=True)],
    description="Archivos crudos de data/00_raw (solo lectura) y su manifiesto SHA-256.",
)
def raw_files(paths: ProjectPaths) -> dg.MaterializeResult:
    """Verifica `data/00_raw/` contra `data/raw_manifest.json`."""
    manifest_path = paths.layer("raw_manifest")
    manifest = read_manifest(manifest_path)
    diff = verify_raw(paths.layer("raw"), manifest)
    return dg.MaterializeResult(
        metadata={
            "archivos": len(manifest.files),
            "bytes": sum(e.size_bytes for e in manifest.files),
            "zip_origen": manifest.source.name if manifest.source else "(ninguno)",
            "manifiesto": dg.MetadataValue.path(str(manifest_path)),
        },
        check_results=[
            dg.AssetCheckResult(
                check_name=_RAW_CHECK,
                passed=diff.ok,
                severity=dg.AssetCheckSeverity.ERROR,
                metadata={"diferencias": diff.describe()},
            )
        ],
    )


@dg.multi_asset(
    name="bronze",
    specs=[
        dg.AssetSpec(
            f"bronze_{t}",
            deps=["raw_files"],
            group_name="bronze",
            description=f"Tabla bronze `{t}`: CSV crudo como texto + metadata de carga (ADR-019).",
        )
        for t in BRONZE_TABLES
    ],
)
def bronze(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Carga cada CSV de `configs/ingest.yaml` a `data/01_bronze/<tabla>.parquet`."""
    results = ingest_bronze(
        paths.layer("raw"), paths.layer("raw_manifest"), paths.layer("bronze"), paths.ingest()
    )
    for result in results:
        yield dg.MaterializeResult(
            asset_key=f"bronze_{result.table_name}",
            metadata={
                "filas": result.rows,
                "load_id": result.load_id,
                "ruta": dg.MetadataValue.path(str(result.path)),
            },
        )


@dg.multi_asset(
    name="silver",
    specs=[
        dg.AssetSpec(
            f"silver_{t}",
            deps=[f"bronze_{b}" for b in TABLES],
            group_name="silver",
            description=f"Tabla silver `{t}` (reglas Q1–Q15, cuarentena; ADR-020, ADR-021).",
        )
        for t in SILVER_TABLES
    ],
    check_specs=[
        dg.AssetCheckSpec("filas_cuadran", asset="silver_load_audit"),
        dg.AssetCheckSpec("esquemas_pandera", asset="silver_load_audit"),
    ],
)
def silver(paths: ProjectPaths) -> Iterator[dg.MaterializeResult | dg.AssetCheckResult]:
    """Construye `data/02_silver/` desde bronze y verifica la contabilidad y los esquemas."""
    config = paths.silver()
    silver_dir = paths.layer("silver")
    tables = build_silver_from_bronze(
        paths.layer("bronze"),
        silver_dir,
        config,
        load_domain_mapping(config.domain_mapping_path(paths.root_path())),
    )
    for name, df in tables.as_dict().items():
        metadata: dict[str, int] = {"filas": len(df)}
        if name == "quarantine":
            counts = df.groupby(["table_name", "rule"]).size().reset_index(name="n")
            for table, rule, n in counts.itertuples(index=False, name=None):
                metadata[f"{table}.{rule}"] = int(n)
        yield dg.MaterializeResult(asset_key=f"silver_{name}", metadata=metadata)

    audit = tables.load_audit
    adds_up = bool((audit["rows_in"] == audit["rows_ok"] + audit["rows_quarantined"]).all())
    yield dg.AssetCheckResult(
        asset_key="silver_load_audit",
        check_name="filas_cuadran",
        passed=adds_up,
        metadata={"filas_bronze": int(audit["rows_in"].sum())},
    )
    try:
        validate_silver(read_silver_tables(silver_dir))
        errors = ""
    except SchemaErrors as exc:
        errors = str(exc)
    yield dg.AssetCheckResult(
        asset_key="silver_load_audit",
        check_name="esquemas_pandera",
        passed=not errors,
        metadata={"errores": errors or "ninguno"},
    )


@dg.asset(
    deps=list(SILVER_KEYS),
    group_name="silver",
    description="Base DuckDB con las tablas silver (data/02_silver/silver.duckdb).",
)
def silver_duckdb(paths: ProjectPaths) -> dg.MaterializeResult:
    """Carga los Parquet de silver a DuckDB."""
    db_path = paths.layer("silver") / DUCKDB_NAME
    counts = load_silver_duckdb(paths.layer("silver"), db_path, SILVER_TABLES)
    return dg.MaterializeResult(metadata={"ruta": dg.MetadataValue.path(str(db_path)), **counts})


@dg.asset(
    deps=[*SILVER_KEYS, *BRONZE_KEYS],
    group_name="reports",
    description="Reporte de calidad de datos Q1–Q15 (reports/data_quality.md).",
)
def data_quality_report(paths: ProjectPaths) -> dg.MaterializeResult:
    """Escribe el reporte de calidad desde silver y bronze."""
    out = paths.layer("reports") / REPORT_NAME
    text = write_quality_report(paths.layer("silver"), paths.layer("bronze"), out, paths.silver())
    return dg.MaterializeResult(
        metadata={"ruta": dg.MetadataValue.path(str(out)), "reporte": dg.MetadataValue.md(text)}
    )


@dg.asset(
    deps=["silver_collar", "silver_survey"],
    group_name="gold",
    description="Trazas desurveyadas por curvatura mínima (data/03_gold/drillhole_traces.parquet).",
)
def drillhole_traces(paths: ProjectPaths) -> dg.MaterializeResult:
    """Desurvey de todos los sondajes de silver (tarea 2.1)."""
    traces = write_traces(paths.layer("silver"), paths.layer("gold"))
    rising = holes_above_collar(traces, tol_m=1.0)
    return dg.MaterializeResult(
        metadata={
            "sondajes": int(traces["hole_id"].nunique()),
            "estaciones": len(traces),
            "sobre_el_collar_q11": len(rising),
            "ruta": dg.MetadataValue.path(str(paths.layer("gold") / f"{TRACES_TABLE}.parquet")),
        }
    )


@dg.asset(
    deps=["drillhole_traces", "silver_collar", "silver_assay", "silver_lithology"],
    group_name="gold",
    description="Intervalos assay ∪ litología divididos en contactos, con punto medio 3D.",
)
def intervals_merged(paths: ProjectPaths) -> dg.MaterializeResult:
    """Merge de intervalos y coordenadas de puntos medios (tarea 2.2)."""
    config = paths.silver()
    merged = write_intervals_merged(
        paths.layer("silver"),
        paths.layer("gold"),
        tol=config.interval_tolerance_m,
        exclude_suspect=config.suspect_collars.exclude_from_estimation,
    )
    with_assay = merged["sample_id"].notna()
    with_domain = merged["domain"].notna()
    return dg.MaterializeResult(
        metadata={
            "segmentos": len(merged),
            "con_ensayo": int(with_assay.sum()),
            "con_dominio": int(with_domain.sum()),
            "con_ambos": int((with_assay & with_domain).sum()),
            "metros": round(float(merged["length"].sum()), 2),
            "sondajes_fuera_de_la_estimacion_q12": int(
                merged.loc[~merged["for_estimation"], "hole_id"].nunique()
            ),
            "ruta": dg.MetadataValue.path(str(paths.layer("gold") / f"{MERGED_TABLE}.parquet")),
        }
    )


@dg.multi_asset(
    specs=[
        dg.AssetSpec(
            "eda_stats",
            deps=["intervals_merged"],
            group_name="gold",
            description="Estadísticas por dominio y elemento: cruda, desagrupada y topada.",
        ),
        dg.AssetSpec(
            "grade_caps",
            deps=["intervals_merged"],
            group_name="gold",
            description="Topes por dominio y elemento (Parrish + percentil configurado).",
        ),
        dg.AssetSpec(
            "eda_report",
            deps=["intervals_merged"],
            group_name="reports",
            description="Reporte de la EDA (reports/eda.md).",
        ),
    ]
)
def eda(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """EDA, desagrupamiento y topes por dominio (tarea 2.4)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    result = write_eda(gold, reports, paths.eda(), paths.silver().au_detection_limit_ppb)
    n_caps = int(result.caps["cap_needed"].sum()) if not result.caps.empty else 0
    yield dg.MaterializeResult(
        asset_key="eda_stats",
        metadata={
            "filas": len(result.stats),
            "dominios": int(result.stats["domain"].nunique()),
            "ruta": dg.MetadataValue.path(str(gold / f"{STATS_TABLE}.parquet")),
        },
    )
    yield dg.MaterializeResult(
        asset_key="grade_caps",
        metadata={
            "filas": len(result.caps),
            "topes": n_caps,
            "ruta": dg.MetadataValue.path(str(gold / f"{CAPS_TABLE}.parquet")),
        },
    )
    out = reports / EDA_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="eda_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


@dg.multi_asset(
    specs=[
        dg.AssetSpec(
            "public_contrast",
            deps=["intervals_merged", "grade_caps"],
            group_name="gold",
            description="Posición percentil de las leyes del proyecto en los modelos del USGS.",
        ),
        dg.AssetSpec(
            "public_contrast_report",
            deps=["intervals_merged", "grade_caps"],
            group_name="reports",
            description="Reporte del contraste con datos públicos (reports/contraste_publico.md).",
        ),
    ]
)
def public_contrast(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Contraste con datos públicos (tarea 2.5); requiere `make external` una vez."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    result = write_contrast(paths.root_path())
    yield dg.MaterializeResult(
        asset_key="public_contrast",
        metadata={
            "filas": len(result.positions),
            "ruta": dg.MetadataValue.path(str(gold / f"{POSITIONS_TABLE}.parquet")),
        },
    )
    out = reports / CONTRAST_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="public_contrast_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


@dg.asset(group_name="external")
def price_files(paths: ProjectPaths, http: HttpClient) -> dg.MaterializeResult:
    """Planillas de precios vigentes en `data/external/` (usa la red; tarea 6.4, ADR-031)."""
    updates = refresh_prices(paths.prices(), paths.layer("external"), http.get)
    return dg.MaterializeResult(
        metadata={
            u.name: f"no se actualizó, se conserva la copia: {u.error}"
            if u.status == "failed"
            else f"{'sin cambios' if u.status == 'unchanged' else 'actualizada'}, hasta "
            f"{u.last_month:%Y-%m}; {u.new_months} meses nuevos, {u.revised_months} corregidos"
            for u in updates
        }
    )


@dg.multi_asset(
    specs=[
        *(
            dg.AssetSpec(
                name,
                deps=["price_files"],
                group_name="gold",
                description="Precios mensuales nominales del oro y la plata, USD/oz troy (6.4).",
            )
            for name in PRICE_TABLES
        ),
        dg.AssetSpec(
            "price_report",
            deps=["price_files"],
            group_name="reports",
            description="Reporte de precios (reports/precios.md).",
        ),
    ],
    check_specs=[
        dg.AssetCheckSpec(
            "serie_al_dia",
            asset=PRICES_TABLE,
            description="El último precio no está más atrasado que lo normal de la fuente.",
        ),
        dg.AssetCheckSpec(
            "coincide_con_cochilco",
            asset=PRICES_TABLE,
            description="Pink Sheet y Cochilco coinciden en los últimos años comunes.",
        ),
        dg.AssetCheckSpec(
            "precio_base_vigente",
            asset=PRICES_TABLE,
            description="El precio base sigue cerca del promedio con que se fijó.",
        ),
    ],
)
def metal_prices(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Tablas de precios, contraste con Cochilco y avisos (sin red; tarea 6.4)."""
    gold, reports, config = paths.layer("gold"), paths.layer("reports"), paths.prices()
    result = write_prices(paths.root_path())
    status = price_status(result, config, paths.economics().revenue.price_usd_oz, date.today())
    checks = [
        dg.AssetCheckResult(
            check_name=name,
            passed=passed,
            severity=dg.AssetCheckSeverity.WARN,
            metadata={label: value},
        )
        for name, passed, label, value in (
            ("serie_al_dia", status.up_to_date, "meses_de_atraso", status.months_behind),
            (
                "coincide_con_cochilco",
                status.crosscheck_ok,
                "diferencia_maxima",
                status.max_difference,
            ),
            (
                "precio_base_vigente",
                status.base_ok,
                "diferencia_con_el_promedio",
                status.base_gap,
            ),
        )
    ]
    for name, frame in zip(PRICE_TABLES, price_frames(result), strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
            check_results=checks if name == PRICES_TABLE else [],
        )
    out = reports / PRICE_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="price_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


@dg.multi_asset(
    specs=[
        dg.AssetSpec(
            "viewer_segments",
            deps=["intervals_merged", "drillhole_traces", "drillhole_summary"],
            group_name="gold",
            description="Tramos con sus extremos en 3D, ley de Au y dominio (visor web).",
        ),
        dg.AssetSpec(
            "viewer_collars",
            deps=["drillhole_summary"],
            group_name="gold",
            description="Collares y resumen por sondaje (visor web).",
        ),
    ]
)
def viewer_data(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Tablas del visor 3D (tarea 2.6)."""
    gold = paths.layer("gold")
    segments = write_viewer_data(gold)
    yield dg.MaterializeResult(
        asset_key="viewer_segments",
        metadata={
            "filas": len(segments),
            "sondajes": int(segments["hole_id"].nunique()),
            "ruta": dg.MetadataValue.path(str(gold / f"{SEGMENTS_TABLE}.parquet")),
        },
    )
    yield dg.MaterializeResult(
        asset_key="viewer_collars",
        metadata={"ruta": dg.MetadataValue.path(str(gold / f"{COLLARS_TABLE}.parquet"))},
    )


@dg.multi_asset(
    specs=[
        *(
            dg.AssetSpec(
                name,
                deps=["intervals_merged"],
                group_name="gold",
                description="Validación de dominios: contactos, perfiles, clases y leyes (3.1).",
            )
            for name in DOMAIN_TABLES
        ),
        dg.AssetSpec(
            "domain_report",
            deps=["intervals_merged"],
            group_name="reports",
            description="Reporte de validación de dominios (reports/dominios.md).",
        ),
    ]
)
def domain_validation(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Validación de dominios de estimación y contactos duros/blandos (tarea 3.1)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    result = write_domain_validation(paths.root_path())
    tables = (result.contacts, result.profiles, result.classes, result.stats)
    for name, table in zip(DOMAIN_TABLES, tables, strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(table),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    out = reports / DOMAINS_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="domain_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


@dg.multi_asset(
    specs=[
        dg.AssetSpec(
            SOLIDS_TABLE,
            deps=["intervals_merged"],
            group_name="gold",
            description="Sólidos de dominio (RBF de distancia con signo) y su validación (3.2).",
        ),
        dg.AssetSpec(
            CELLS_TABLE,
            deps=["intervals_merged"],
            group_name="gold",
            description="Partición en celdas de los sólidos: dominio de cada celda (3.2).",
        ),
        dg.AssetSpec(
            "solids_report",
            deps=["intervals_merged"],
            group_name="reports",
            description="Reporte de sólidos de dominio (reports/solidos.md).",
        ),
    ]
)
def domain_solids(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Sólidos de dominio por modelamiento implícito y export VTK (tarea 3.2)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    result = write_domain_solids(paths.root_path())
    yield dg.MaterializeResult(
        asset_key=SOLIDS_TABLE,
        metadata={
            "filas": len(result.summary),
            "acierto_por_sondajes": dg.MetadataValue.float(result.overall["cv_accuracy"]),
            "ruta": dg.MetadataValue.path(str(gold / f"{SOLIDS_TABLE}.parquet")),
            "vtk": dg.MetadataValue.path(str(gold / SOLIDS_DIR)),
        },
    )
    yield dg.MaterializeResult(
        asset_key=CELLS_TABLE,
        metadata={
            "filas": len(result.cells),
            "ruta": dg.MetadataValue.path(str(gold / f"{CELLS_TABLE}.parquet")),
        },
    )
    out = reports / SOLIDS_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="solids_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


_COMPOSITE_DEPS = ["intervals_merged", "drillhole_traces", "grade_caps"]


@dg.multi_asset(
    specs=[
        *(
            dg.AssetSpec(
                name,
                deps=_COMPOSITE_DEPS,
                group_name="gold",
                description="Compósitos de largo regular por dominio de estimación (3.3).",
            )
            for name in COMPOSITE_TABLES
        ),
        dg.AssetSpec(
            COMPOSITE_STATS_TABLE,
            deps=_COMPOSITE_DEPS,
            group_name="gold",
            description="Estadística por soporte (muestras y cada largo), dominio y ley (3.3).",
        ),
        dg.AssetSpec(
            COMPOSITE_BALANCE_TABLE,
            deps=_COMPOSITE_DEPS,
            group_name="gold",
            description="Balance de metal de muestras y compósitos (3.3).",
        ),
        dg.AssetSpec(
            "composites_report",
            deps=_COMPOSITE_DEPS,
            group_name="reports",
            description="Reporte de compósitos (reports/compositos.md).",
        ),
    ],
    check_specs=[
        # Sobre el compósito principal, que es la entrada de la Fase 4: si no conserva el metal,
        # `write_composites` falla antes de escribir y este check bloquea lo que venga después.
        dg.AssetCheckSpec("conserva_metal", asset=COMPOSITE_DEFAULT_TABLE, blocking=True),
    ],
)
def composites(paths: ProjectPaths) -> Iterator[dg.MaterializeResult | dg.AssetCheckResult]:
    """Compósitos por dominio, su estadística y el balance de metal (tarea 3.3)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    config = load_composites_config(paths.root_path() / "configs" / "composites.yaml")
    result = write_composites(paths.root_path())
    names = {config.table_name(length): table for length, table in result.tables.items()}
    if set(names) != set(COMPOSITE_TABLES):
        raise ValueError(
            f"los largos de configs/composites.yaml cambiaron ({sorted(names)}); recarga las "
            "definiciones de Dagster"
        )
    for name in COMPOSITE_TABLES:
        table = names[name]
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(table),
                "estimables": int(table["estimable"].sum()),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    for name, frame in (
        (COMPOSITE_STATS_TABLE, result.stats),
        (COMPOSITE_BALANCE_TABLE, result.balance),
    ):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    worst = check_metal(result)
    yield dg.AssetCheckResult(
        asset_key=COMPOSITE_DEFAULT_TABLE,
        check_name="conserva_metal",
        passed=worst <= MAX_RELATIVE_ERROR,
        metadata={
            "error_relativo_maximo": dg.MetadataValue.float(worst),
            "metal_fuera_por_falta_de_litologia": dg.MetadataValue.float(
                result.excluded.get("au_ppb", 0.0)
            ),
        },
    )
    out = reports / COMPOSITES_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="composites_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


@dg.multi_asset(
    specs=[
        *(
            dg.AssetSpec(
                name,
                deps=[COMPOSITE_DEFAULT_TABLE],
                group_name="gold",
                description="Variografía por dominio sobre los compósitos principales (4.1).",
            )
            for name in VARIOGRAM_TABLES
        ),
        dg.AssetSpec(
            "variography_report",
            deps=[COMPOSITE_DEFAULT_TABLE],
            group_name="reports",
            description="Reporte de variografía (reports/variografia.md).",
        ),
    ]
)
def variography(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Variogramas experimentales, mapas y modelos por dominio (tarea 4.1)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    results = write_variography(paths.root_path())
    min_pairs = paths.variography().min_pairs
    for name, frame in zip(VARIOGRAM_TABLES, variography_tables(results, min_pairs), strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    out = reports / VARIOGRAPHY_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="variography_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


@dg.multi_asset(
    specs=[
        dg.AssetSpec(
            name,
            deps=[COMPOSITE_DEFAULT_TABLE, "variogram_models"],
            group_name="gold",
            description="Variografía por azimut y en planos verticales, para la web (9.3).",
        )
        for name in VARIOGRAPHY_VIEW_TABLES
    ]
)
def variography_views(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Variogramas por azimut y mapas verticales (tarea 9.3)."""
    gold = paths.layer("gold")
    found = write_views(paths.root_path())
    for name, frame in zip(VARIOGRAPHY_VIEW_TABLES, found, strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )


_KRIGING_DEPS = [COMPOSITE_DEFAULT_TABLE, "variogram_models", CELLS_TABLE]


@dg.multi_asset(
    specs=[
        dg.AssetSpec(
            BLOCK_TABLE,
            deps=_KRIGING_DEPS,
            group_name="gold",
            description="Modelo de bloques: kriging ordinario y simple por dominio (4.2).",
        ),
        dg.AssetSpec(
            SUMMARY_TABLE,
            deps=_KRIGING_DEPS,
            group_name="gold",
            description="Resumen del modelo de bloques por dominio (4.2).",
        ),
        dg.AssetSpec(
            "kriging_report",
            deps=_KRIGING_DEPS,
            group_name="reports",
            description="Reporte de la estimación (reports/estimacion.md).",
        ),
    ]
)
def block_model(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Grilla de bloques y estimación por OK y SK (tarea 4.2)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    blocks, summary = write_kriging(paths.root_path())
    yield dg.MaterializeResult(
        asset_key=BLOCK_TABLE,
        metadata={
            "filas": len(blocks),
            "estimados": int(summary["estimated_blocks"].sum()),
            "ruta": dg.MetadataValue.path(str(gold / f"{BLOCK_TABLE}.parquet")),
        },
    )
    yield dg.MaterializeResult(
        asset_key=SUMMARY_TABLE,
        metadata={
            "filas": len(summary),
            "ruta": dg.MetadataValue.path(str(gold / f"{SUMMARY_TABLE}.parquet")),
        },
    )
    out = reports / KRIGING_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="kriging_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


_VALIDATION_DEPS = [BLOCK_TABLE, SUMMARY_TABLE, COMPOSITE_DEFAULT_TABLE, "variogram_models"]


@dg.multi_asset(
    specs=[
        *(
            dg.AssetSpec(
                name,
                deps=_VALIDATION_DEPS,
                group_name="gold",
                description="Validación del modelo de bloques (4.3).",
            )
            for name in VALIDATION_TABLES
        ),
        dg.AssetSpec(
            "validation_report",
            deps=_VALIDATION_DEPS,
            group_name="reports",
            description="Reporte de validación del modelo (reports/validation.md).",
        ),
    ]
)
def model_validation(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Global, NN check, swaths, validación cruzada por sondaje y plataforma y QKNA (4.3)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    result = write_validation(paths.root_path())
    frames = (
        result.global_check,
        result.swaths,
        result.crossval,
        result.crossval_summary,
        result.qkna,
    )
    for name, frame in zip(VALIDATION_TABLES, frames, strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    out = reports / VALIDATION_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="validation_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


_IK_DEPS = [BLOCK_TABLE, COMPOSITE_DEFAULT_TABLE, "variogram_models"]


@dg.multi_asset(
    specs=[
        *(
            dg.AssetSpec(
                name,
                deps=_IK_DEPS,
                group_name="gold",
                description="Kriging de indicadores de la mediana (4.4).",
            )
            for name in IK_TABLES
        ),
        dg.AssetSpec(
            "ik_report",
            deps=_IK_DEPS,
            group_name="reports",
            description="Reporte del kriging de indicadores (reports/ik.md).",
        ),
    ]
)
def indicator_kriging(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Cortes, variograma del indicador de la mediana, IK de bloque y E-type (tarea 4.4)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    result = write_ik(paths.root_path())
    frames = (result.cutoffs, result.variograms, result.blocks, result.summary)
    for name, frame in zip(IK_TABLES, frames, strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    out = reports / IK_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="ik_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


_SGS_DEPS = [BLOCK_TABLE, COMPOSITE_DEFAULT_TABLE, "variogram_models"]


@dg.multi_asset(
    specs=[
        dg.AssetSpec(
            "block_model_sgs",
            deps=_SGS_DEPS,
            group_name="gold",
            description="Realizaciones SGS por bloque en Zarr (5.1, ADR-028).",
        ),
        *(
            dg.AssetSpec(
                name,
                deps=_SGS_DEPS,
                group_name="gold",
                description="Resúmenes de la simulación gaussiana secuencial (5.1).",
            )
            for name in SGS_TABLES
        ),
        dg.AssetSpec(
            "sgs_report",
            deps=_SGS_DEPS,
            group_name="reports",
            description="Reporte de la simulación (reports/sgs.md).",
        ),
    ]
)
def sequential_simulation(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Normal scores, SGS multi-realización por dominio y estadísticos por bloque (tarea 5.1)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    result = write_sgs(paths.root_path())
    yield dg.MaterializeResult(
        asset_key="block_model_sgs",
        metadata={
            "realizaciones": int(result.values.shape[1]),
            "ruta": dg.MetadataValue.path(str(gold / SGS_ZARR_NAME)),
        },
    )
    frames = (result.block_stats, result.realizations, result.summary)
    for name, frame in zip(SGS_TABLES, frames, strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    out = reports / SGS_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="sgs_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


_SGS_VALIDATION_DEPS = [*_SGS_DEPS, "variogram_experimental"]


@dg.multi_asset(
    specs=[
        *(
            dg.AssetSpec(
                name,
                deps=_SGS_VALIDATION_DEPS,
                group_name="gold",
                description="Validación de las realizaciones SGS (5.2).",
            )
            for name in SGS_VALIDATION_TABLES
        ),
        dg.AssetSpec(
            "sgs_validation_report",
            deps=_SGS_VALIDATION_DEPS,
            group_name="reports",
            description="Reporte de la validación de la SGS (reports/sgs_validation.md).",
        ),
    ]
)
def simulation_validation(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Reproducción de histograma y variograma de la SGS a soporte de nodo (tarea 5.2)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    result = write_sgs_validation(paths.root_path())
    frames = (result.histogram, result.variogram, result.summary)
    for name, frame in zip(SGS_VALIDATION_TABLES, frames, strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    out = reports / SGS_VALIDATION_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="sgs_validation_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


_RESOURCES_DEPS = [
    BLOCK_TABLE,
    COMPOSITE_DEFAULT_TABLE,
    "block_model_sgs",
    "viewer_collars",
    "intervals_merged",
]


@dg.multi_asset(
    specs=[
        *(
            dg.AssetSpec(
                name,
                deps=_RESOURCES_DEPS,
                group_name="gold",
                description="Clasificación y curvas tonelaje-ley con bandas (5.3).",
            )
            for name in RESOURCES_TABLES
        ),
        dg.AssetSpec(
            "resources_report",
            deps=_RESOURCES_DEPS,
            group_name="reports",
            description="Reporte de recursos (reports/recursos.md).",
        ),
    ]
)
def mineral_resources(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Densidad, categoría y toneladas / ley / onzas por realización (tarea 5.3)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    result = write_resources(paths.root_path())
    frames = (result.blocks, result.curves, result.summary, result.probability)
    for name, frame in zip(RESOURCES_TABLES, frames, strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    out = reports / RESOURCES_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="resources_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


_GEOMET_DEPS = [BLOCK_TABLE, COMPOSITE_DEFAULT_TABLE, "block_model_sgs", CLASS_TABLE]


@dg.multi_asset(
    specs=[
        *(
            dg.AssetSpec(
                name,
                deps=_GEOMET_DEPS,
                group_name="gold",
                description="As por bloque, recuperación de Au y penalidad (6.1).",
            )
            for name in GEOMET_TABLES
        ),
        dg.AssetSpec(
            "geomet_report",
            deps=_GEOMET_DEPS,
            group_name="reports",
            description="Reporte de geometalurgia (reports/geometalurgia.md).",
        ),
    ]
)
def geometallurgy(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Kriging del As, recuperación paramétrica, onzas recuperables y penalidad (tarea 6.1)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    result = write_geomet(paths.root_path())
    frames = geomet_frames(result)
    for name, frame in zip(GEOMET_TABLES, frames, strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    out = reports / GEOMET_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="geomet_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


_PIT_DEPS = [
    BLOCK_TABLE,
    "block_model_sgs",
    CLASS_TABLE,
    "block_geomet",
    "viewer_collars",
    "intervals_merged",
]


@dg.multi_asset(
    specs=[
        *(
            dg.AssetSpec(
                name,
                deps=_PIT_DEPS,
                group_name="gold",
                description="Valor de bloque y rajo óptimo por pseudoflow (6.2).",
            )
            for name in PIT_TABLES
        ),
        dg.AssetSpec(
            "pit_report",
            deps=_PIT_DEPS,
            group_name="reports",
            description="Reporte del rajo óptimo (reports/rajo.md).",
        ),
    ]
)
def open_pit(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Valor de bloque, rajo óptimo por escenario y sensibilidad (tarea 6.2)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    result = write_pits(paths.root_path())
    for name, frame in zip(PIT_TABLES, pit_frames(result), strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    out = reports / PIT_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="pit_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


# El plan arma sus propios rajos: usa las mismas entradas que la 6.2, no sus tablas.
_PLAN_DEPS = [*_PIT_DEPS, PRICES_TABLE]


@dg.multi_asset(
    specs=[
        *(
            dg.AssetSpec(
                name,
                deps=_PLAN_DEPS,
                group_name="gold",
                description="Rajos anidados, plan minero y VAN (6.3).",
            )
            for name in PLAN_TABLES
        ),
        dg.AssetSpec(
            "plan_report",
            deps=_PLAN_DEPS,
            group_name="reports",
            description="Reporte del plan minero (reports/plan_minero.md).",
        ),
    ]
)
def mine_planning(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Rajos anidados, plan de mayor VAN y su riesgo por ley y precio (tarea 6.3)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    result = write_plans(paths.root_path())
    for name, frame in zip(PLAN_TABLES, plan_frames(result), strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    out = reports / PLAN_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="plan_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


_ML_DEPS = [COMPOSITE_DEFAULT_TABLE, "intervals_merged", "variogram_models"]


@dg.multi_asset(
    specs=[
        *(
            dg.AssetSpec(
                name,
                deps=_ML_DEPS,
                group_name="gold",
                description="Casos de machine learning con validación espacial (7.1).",
            )
            for name in ML_TABLES
        ),
        dg.AssetSpec(
            "ml_report",
            deps=_ML_DEPS,
            group_name="reports",
            description="Reporte de machine learning (reports/ml.md).",
        ),
        dg.AssetSpec(
            "ml_grade_model",
            deps=_ML_DEPS,
            group_name="ml",
            skippable=True,
            description="Modelo de ley en el registro de MLflow (7.2). Solo se materializa si "
            "existe `MLFLOW_TRACKING_URI`.",
        ),
    ]
)
def machine_learning(
    context: dg.AssetExecutionContext, paths: ProjectPaths
) -> Iterator[dg.MaterializeResult]:
    """Ley de Au, dominio y ensayos anómalos con validación cruzada espacial (tarea 7.1)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    inputs = read_inputs(paths.root_path())
    result = write_result(paths.root_path(), inputs)
    for name, frame in zip(ML_TABLES, ml_frames(result), strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    out = reports / ML_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="ml_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )
    uri = os.environ.get("MLFLOW_TRACKING_URI")
    if not uri:
        return
    # Se importa aquí: cargar MLflow tarda segundos y solo hace falta al registrar.
    from mlflow.exceptions import MlflowException

    from minetwin.ml.tracking import check_server, track_run

    try:
        check_server(uri)
        run = track_run(inputs, result, uri)
    except (ConnectionError, MlflowException) as exc:
        # Las tablas ya están: que MLflow falle no invalida el cálculo.
        context.log.warning(f"la corrida no quedó registrada en MLflow: {exc}")
        return
    if run.version is not None:
        yield dg.MaterializeResult(
            asset_key="ml_grade_model",
            metadata={
                "version": run.version,
                "la_sirve_la_api": run.champion,
                "corrida": run.run_id,
            },
        )


@dg.asset(group_name="external")
def plant_files(paths: ProjectPaths, http: HttpClient) -> dg.MaterializeResult:
    """Registro público de la planta en `data/external/` (usa la red; tarea 10.1, ADR-041)."""
    source = paths.plant().source
    entry = download_sources([source], paths.layer("external"), http.get)[source.name]
    return dg.MaterializeResult(metadata={"sha256": entry["sha256"], "bajado": entry["downloaded"]})


@dg.multi_asset(
    specs=[
        *(
            dg.AssetSpec(
                name,
                deps=["plant_files"],
                group_name="gold",
                description="Sensor virtual de sílice, planta pública de hierro (10.1).",
            )
            for name in PLANT_TABLES
        ),
        dg.AssetSpec(
            "plant_report",
            deps=["plant_files"],
            group_name="reports",
            description="Reporte de la planta (reports/planta.md).",
        ),
    ]
)
def flotation_plant(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Validación temporal del sensor virtual y cambio del proceso (sin red; tarea 10.1)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    result = write_plant(paths.root_path())
    for name, frame in zip(PLANT_TABLES, plant_frames(result), strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    out = reports / PLANT_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="plant_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


@dg.asset(group_name="external")
def grinding_files(paths: ProjectPaths, http: HttpClient) -> dg.MaterializeResult:
    """Registro público de la planta de oro en `data/external/` (usa la red; 10.2, ADR-053)."""
    source = paths.grinding().source
    entry = download_sources([source], paths.layer("external"), http.get)[source.name]
    return dg.MaterializeResult(metadata={"sha256": entry["sha256"], "bajado": entry["downloaded"]})


@dg.multi_asset(
    specs=[
        *(
            dg.AssetSpec(
                name,
                deps=["grinding_files"],
                group_name="gold",
                description="Molienda y recuperación, planta pública de oro (10.2).",
            )
            for name in GRINDING_TABLES
        ),
        dg.AssetSpec(
            "grinding_report",
            deps=["grinding_files"],
            group_name="reports",
            description="Reporte de la molienda (reports/molienda.md).",
        ),
    ]
)
def gold_plant_grinding(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Efecto del tamaño en la recuperación y costo de moler más fino (sin red; tarea 10.3)."""
    gold, reports = paths.layer("gold"), paths.layer("reports")
    result = write_grinding(paths.root_path())
    for name, frame in zip(GRINDING_TABLES, grinding_frames(result), strict=True):
        yield dg.MaterializeResult(
            asset_key=name,
            metadata={
                "filas": len(frame),
                "ruta": dg.MetadataValue.path(str(gold / f"{name}.parquet")),
            },
        )
    out = reports / GRINDING_REPORT_NAME
    yield dg.MaterializeResult(
        asset_key="grinding_report",
        metadata={
            "ruta": dg.MetadataValue.path(str(out)),
            "reporte": dg.MetadataValue.md(out.read_text(encoding="utf-8")),
        },
    )


# Lo que copia la carga: las tablas de la API y las de cada página de la web.
SERVED_TABLES: tuple[str, ...] = tuple(
    sorted(
        {"silver_collar" if name == "collar" else name for name in sources(_DEFINITIONS_ROOT)}
        | {SEGMENTS_TABLE, COLLARS_TABLE, SOLIDS_TABLE}
        | {*DOMAIN_TABLES, *VARIOGRAM_TABLES, *VARIOGRAPHY_VIEW_TABLES}
        | {*VALIDATION_TABLES, *IK_TABLES, *SGS_TABLES}
        | {*SGS_VALIDATION_TABLES, *RESOURCES_TABLES, *GEOMET_TABLES, *PIT_TABLES}
        | {*PLAN_TABLES, *PRICE_TABLES, *ML_TABLES, *PLANT_TABLES, *GRINDING_TABLES}
    )
)


@dg.asset(
    deps=SERVED_TABLES,
    group_name="serving",
    output_required=False,
    description="Gold en PostgreSQL + PostGIS, de donde leen la API y la web (8.1 y 8.2). Solo "
    "se materializa si existe `MINETWIN_DATABASE_URL` o `POSTGRES_HOST`.",
)
def serving_database(paths: ProjectPaths) -> Iterator[dg.MaterializeResult]:
    """Reemplaza el esquema `serving` en una transacción (tareas 8.1 y 8.2, ADR-036 y 037)."""
    url = database_url()
    if url is None:
        return
    engine = connect_engine(url)
    try:
        loaded = load_project(engine, paths.root_path())
    finally:
        engine.dispose()
    yield dg.MaterializeResult(
        metadata={
            "carga": loaded.load_id,
            "web_sin_calcular": ", ".join(loaded.missing) or "(nada)",
            **loaded.counts,
        }
    )


phase1_assets: list[dg.AssetsDefinition] = [
    raw_files,
    bronze,
    silver,
    silver_duckdb,
    data_quality_report,
    drillhole_traces,
    intervals_merged,
    eda,
    public_contrast,
    price_files,
    metal_prices,
    viewer_data,
    domain_validation,
    domain_solids,
    composites,
    variography,
    variography_views,
    block_model,
    model_validation,
    indicator_kriging,
    sequential_simulation,
    simulation_validation,
    mineral_resources,
    geometallurgy,
    open_pit,
    mine_planning,
    machine_learning,
    plant_files,
    flotation_plant,
    grinding_files,
    gold_plant_grinding,
    serving_database,
]
