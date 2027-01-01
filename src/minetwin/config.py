"""Carga de configuración: `configs/*.yaml` → modelos Pydantic inmutables y validados.

Todo parámetro que no se deriva de datos reales vive en `configs/*.yaml` y se marca
`[SUPUESTO: justificación]` en un comentario del propio YAML (CLAUDE.md).
"""

import re
from datetime import datetime
from itertools import pairwise
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    field_validator,
    model_validator,
)

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
LogFormat = Literal["console", "json"]
_SNAKE_CASE = re.compile(r"[a-z][a-z0-9_]*")
DataLayer = Literal[
    "raw",
    "bronze",
    "silver",
    "gold",
    "models",
    "quarantine",
    "public",
    "reports",
    "raw_manifest",
    "external",
]


class _FrozenModel(BaseModel):
    """Base común: inmutable y sin claves desconocidas (un typo en el YAML es un error)."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class PathsConfig(_FrozenModel):
    """Rutas de las capas de datos, relativas a la raíz del repositorio (PLAN §4).

    `raw_manifest` es el JSON con los SHA-256 de `raw` (PLAN §3.4, `minetwin.io.manifest`).
    `external` guarda las fuentes públicas descargadas (`minetwin.io.external`, ADR-025).
    """

    raw: Path
    bronze: Path
    silver: Path
    gold: Path
    models: Path
    quarantine: Path
    public: Path
    reports: Path
    raw_manifest: Path
    external: Path = Path("data/external")

    @field_validator("*")
    @classmethod
    def _must_be_relative(cls, value: Path) -> Path:
        if value.is_absolute() or value.as_posix().startswith("/"):
            msg = f"la ruta debe ser relativa a la raíz del repo, no absoluta: {value}"
            raise ValueError(msg)
        return value

    def resolve(self, layer: DataLayer, root: Path) -> Path:
        """Ruta absoluta de una capa de datos.

        Args:
            layer: nombre de la capa (`raw`, `bronze`, `silver`, …) o `raw_manifest`.
            root: raíz del repositorio (ruta absoluta o relativa al directorio actual).

        Returns:
            `root / <ruta relativa de la capa>`.
        """
        relative: Path = getattr(self, layer)
        return root / relative


class LoggingConfig(_FrozenModel):
    """Parámetros del logging estructurado (PLAN §9.5)."""

    level: LogLevel = "INFO"
    format: LogFormat = "console"


class ProjectConfig(_FrozenModel):
    """Parámetros globales del proyecto (`configs/project.yaml`).

    Attributes:
        name: nombre del proyecto.
        seed: semilla global (entero ≥ 0, adimensional); las demás se derivan de ella
            con `minetwin.utils.seeds.derive_seed`.
        crs: código EPSG o descripción del sistema de referencia; `None` mientras no se
            confirme (las coordenadas se tratan como grilla local en metros).
        paths: rutas de las capas de datos.
        logging: configuración del logging.
    """

    name: str = Field(min_length=1)
    seed: int = Field(ge=0)
    crs: str | None
    paths: PathsConfig
    logging: LoggingConfig

    @classmethod
    def from_yaml(cls, path: Path) -> Self:
        """Lee y valida un YAML.

        Args:
            path: ruta al archivo YAML.

        Returns:
            Configuración validada.

        Raises:
            FileNotFoundError: si el archivo no existe.
            ValueError: si el YAML no es un mapeo en su nivel superior.
            pydantic.ValidationError: si el contenido no cumple el esquema.
        """
        return cls.model_validate(_read_yaml_mapping(path))


class IngestConfig(_FrozenModel):
    """Parámetros de la ingesta raw → bronze (`configs/ingest.yaml`, tarea 1.2).

    Attributes:
        missing_sentinels: valores numéricos que significan "sin dato" en los CSV crudos
            (adimensionales; se comparan por valor, así `-99`, `-99.0` y `-9.9e1` coinciden).
        tables: nombre de la tabla bronze (snake_case) → ruta del CSV relativa a `data/00_raw/`.
    """

    missing_sentinels: tuple[float, ...]
    tables: dict[str, str] = Field(min_length=1)

    @field_validator("tables")
    @classmethod
    def _tables_must_be_valid(cls, value: dict[str, str]) -> dict[str, str]:
        for name, file in value.items():
            if not _SNAKE_CASE.fullmatch(name):
                msg = f"nombre de tabla no snake_case: {name!r}"
                raise ValueError(msg)
            parts = PurePosixPath(file).parts
            if "\\" in file or file.startswith("/") or ":" in file or ".." in parts:
                msg = f"ruta de archivo inválida (debe ser relativa a 00_raw): {file!r}"
                raise ValueError(msg)
        files = list(value.values())
        duplicated = sorted({f for f in files if files.count(f) > 1})
        if duplicated:
            msg = f"archivo asignado a más de una tabla: {', '.join(duplicated)}"
            raise ValueError(msg)
        return value


class CoordinateMapping(_FrozenModel):
    """Columnas de bronze `collar` que se usan como coordenadas (auditoría Q13).

    Attributes:
        x: columna para X (Este, m).
        y: columna para Y (Norte, m).
        z: columna para Z (elevación, msnm).
    """

    x: str = Field(min_length=1)
    y: str = Field(min_length=1)
    z: str = Field(min_length=1)

    @model_validator(mode="after")
    def _columns_must_differ(self) -> Self:
        if len({self.x, self.y, self.z}) != 3:
            msg = f"x, y, z deben ser columnas distintas: {self.x}, {self.y}, {self.z}"
            raise ValueError(msg)
        return self


class SuspectCollarConfig(_FrozenModel):
    """Detección de coordenadas artificiales (auditoría Q12).

    Attributes:
        min_points: mínimo de collars consecutivos con separación constante (≥ 3).
        tolerance_m: tolerancia por componente al comparar separaciones (m).
        exclude_from_estimation: si `True`, los sondajes marcados no entran a nada que dependa de
            la posición (`for_estimation = False` en gold `intervals_merged`).
    """

    min_points: int = Field(ge=3)
    tolerance_m: float = Field(ge=0)
    exclude_from_estimation: bool


class DescriptionOverride(_FrozenModel):
    """Litología cuya descripción manda aunque `rock_type` la contradiga (excepción a Q14).

    Attributes:
        hole_id: sondaje.
        depth_from: profundidad de inicio del intervalo (m).
    """

    hole_id: str
    depth_from: float = Field(ge=0)


class SilverConfig(_FrozenModel):
    """Parámetros de bronze → silver (`configs/silver.yaml`, tarea 1.3).

    Attributes:
        coordinates: columnas de collar para X, Y, Z (Q13).
        au_detection_limit_ppb: límite de detección de Au (ppb); valores ≤ DL son censurados (Q4).
        interval_tolerance_m: tolerancia para traslapes y gaps entre intervalos (m).
        length_tolerance_m: tolerancia entre `Length` y `depth_to − depth_from` (m).
        suspect_collars: detección de coordenadas artificiales (Q12).
        domain_mapping_csv: ruta, relativa a la raíz del repo, del mapeo litología → dominio
            (Q10, Q14; `minetwin.geology.domains`).
        positive_dip_is_down: si `True`, un dip positivo se interpreta como hacia abajo y se
            guarda negativo (Q11); `upward` registra que venía positivo.
        duplicate_samples_seed: semilla para conservar al azar una muestra de cada grupo con el
            mismo intervalo (Q6); `None` = todas a cuarentena.
        description_overrides: intervalos de litología donde la descripción manda sobre
            `rock_type` (se exceptúan de Q14).
    """

    coordinates: CoordinateMapping
    au_detection_limit_ppb: float = Field(gt=0)
    interval_tolerance_m: float = Field(ge=0)
    length_tolerance_m: float = Field(ge=0)
    suspect_collars: SuspectCollarConfig
    domain_mapping_csv: Path
    positive_dip_is_down: bool
    duplicate_samples_seed: int | None
    description_overrides: tuple[DescriptionOverride, ...] = ()

    @field_validator("domain_mapping_csv")
    @classmethod
    def _mapping_must_be_relative(cls, value: Path) -> Path:
        if value.is_absolute() or value.as_posix().startswith("/"):
            msg = f"la ruta debe ser relativa a la raíz del repo, no absoluta: {value}"
            raise ValueError(msg)
        return value

    def domain_mapping_path(self, root: Path) -> Path:
        """Ruta del mapeo litología → dominio.

        Args:
            root: raíz del repositorio.

        Returns:
            `root / domain_mapping_csv`.
        """
        return root / self.domain_mapping_csv


_GRADE_COLUMN = re.compile(r"[a-z]{1,2}_(ppb|ppm|pct|gpt)")


class CensoredConfig(_FrozenModel):
    """Tratamiento de leyes bajo el límite de detección (PLAN M3).

    Attributes:
        factor: fracción del DL que se imputa (0.5 = DL/2).
        sensitivity_factors: factores para el análisis de sensibilidad; debe incluir `factor`.
    """

    factor: float = Field(ge=0, le=1)
    sensitivity_factors: tuple[float, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _factor_in_sensitivity(self) -> Self:
        if any(not 0 <= f <= 1 for f in self.sensitivity_factors):
            raise ValueError("los factores de sensibilidad deben estar en [0, 1]")
        if len(set(self.sensitivity_factors)) != len(self.sensitivity_factors):
            raise ValueError("sensitivity_factors no debe repetir valores")
        if self.factor not in self.sensitivity_factors:
            raise ValueError("sensitivity_factors debe incluir factor")
        return self


class DeclusteringConfig(_FrozenModel):
    """Desagrupamiento por celdas (`minetwin.geostats.declustering`).

    Attributes:
        cell_sizes_m: lados de celda a probar en X e Y (m).
        n_offsets: orígenes desplazados por tamaño.
        anisotropy_z: razón alto/lado de la celda (adimensional).
    """

    cell_sizes_m: tuple[float, ...] = Field(min_length=1)
    n_offsets: int = Field(ge=1)
    anisotropy_z: float = Field(gt=0)

    @field_validator("cell_sizes_m")
    @classmethod
    def _positive_sizes(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        if any(size <= 0 for size in value):
            raise ValueError("los tamaños de celda deben ser positivos")
        return value


class CappingConfig(_FrozenModel):
    """Percentil ponderado del tope por dominio (`minetwin.geostats.capping`).

    Attributes:
        default_percentile: percentil del tope si el dominio no tiene uno propio (%).
        percentile_by_domain: dominio → percentil (%).
    """

    default_percentile: float = Field(gt=0, lt=100)
    percentile_by_domain: dict[str, float] = Field(default_factory=dict)

    @field_validator("percentile_by_domain")
    @classmethod
    def _valid_percentiles(cls, value: dict[str, float]) -> dict[str, float]:
        if any(not 0 < p < 100 for p in value.values()):
            raise ValueError("los percentiles deben estar en (0, 100)")
        return value

    def percentile_for(self, domain: str) -> float:
        """Percentil del tope para un dominio (%)."""
        return self.percentile_by_domain.get(domain, self.default_percentile)


class EdaConfig(_FrozenModel):
    """Parámetros de la EDA (`configs/eda.yaml`, tarea 2.4).

    Attributes:
        elements: columnas de ley a analizar (nombre con unidad, p. ej. `au_ppb`).
        censored: tratamiento de censurados (solo Au tiene marca `au_below_dl`).
        declustering: desagrupamiento por celdas.
        capping: percentiles de tope.
        min_samples: mínimo de muestras para desagrupar y topar un dominio.
        upper_limit_ppm: límite superior de reporte del laboratorio (ppm); los valores iguales o
            mayores vienen capeados y se cuentan en el reporte.
    """

    elements: tuple[str, ...] = Field(min_length=1)
    censored: CensoredConfig
    declustering: DeclusteringConfig
    capping: CappingConfig
    min_samples: int = Field(ge=20)
    upper_limit_ppm: float = Field(gt=0)

    @field_validator("elements")
    @classmethod
    def _grade_columns(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        bad = [e for e in value if not _GRADE_COLUMN.fullmatch(e)]
        if bad:
            raise ValueError(f"columnas de ley inválidas (se espera p. ej. au_ppb): {bad}")
        return value


class ExternalSource(_FrozenModel):
    """Fuente pública descargable (`configs/contrast.yaml`, tarea 2.5).

    Attributes:
        name: identificador en snake_case (clave del registro `external_manifest.json`).
        url: URL de descarga (https).
        filename: nombre del archivo en `data/external/` (sin directorios).
        citation: cita bibliográfica para el reporte.
    """

    name: str
    url: str = Field(pattern=r"^https://")
    filename: str = Field(pattern=r"^[A-Za-z0-9._-]+$")
    citation: str = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def _snake_case(cls, value: str) -> str:
        if not _SNAKE_CASE.fullmatch(value):
            raise ValueError(f"nombre de fuente inválido (snake_case): {value}")
        return value


class ContrastConfig(_FrozenModel):
    """Parámetros del contraste con datos públicos (`configs/contrast.yaml`, tarea 2.5).

    Attributes:
        sources: fuentes externas a descargar.
        cutoff_gpt: ley de corte de la ley "tipo depósito" (g/t Au).
        cutoff_sensitivity_gpt: cortes de la sensibilidad (g/t Au); incluye `cutoff_gpt`.
        au_skarn_csv: tabla Au-skarn del USGS Bulletin 1930 transcrita a mano (relativa a la raíz).
    """

    sources: tuple[ExternalSource, ...] = Field(min_length=1)
    cutoff_gpt: float = Field(gt=0)
    cutoff_sensitivity_gpt: tuple[float, ...] = Field(min_length=1)
    au_skarn_csv: Path

    @field_validator("au_skarn_csv")
    @classmethod
    def _relative_csv(cls, value: Path) -> Path:
        if value.is_absolute() or value.as_posix().startswith("/"):
            raise ValueError(f"la ruta debe ser relativa a la raíz del repo: {value}")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        names = [s.name for s in self.sources]
        if len(set(names)) != len(names):
            raise ValueError(f"nombres de fuente repetidos: {names}")
        if self.cutoff_gpt not in self.cutoff_sensitivity_gpt:
            raise ValueError("cutoff_gpt debe estar en cutoff_sensitivity_gpt")
        if any(c <= 0 for c in self.cutoff_sensitivity_gpt):
            raise ValueError("los cortes deben ser positivos")
        return self


_DOMAIN_CODE = re.compile(r"[A-Z][A-Z0-9]*")


class ContactConfig(_FrozenModel):
    """Parámetros del análisis de contactos entre dominios (tarea 3.1).

    Attributes:
        bin_m: ancho de las clases de distancia al contacto (m).
        max_distance_m: distancia máxima analizada a cada lado (m).
        near_m: franja "cerca del contacto" a cada lado (m); múltiplo de `bin_m`.
        hard_ratio: fracción del contraste lejano que debe conservarse cerca del contacto para
            llamarlo duro (adimensional, 0–1).
        min_contrast: contraste lejano mínimo (razón de medias) para que el borde importe.
        min_contacts: contactos mínimos de un par para clasificarlo.
        min_metres: metros mínimos por lado (cerca y lejos) para clasificar (m).
    """

    bin_m: float = Field(gt=0)
    max_distance_m: float = Field(gt=0)
    near_m: float = Field(gt=0)
    hard_ratio: float = Field(gt=0, le=1)
    min_contrast: float = Field(ge=1)
    min_contacts: int = Field(ge=1)
    min_metres: float = Field(ge=0)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.near_m >= self.max_distance_m:
            raise ValueError("near_m debe ser menor que max_distance_m")
        for name in ("near_m", "max_distance_m"):
            ratio = getattr(self, name) / self.bin_m
            if abs(ratio - round(ratio)) > 1e-9:
                raise ValueError(f"{name} debe ser múltiplo de bin_m")
        return self


class DomainsConfig(_FrozenModel):
    """Dominios de estimación y análisis de contactos (`configs/domains.yaml`, tarea 3.1).

    Attributes:
        estimation_domains: código del dominio de estimación → dominios litológicos que agrupa.
        contacts: parámetros del análisis de contactos.
    """

    estimation_domains: dict[str, tuple[str, ...]] = Field(min_length=1)
    contacts: ContactConfig

    @field_validator("estimation_domains")
    @classmethod
    def _valid_groups(cls, value: dict[str, tuple[str, ...]]) -> dict[str, tuple[str, ...]]:
        seen: set[str] = set()
        for code, members in value.items():
            if not _DOMAIN_CODE.fullmatch(code):
                raise ValueError(f"código de dominio de estimación inválido (mayúsculas): {code}")
            if not members:
                raise ValueError(f"el dominio de estimación {code} no agrupa ninguna litología")
            if len(set(members)) != len(members):
                raise ValueError(f"litologías repetidas en el dominio de estimación {code}")
            repeated = seen & set(members)
            if repeated:
                raise ValueError(f"litologías en más de un dominio de estimación: {repeated}")
            seen |= set(members)
        return value

    def estimation_domain_of(self) -> dict[str, str]:
        """Dominio litológico → código del dominio de estimación."""
        return {lith: code for code, members in self.estimation_domains.items() for lith in members}


class SolidsConfig(_FrozenModel):
    """Modelamiento implícito de sólidos de dominio (`configs/solids.yaml`, tarea 3.2).

    Attributes:
        cell_m: lado de la celda cúbica de la grilla de interpolación (m).
        cap_m: truncamiento de la distancia con signo a lo largo del sondaje (m).
        mask_m: distancia máxima de una celda a la muestra más cercana para modelarla (m);
            al menos `cell_m`.
        kernel: núcleo RBF sin escala (`linear`, `thin_plate_spline` o `cubic`).
        neighbors: muestras vecinas que usa la RBF en cada punto (≥ 4).
        smoothing: suavizado de la RBF (≥ 0; 0 = interpola exacto). Se suma a la diagonal de la
            matriz del núcleo; con `linear` está en m, como la distancia.
        folds: grupos de plataformas de la validación cruzada (≥ 2).
        pad_m: distancia máxima entre collares de una misma plataforma (m); los sondajes de una
            plataforma van juntos en la validación.
        mesh_smoothing: iteraciones del suavizado de Taubin de las mallas (0 = sin suavizar).
    """

    cell_m: float = Field(gt=0)
    cap_m: float = Field(gt=0)
    mask_m: float = Field(gt=0)
    kernel: Literal["linear", "thin_plate_spline", "cubic"]
    neighbors: int = Field(ge=4)
    smoothing: float = Field(ge=0)
    folds: int = Field(ge=2)
    pad_m: float = Field(ge=0)
    mesh_smoothing: int = Field(ge=0)

    @model_validator(mode="after")
    def _mask_covers_a_cell(self) -> Self:
        if self.mask_m < self.cell_m:
            raise ValueError("mask_m debe ser al menos cell_m")
        return self


class CompositesConfig(_FrozenModel):
    """Compósitos por dominio de estimación (`configs/composites.yaml`, tarea 3.3).

    Attributes:
        lengths_m: largos de compósito a generar (m, > 0, sin repetir).
        default_length_m: largo principal, el que usa la Fase 4 (m); uno de `lengths_m`.
        min_coverage: fracción mínima del compósito con ensayo de Au para usarlo en la
            estimación (0–1).
        min_length_fraction: largo mínimo de un compósito estimable, como fracción del largo
            objetivo (0–1).
    """

    lengths_m: tuple[float, ...] = Field(min_length=1)
    default_length_m: float
    min_coverage: float = Field(ge=0, le=1)
    min_length_fraction: float = Field(ge=0, le=1)

    @field_validator("lengths_m")
    @classmethod
    def _positive_unique(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        if any(v <= 0 for v in value):
            raise ValueError("los largos de compósito deben ser positivos")
        if len(set(value)) != len(value):
            raise ValueError("largos de compósito repetidos")
        return value

    @model_validator(mode="after")
    def _default_is_listed(self) -> Self:
        if self.default_length_m not in self.lengths_m:
            raise ValueError("default_length_m debe estar en lengths_m")
        return self

    def table_name(self, length_m: float) -> str:
        """Nombre de la tabla gold de un largo (`composites_2m`, `composites_2.5m`).

        Args:
            length_m: largo del compósito (m).

        Returns:
            Nombre de la tabla.
        """
        return f"composites_{length_m:g}m"


class DirectionsConfig(_FrozenModel):
    """Búsqueda de direcciones del variograma (tarea 4.1).

    Attributes:
        azimuth_step_deg: paso de azimut de los variogramas horizontales (°, divide 180).
        angle_tolerance_deg: tolerancia angular a cada lado de la dirección (°, 0–90).
        bandwidth_horizontal_m: ancho de banda horizontal (m).
        bandwidth_vertical_m: ancho de banda vertical (m).
        selection_max_lag_m: distancia máxima de las clases que eligen la dirección mayor (m).
    """

    azimuth_step_deg: float = Field(gt=0, le=90)
    angle_tolerance_deg: float = Field(gt=0, le=90)
    bandwidth_horizontal_m: float = Field(gt=0)
    bandwidth_vertical_m: float = Field(gt=0)
    selection_max_lag_m: float = Field(gt=0)

    @field_validator("azimuth_step_deg")
    @classmethod
    def _divides_half_turn(cls, value: float) -> float:
        steps = 180.0 / value
        if abs(steps - round(steps)) > 1e-9:
            raise ValueError("azimuth_step_deg debe dividir 180°")
        return value


class VariographyConfig(_FrozenModel):
    """Variografía por dominio de estimación (`configs/variography.yaml`, tarea 4.1).

    Attributes:
        variable: columna de ley de los compósitos (con unidad, p. ej. `au_ppb_cap`).
        min_samples: compósitos mínimos de un dominio para modelarlo.
        lag_m: ancho de las clases de distancia (m).
        max_lag_m: distancia máxima de los pares (m); múltiplo de `lag_m`.
        min_pairs: pares mínimos de una clase para usarla en el ajuste.
        downhole_lag_m: ancho de clase del variograma a lo largo del sondaje (m).
        downhole_max_lag_m: distancia máxima a lo largo del sondaje (m).
        directions: búsqueda de direcciones.
        map_cell_m: celda del mapa de variograma horizontal (m).
        sill_band: meseta total mínima y máxima del modelo ajustado (normal scores e
            indicadores), como múltiplos de la varianza.
        min_direction_classes: clases útiles mínimas para ajustar el alcance de una dirección.
    """

    variable: str = Field(min_length=1)
    min_samples: int = Field(ge=10)
    lag_m: float = Field(gt=0)
    max_lag_m: float = Field(gt=0)
    min_pairs: int = Field(ge=1)
    downhole_lag_m: float = Field(gt=0)
    downhole_max_lag_m: float = Field(gt=0)
    directions: DirectionsConfig
    map_cell_m: float = Field(gt=0)
    sill_band: tuple[float, float]
    min_direction_classes: int = Field(ge=1)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        low, high = self.sill_band
        if not 0 < low <= 1 <= high:
            raise ValueError("sill_band debe cumplir 0 < mínimo ≤ 1 ≤ máximo")
        for name, lag in (("max_lag_m", "lag_m"), ("downhole_max_lag_m", "downhole_lag_m")):
            ratio = getattr(self, name) / getattr(self, lag)
            if ratio < 2 or abs(ratio - round(ratio)) > 1e-9:
                raise ValueError(f"{name} debe ser un múltiplo (≥ 2) de {lag}")
        if self.directions.selection_max_lag_m > self.max_lag_m:
            raise ValueError("selection_max_lag_m no puede superar max_lag_m")
        return self

    @property
    def normal_score_variable(self) -> str:
        """Nombre de la variable en normal scores (`<variable>_ns`)."""
        return f"{self.variable}_ns"


type Range = tuple[float, float]


class CaseLimitsConfig(_FrozenModel):
    """Casos económicos que acepta la API (tarea 8.1).

    Attributes:
        max_queued: casos en espera antes de rechazar el siguiente.
        max_stored: casos que se guardan en la base.
        stale_after_s: tiempo tras el que un caso pendiente de otro proceso se da por perdido (s).
        price_usd_oz: rango del precio del Au (USD/oz).
        cost_factor: rango del factor sobre los costos.
        capex_factor: rango del factor sobre la inversión.
        discount_rate: rango de la tasa de descuento (fracción).
        plant_mt_y: rango de la capacidad de planta (Mt/año).
        mining_mt_y: rango de la capacidad de mina (Mt/año).
        max_benches_y: rango de bancos por fase y año.
        metal_factor: rango del factor sobre el oro que se vende.
    """

    max_queued: PositiveInt
    max_stored: PositiveInt
    stale_after_s: NonNegativeInt
    price_usd_oz: Range
    cost_factor: Range
    capex_factor: Range
    discount_rate: Range
    plant_mt_y: Range
    mining_mt_y: Range
    max_benches_y: Range
    metal_factor: Range

    @property
    def ranges(self) -> dict[str, Range]:
        """Rango de cada supuesto que se puede cambiar."""
        return {
            name: getattr(self, name)
            for name in type(self).model_fields
            if name not in ("max_queued", "max_stored", "stale_after_s")
        }

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        bad = [name for name, (low, high) in self.ranges.items() if low >= high]
        if bad:
            raise ValueError(f"rangos vacíos: {bad}")
        return self


class StreamLimitsConfig(_FrozenModel):
    """Límites del replay de la planta (tarea 10.1).

    Attributes:
        max_open: transmisiones abiertas a la vez.
        max_hours: horas por transmisión.
        hours_per_s: velocidad mínima y máxima (horas de planta por segundo).
        max_seconds: duración máxima de una transmisión (s).
    """

    max_open: PositiveInt
    max_hours: PositiveInt
    hours_per_s: tuple[PositiveFloat, PositiveFloat]
    max_seconds: PositiveInt

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.hours_per_s[0] > self.hours_per_s[1]:
            raise ValueError("hours_per_s va de menor a mayor")
        return self


class ApiConfig(_FrozenModel):
    """Límites de la API de datos (tarea 8.1).

    Attributes:
        page_size: filas por página si no se piden.
        max_page_size: máximo de filas por página.
        statement_timeout_s: tiempo máximo de una consulta (s).
        economics: casos económicos.
        stream: replay de la planta.
    """

    page_size: PositiveInt
    max_page_size: PositiveInt
    statement_timeout_s: PositiveInt
    economics: CaseLimitsConfig
    stream: StreamLimitsConfig


class SourceDocument(_FrozenModel):
    """Documento público del que sale un supuesto.

    Attributes:
        name: quién lo publica y qué es.
        url: dirección pública.
    """

    name: str
    url: Annotated[str, Field(pattern=r"^https://")]


type ValueUnit = Literal[
    "usd_oz", "usd_t", "musd", "percent", "change", "mt_y", "years", "degrees", "count"
]


class SourcedAssumption(_FrozenModel):
    """Supuesto y su origen; el valor está en la configuración.

    Attributes:
        key: ruta del valor: archivo y claves separadas por punto.
        group: tema bajo el que se muestra.
        label: nombre en palabras simples.
        unit: cómo se escribe el valor.
        kind: `ley`, `referencia` o `supuesto` (sin fuente).
        document: clave de `documents`; obligatoria salvo en `supuesto`.
        note: explicación corta.
    """

    key: str
    group: str
    label: str
    unit: ValueUnit
    kind: Literal["ley", "referencia", "supuesto"]
    document: str | None = None
    note: str

    @model_validator(mode="after")
    def _has_document(self) -> Self:
        if (self.document is None) != (self.kind == "supuesto"):
            raise ValueError(f"{self.key}: llevan documento todos salvo los supuestos sin fuente")
        return self


class LeverConfig(_FrozenModel):
    """Control del simulador.

    Attributes:
        name: campo de `PlanCase`.
        label: nombre en palabras simples.
        unit: cómo se escribe el valor; `change` es la diferencia con 1 en porcentaje.
        help: qué significa moverlo.
        range: tramo del control.
        step: paso del control.
        assumption: clave del supuesto que explica su valor base.
    """

    name: str
    label: str
    unit: ValueUnit
    help: str
    range: Range
    step: PositiveFloat
    assumption: str


class SourcesConfig(_FrozenModel):
    """Fuentes de los supuestos económicos (`configs/sources.yaml`, tarea 9.1).

    Attributes:
        documents: documentos citados.
        levers: controles del simulador.
        assumptions: supuestos con su origen.
    """

    documents: dict[str, SourceDocument]
    levers: tuple[LeverConfig, ...]
    assumptions: tuple[SourcedAssumption, ...]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        cited = {a.document for a in self.assumptions if a.document is not None}
        if cited != set(self.documents):
            raise ValueError(f"documentos sin uso o sin definir: {cited ^ set(self.documents)}")
        keys = [a.key for a in self.assumptions]
        if len(set(keys)) != len(keys):
            raise ValueError("hay supuestos repetidos")
        lost = {lever.assumption for lever in self.levers} - set(keys)
        if lost:
            raise ValueError(f"controles sin supuesto: {lost}")
        return self


def _read_yaml_mapping(path: Path) -> dict[str, object]:
    """Lee un YAML cuyo nivel superior debe ser un mapeo clave → valor.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Diccionario con el contenido.

    Raises:
        FileNotFoundError: si el archivo no existe.
        ValueError: si el nivel superior no es un mapeo.
    """
    with path.open(encoding="utf-8") as fh:
        content = yaml.safe_load(fh)
    if not isinstance(content, dict):
        found = type(content).__name__
        msg = f"{path}: el nivel superior del YAML debe ser un mapeo, se obtuvo {found}"
        raise ValueError(msg)
    return content


class SearchConfig(_FrozenModel):
    """Vecindario de búsqueda del kriging (tarea 4.2).

    Attributes:
        max_radius_m: radio máximo del elipsoide de búsqueda en cualquier eje (m).
        min_samples: compósitos mínimos para estimar un bloque.
        max_samples: compósitos máximos por bloque.
        max_per_octant: compósitos máximos por octante del elipsoide.
        max_per_hole: compósitos máximos de un mismo sondaje.
        candidates: candidatos más cercanos (distancia anisótropa) entre los que se elige.
    """

    max_radius_m: float = Field(gt=0)
    min_samples: int = Field(ge=1)
    max_samples: int = Field(ge=1)
    max_per_octant: int = Field(ge=1)
    max_per_hole: int = Field(ge=1)
    candidates: int = Field(ge=1)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.min_samples > self.max_samples:
            raise ValueError("min_samples no puede superar max_samples")
        if self.candidates < self.max_samples:
            raise ValueError("candidates debe ser al menos max_samples")
        return self


class KrigingConfig(_FrozenModel):
    """Modelo de bloques y kriging ordinario / simple (`configs/kriging.yaml`, tarea 4.2).

    Attributes:
        variable: columna de ley de los compósitos con modelo en `variogram_models`.
        block_size_m: tamaño del bloque en x, y, z (m).
        discretization: puntos de discretización del bloque por eje.
        search: vecindario de búsqueda.
        batch_blocks: bloques por lote de búsqueda.
    """

    variable: str = Field(min_length=1)
    block_size_m: tuple[PositiveFloat, PositiveFloat, PositiveFloat]
    discretization: tuple[PositiveInt, PositiveInt, PositiveInt]
    search: SearchConfig
    batch_blocks: int = Field(ge=1)


class SwathsConfig(_FrozenModel):
    """Franjas de los swath plots (tarea 4.3).

    Attributes:
        width_horizontal_m: ancho de las franjas en X e Y (m).
        width_vertical_m: ancho de las franjas en Z (m).
        min_blocks: bloques estimados mínimos para informar una franja.
    """

    width_horizontal_m: float = Field(gt=0)
    width_vertical_m: float = Field(gt=0)
    min_blocks: int = Field(ge=1)


class CrossvalConfig(_FrozenModel):
    """Validación cruzada agrupada (tarea 4.3).

    Attributes:
        schemes: grupos que se dejan fuera: `hole` (sondaje) y/o `pad` (plataforma).
        pad_m: distancia máxima entre collares de una plataforma (m).
        z_variance_band: varianza aceptable del error estandarizado (mínimo, máximo).
    """

    schemes: tuple[Literal["hole", "pad"], ...] = Field(min_length=1)
    pad_m: float = Field(ge=0)
    z_variance_band: tuple[PositiveFloat, PositiveFloat]

    @model_validator(mode="after")
    def _band(self) -> Self:
        low, high = self.z_variance_band
        if not low < 1 < high:
            raise ValueError("z_variance_band debe cumplir mínimo < 1 < máximo")
        return self


class QknaConfig(_FrozenModel):
    """Análisis cuantitativo del vecindario de kriging (QKNA, tarea 4.3).

    Attributes:
        blocks_per_domain: bloques al azar por dominio.
        max_samples: máximos de muestras a comparar.
        slope_threshold: pendiente de regresión mínima de un bloque bien estimado.
    """

    blocks_per_domain: int = Field(ge=1)
    max_samples: tuple[PositiveInt, ...] = Field(min_length=1)
    slope_threshold: float = Field(gt=0, le=1)


class ResamplingConfig(_FrozenModel):
    """Sorteo de plataformas para el intervalo de OK / vecino más cercano (tarea 4.5).

    Attributes:
        draws: sorteos de la mitad de las plataformas.
        blocks_per_domain: bloques al azar por dominio en que se comparan las estimaciones.
        min_groups: plataformas mínimas de un dominio para informar el intervalo.
    """

    draws: int = Field(ge=2)
    blocks_per_domain: int = Field(ge=1)
    min_groups: int = Field(ge=2)


class ValidationConfig(_FrozenModel):
    """Validación del modelo de bloques (`configs/validation.yaml`, tarea 4.3).

    Attributes:
        global_tolerance: diferencia relativa OK / vecino más cercano sobre la que se avisa.
        resampling: intervalo de esa diferencia por sorteo de plataformas (4.5).
        swaths: franjas de los swath plots.
        crossval: validación cruzada agrupada.
        qkna: análisis del vecindario.
    """

    global_tolerance: float = Field(gt=0, lt=1)
    resampling: ResamplingConfig
    swaths: SwathsConfig
    crossval: CrossvalConfig
    qkna: QknaConfig


class IkConfig(_FrozenModel):
    """Kriging de indicadores de la mediana (`configs/ik.yaml`, tarea 4.4).

    Attributes:
        probabilities: probabilidades (desagrupadas) de los cortes, crecientes en (0, 1).
        min_cutoffs: cortes distintos mínimos.
        tie_fraction: fracción empatada en el mínimo desde la que el mínimo es el primer corte.
        min_gap: separación relativa mínima entre cortes consecutivos (y tolerancia del empate).
    """

    probabilities: tuple[float, ...] = Field(min_length=2)
    min_cutoffs: int = Field(ge=2)
    tie_fraction: float = Field(gt=0, lt=1)
    min_gap: float = Field(ge=0, lt=1)

    @model_validator(mode="after")
    def _increasing(self) -> Self:
        p = self.probabilities
        if not all(0 < a < b < 1 for a, b in pairwise(p)):
            raise ValueError("probabilities debe ser creciente y estar en (0, 1)")
        if self.min_cutoffs > len(p):
            raise ValueError("min_cutoffs no puede superar la cantidad de probabilidades")
        return self


class SgsValidationConfig(_FrozenModel):
    """Validación de las realizaciones SGS (tarea 5.2).

    Attributes:
        realizations: realizaciones que se vuelven a simular a soporte de nodo.
        sample_nodes: nodos al azar por dominio para los variogramas.
        max_abs_mean: |media| máxima aceptable de los normal scores simulados.
        variance_band: varianza aceptable de los normal scores simulados (mínimo, máximo).
        max_variogram_error: error medio de reproducción del variograma (fracción de la meseta).
        max_mean_deviation: cuánto puede salirse la ley media simulada del rango entre la media
            del vecino más cercano y la desagrupada (fracción).
    """

    realizations: int = Field(ge=1)
    sample_nodes: int = Field(ge=10)
    max_abs_mean: float = Field(gt=0)
    variance_band: tuple[PositiveFloat, PositiveFloat]
    max_variogram_error: float = Field(gt=0)
    max_mean_deviation: float = Field(gt=0)

    @model_validator(mode="after")
    def _band(self) -> Self:
        low, high = self.variance_band
        if not low < 1 < high:
            raise ValueError("variance_band debe cumplir mínimo < 1 < máximo")
        return self


class SgsConfig(_FrozenModel):
    """Simulación gaussiana secuencial (`configs/sgs.yaml`, tarea 5.1).

    Attributes:
        realizations: cantidad de realizaciones.
        nodes_per_block: nodos de simulación por bloque en x, y, z.
        max_neighbors: nodos conocidos máximos por kriging.
        max_offsets: desplazamientos máximos de la plantilla de búsqueda.
        batch_realizations: realizaciones por lote.
        lower_tail: ley de la cola inferior de la transformación inversa (unidad de la ley).
        upper_tail_factor: cola superior como múltiplo del máximo de los datos (≥ 1).
        validation: validación de las realizaciones (5.2).
    """

    realizations: int = Field(ge=1)
    nodes_per_block: tuple[PositiveInt, PositiveInt, PositiveInt]
    max_neighbors: int = Field(ge=1)
    max_offsets: int = Field(ge=1)
    batch_realizations: int = Field(ge=1)
    lower_tail: float = Field(ge=0)
    upper_tail_factor: float = Field(ge=1)
    validation: SgsValidationConfig


class DensitiesConfig(_FrozenModel):
    """Densidades por dominio de estimación (`configs/densities.yaml`, tarea 5.3).

    Attributes:
        densities: dominio → densidad seca in situ (t/m³).
        sensitivity: variación relativa para la sensibilidad del reporte.
    """

    densities: dict[str, Annotated[float, Field(ge=1, le=6)]] = Field(min_length=1)
    sensitivity: float = Field(gt=0, lt=1)


class CategoryConfig(_FrozenModel):
    """Criterios de una categoría de recursos (tarea 5.3); un bloque debe cumplirlos todos.

    Attributes:
        max_spacing_m: distancia media máxima a los sondajes más cercanos (m).
        min_holes: sondajes mínimos usados por el kriging.
        panel_m: panel de producción en x, y, z (m) donde se mide el error.
        max_error: error relativo máximo de la ley del panel (fracción).
    """

    max_spacing_m: float = Field(gt=0)
    min_holes: int = Field(ge=1)
    panel_m: tuple[PositiveFloat, PositiveFloat, PositiveFloat]
    max_error: float = Field(gt=0)


class ClassificationConfig(_FrozenModel):
    """Clasificación de recursos (tarea 5.3).

    Attributes:
        neighbor_holes: sondajes más cercanos de la distancia media.
        search_m: distancia máxima a la que un sondaje cuenta como vecino (m).
        confidence: confianza del error relativo del panel (0–1).
        measured: criterios de Medido.
        indicated: criterios de Indicado.
        inferred_max_distance_m: distancia máxima al sondaje más cercano de Inferido (m).
        error_sensitivity: tolerancias alternativas del error para el reporte.
    """

    neighbor_holes: int = Field(ge=1)
    search_m: float = Field(gt=0)
    confidence: float = Field(gt=0, lt=1)
    measured: CategoryConfig
    indicated: CategoryConfig
    inferred_max_distance_m: float = Field(gt=0)
    error_sensitivity: tuple[PositiveFloat, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.measured.max_spacing_m > self.indicated.max_spacing_m:
            raise ValueError("Medido no puede admitir más espaciamiento que Indicado")
        if self.indicated.max_spacing_m > self.search_m:
            raise ValueError("search_m debe cubrir el espaciamiento de Indicado")
        if self.inferred_max_distance_m > self.search_m:
            raise ValueError("search_m debe cubrir la distancia de Inferido")
        return self


class ResourcesConfig(_FrozenModel):
    """Clasificación y curvas tonelaje-ley (`configs/resources.yaml`, tarea 5.3).

    Attributes:
        classification: criterios de las categorías.
        cutoffs_gpt: leyes de corte de las curvas (g/t Au), crecientes.
    """

    classification: ClassificationConfig
    cutoffs_gpt: tuple[float, ...] = Field(min_length=2)

    @model_validator(mode="after")
    def _increasing(self) -> Self:
        c = self.cutoffs_gpt
        if c[0] < 0 or not all(a < b for a, b in pairwise(c)):
            raise ValueError("cutoffs_gpt debe ser creciente y no negativo")
        return self


class RecoveryConfig(_FrozenModel):
    """Recuperación de Au según el As de alimentación (tarea 6.1).

    Attributes:
        maximum: recuperación sin efecto del As (fracción).
        slope_per_decade: caída de la recuperación por cada década de As (fracción).
        as_ref_ppm: As bajo el cual no hay caída (ppm).
        minimum: piso de la recuperación (fracción).
    """

    maximum: float = Field(gt=0, le=1)
    slope_per_decade: float = Field(ge=0, le=1)
    as_ref_ppm: float = Field(gt=0)
    minimum: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.minimum >= self.maximum:
            raise ValueError("minimum debe ser menor que maximum")
        return self


class ArsenicPenaltyConfig(_FrozenModel):
    """Penalidad por As en el concentrado (tarea 6.1).

    Attributes:
        mass_pull: masa que va al concentrado (fracción de la alimentación).
        arsenic_recovery: As que va al concentrado (fracción del As alimentado).
        threshold_pct: As del concentrado sin penalidad (%).
        usd_per_step: tarifa por escalón (USD/t seca de concentrado).
        step_pct: escalón de As de la tarifa (%).
        case_by_case_pct: As del concentrado (%) sobre el que la tarifa lineal no es confiable.
    """

    mass_pull: float = Field(gt=0, le=1)
    arsenic_recovery: float = Field(ge=0, le=1)
    threshold_pct: float = Field(ge=0)
    usd_per_step: float = Field(ge=0)
    step_pct: float = Field(gt=0)
    case_by_case_pct: float = Field(gt=0)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.case_by_case_pct <= self.threshold_pct:
            raise ValueError("case_by_case_pct debe superar threshold_pct")
        return self


class GeometConfig(_FrozenModel):
    """Geometalurgia (`configs/geomet.yaml`, tarea 6.1).

    Attributes:
        variable: columna de As de los compósitos (ppm).
        recovery: curva de recuperación.
        slope_sensitivity: pendientes alternativas, crecientes; incluye la vigente.
        penalty: penalidad por As.
        arsenic_bins_ppm: límites inferiores de las clases de As (ppm), crecientes desde 0.
    """

    variable: str
    recovery: RecoveryConfig
    slope_sensitivity: tuple[Annotated[float, Field(ge=0, le=1)], ...] = Field(min_length=1)
    penalty: ArsenicPenaltyConfig
    arsenic_bins_ppm: tuple[float, ...] = Field(min_length=2)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        slopes, bins = self.slope_sensitivity, self.arsenic_bins_ppm
        if not all(a < b for a, b in pairwise(slopes)):
            raise ValueError("slope_sensitivity debe ser creciente")
        if self.recovery.slope_per_decade not in slopes:
            raise ValueError("slope_sensitivity debe incluir la pendiente vigente")
        if bins[0] != 0 or not all(a < b for a, b in pairwise(bins)):
            raise ValueError("arsenic_bins_ppm debe partir en 0 y ser creciente")
        return self


class PriceSource(_FrozenModel):
    """Planilla de precios que se busca en la página de su fuente (tarea 6.4).

    Attributes:
        name: identificador en snake_case (clave del registro `external_manifest.json`).
        page: página que enlaza la planilla vigente (https).
        link_pattern: expresión regular de la dirección de la planilla en esa página (https).
        filename: nombre del archivo en `data/external/` (sin directorios).
        citation: cita para el reporte.
    """

    name: str = Field(pattern=rf"^{_SNAKE_CASE.pattern}$")
    page: str = Field(pattern=r"^https://")
    link_pattern: str = Field(pattern=r"^https://")
    filename: str = Field(pattern=r"^[A-Za-z0-9._-]+$")
    citation: str = Field(min_length=1)

    @field_validator("link_pattern")
    @classmethod
    def _compiles(cls, value: str) -> str:
        try:
            re.compile(value)
        except re.error as exc:
            raise ValueError(f"expresión regular inválida: {value}") from exc
        return value


class BasePriceConfig(_FrozenModel):
    """Cuándo avisar que el precio base quedó lejos del mercado (tarea 6.4).

    Attributes:
        reference_years: promedio con que se compara (años).
        tolerance: diferencia relativa desde la que se avisa (fracción).
    """

    reference_years: int = Field(ge=1)
    tolerance: float = Field(gt=0)


class PriceScheduleConfig(_FrozenModel):
    """Programación de la descarga de precios (tarea 6.4).

    Attributes:
        cron: expresión cron de cinco campos.
        timezone: zona horaria IANA.
    """

    cron: str = Field(pattern=r"^[\d*/,-]+( [\d*/,-]+){4}$")
    timezone: str

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"zona horaria desconocida: {value}") from exc
        return value


class PricesConfig(_FrozenModel):
    """Ingesta de precios de metales (`configs/prices.yaml`, tarea 6.4, ADR-031).

    Attributes:
        primary: serie que usa el proyecto (Pink Sheet).
        crosscheck: segunda fuente por metal, para el contraste.
        windows_years: ventanas de promedio (años); incluye `base_price.reference_years`.
        max_months_behind: atraso máximo del último precio respecto del mes en curso (meses).
        crosscheck_window_years: últimos años en que se exige el contraste (años).
        crosscheck_tolerance: diferencia relativa máxima entre las fuentes (fracción).
        base_price: aviso sobre el precio base.
        schedule: programación de la descarga.
    """

    primary: PriceSource
    crosscheck: dict[Literal["gold", "silver"], PriceSource] = Field(min_length=1)
    windows_years: tuple[Annotated[int, Field(ge=1)], ...] = Field(min_length=1)
    max_months_behind: int = Field(ge=1)
    crosscheck_window_years: int = Field(ge=1)
    crosscheck_tolerance: float = Field(gt=0)
    base_price: BasePriceConfig
    schedule: PriceScheduleConfig

    @property
    def sources(self) -> tuple[PriceSource, ...]:
        """Todas las fuentes, la principal primero."""
        return (self.primary, *self.crosscheck.values())

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        for field in ("name", "filename"):
            values = [getattr(s, field) for s in self.sources]
            if len(set(values)) != len(values):
                raise ValueError(f"{field} repetido entre las fuentes de precios: {values}")
        if self.base_price.reference_years not in self.windows_years:
            raise ValueError("base_price.reference_years debe estar en windows_years")
        return self


class RevenueConfig(_FrozenModel):
    """Venta del concentrado de Au (tarea 6.2).

    Attributes:
        price_usd_oz: precio del Au (USD/oz troy).
        payable: Au del concentrado que se paga (fracción).
        refining_usd_oz: cargo de refinación (USD/oz pagable).
        concentrate_usd_t: tratamiento y flete (USD/t seca de concentrado).
        royalty: regalía sobre el ingreso neto de fundición (fracción).
    """

    price_usd_oz: float = Field(gt=0)
    payable: float = Field(gt=0, le=1)
    refining_usd_oz: float = Field(ge=0)
    concentrate_usd_t: float = Field(ge=0)
    royalty: float = Field(ge=0, lt=1)

    @model_validator(mode="after")
    def _sells(self) -> Self:
        if self.price_usd_oz <= self.refining_usd_oz:
            raise ValueError("el precio debe superar el cargo de refinación")
        return self


class CostsConfig(_FrozenModel):
    """Costos de operación (tarea 6.2).

    Attributes:
        mining_usd_t: mina (USD/t extraída, mineral o estéril).
        mining_depth_usd_t_m: recargo por profundidad (USD/t por metro bajo el terreno).
        processing_usd_t: planta (USD/t procesada).
        ga_usd_t: gastos generales (USD/t procesada).
    """

    mining_usd_t: float = Field(gt=0)
    mining_depth_usd_t_m: float = Field(ge=0)
    processing_usd_t: float = Field(ge=0)
    ga_usd_t: float = Field(ge=0)


class PitConfig(_FrozenModel):
    """Geometría del rajo (tarea 6.2).

    Attributes:
        block_factor: bloques del modelo por bloque de rajo, en x, y, z.
        slope_deg: talud global (grados desde la horizontal).
        waste_density_t_m3: densidad de la roca fuera de los sólidos (t/m³).
    """

    block_factor: tuple[PositiveInt, PositiveInt, PositiveInt]
    slope_deg: float = Field(gt=0, lt=90)
    waste_density_t_m3: float = Field(ge=1, le=6)


class EconomicSensitivityConfig(_FrozenModel):
    """Valores alternativos, de a un parámetro (tarea 6.2).

    Attributes:
        price_usd_oz: precios del Au (USD/oz).
        slope_deg: taludes (grados).
        cost_factor: factores sobre los costos de mina, planta y G&A.
        density_factor: factores sobre la densidad de `density_domains`.
        density_domains: dominios cuya densidad no tiene fuente.
        terrain_shift_m: desplazamientos de la cota del terreno (m).
    """

    price_usd_oz: tuple[PositiveFloat, ...]
    slope_deg: tuple[Annotated[float, Field(gt=0, lt=90)], ...]
    cost_factor: tuple[PositiveFloat, ...]
    density_factor: tuple[PositiveFloat, ...]
    density_domains: tuple[str, ...]
    terrain_shift_m: tuple[float, ...]


class EconomicsConfig(_FrozenModel):
    """Valor de bloque y rajo (`configs/economics.yaml`, tarea 6.2).

    Attributes:
        revenue: condiciones de venta.
        costs: costos de operación.
        pit: geometría del rajo.
        sensitivity: valores alternativos.
    """

    revenue: RevenueConfig
    costs: CostsConfig
    pit: PitConfig
    sensitivity: EconomicSensitivityConfig

    @model_validator(mode="after")
    def _varies(self) -> Self:
        current = {
            "price_usd_oz": self.revenue.price_usd_oz,
            "slope_deg": self.pit.slope_deg,
            "cost_factor": 1.0,
            "density_factor": 1.0,
            "terrain_shift_m": 0.0,
        }
        for name, value in current.items():
            values = (value, *getattr(self.sensitivity, name))
            if len(set(values)) < len(values):
                raise ValueError(f"sensitivity.{name} repite un valor o incluye el vigente")
        return self


class NestedPitsConfig(_FrozenModel):
    """Rajos anidados (tarea 6.3).

    Attributes:
        revenue_factors: factores sobre el precio, crecientes y con el 1 (adimensional).
    """

    revenue_factors: tuple[PositiveFloat, ...] = Field(min_length=2)

    @model_validator(mode="after")
    def _increasing(self) -> Self:
        factors = self.revenue_factors
        if any(b <= a for a, b in pairwise(factors)) or 1.0 not in factors:
            raise ValueError("revenue_factors debe ser creciente e incluir 1")
        return self


class ScheduleConfig(_FrozenModel):
    """Capacidades y alternativas del plan minero (tarea 6.3).

    Attributes:
        plant_mt_y: capacidad de planta (Mt de mineral por año).
        mining_mt_y: capacidad de mina (Mt de roca por año).
        max_benches_y: bancos de rajo que una fase puede bajar en un año.
        max_phases: número máximo de fases.
        lag_benches: desfases entre fases que se prueban (bancos).
        min_margin_usd_t: márgenes mínimos para ir a planta que se prueban (USD/t; parte en 0).
        plant_start_options: años de partida de la planta que se prueban, desde el primero con
            mineral.
    """

    plant_mt_y: PositiveFloat
    mining_mt_y: PositiveFloat
    max_benches_y: PositiveInt
    max_phases: PositiveInt
    lag_benches: tuple[Annotated[int, Field(ge=0)], ...] = Field(min_length=1)
    min_margin_usd_t: tuple[float, ...] = Field(min_length=1)
    plant_start_options: PositiveInt

    @model_validator(mode="after")
    def _thresholds(self) -> Self:
        margins = self.min_margin_usd_t
        if margins[0] != 0 or any(b <= a for a, b in pairwise(margins)):
            raise ValueError("min_margin_usd_t debe partir en 0 y ser creciente")
        return self


class FinanceConfig(_FrozenModel):
    """Inversión y descuento (tarea 6.3).

    Attributes:
        discount_rate: tasa de descuento real anual (fracción).
        build_years: años que toma construir la planta; su inversión se reparte por igual entre
            ellos. La mina se paga el año antes de empezar a mover roca.
        plant_capex_usd: inversión de referencia sin la mina (USD).
        plant_capex_mt_y: capacidad de planta de esa referencia (Mt/año).
        plant_capex_exponent: exponente de escala.
        mine_capex_usd_t_y: inversión en mina por capacidad (USD por t/año).
        sustaining_usd_t: inversión para sostener la operación (USD/t movida).
        closure_usd_t: cierre, pagado el año siguiente al último (USD/t movida).
    """

    discount_rate: float = Field(ge=0, lt=1)
    build_years: PositiveInt
    plant_capex_usd: float = Field(ge=0)
    plant_capex_mt_y: PositiveFloat
    plant_capex_exponent: float = Field(gt=0, le=1)
    mine_capex_usd_t_y: float = Field(ge=0)
    sustaining_usd_t: float = Field(ge=0)
    closure_usd_t: float = Field(ge=0)


class FixedCostsConfig(_FrozenModel):
    """Parte de los costos que se paga aunque falte mineral (tarea 6.5).

    Attributes:
        processing_share: fracción del costo de planta a plena carga.
        ga_share: fracción de los gastos generales a plena carga.
    """

    processing_share: float = Field(ge=0, le=1)
    ga_share: float = Field(ge=0, le=1)


type Rate = Annotated[float, Field(ge=0, lt=1)]


class RoyaltyConfig(_FrozenModel):
    """Royalty minero de quienes no venden cobre: ley 21.591, art. 4 y 5 (tarea 6.5).

    Attributes:
        copper_usd_t: precio del cobre con que se miden las ventas (USD/t).
        averaging_years: años de ventas que se promedian.
        sales_t: límites de los tramos de ventas (t de cobre equivalente).
        sales_rates: tasa de cada tramo entre dos límites (fracción).
        margins: límite superior de cada tramo de margen operacional (fracción).
        margin_rates: tasa de cada tramo de margen (fracción).
        top_margin_rate: tasa sobre todo el resultado si el margen supera el último límite.
        owners_rate: renta de la empresa y sus dueños que cuenta para el límite de carga (fracción).
        burden_limit: carga máxima sobre el resultado operacional (fracción).
        burden_limit_large: lo mismo si las ventas superan `large_sales_t` (fracción).
        large_sales_t: ventas desde las que rige el límite mayor (t de cobre equivalente).
    """

    copper_usd_t: PositiveFloat
    averaging_years: PositiveInt
    sales_t: tuple[PositiveFloat, ...] = Field(min_length=2)
    sales_rates: tuple[Rate, ...]
    margins: tuple[PositiveFloat, ...] = Field(min_length=1)
    margin_rates: tuple[Rate, ...]
    top_margin_rate: Rate
    owners_rate: Rate
    burden_limit: Rate
    burden_limit_large: Rate
    large_sales_t: PositiveFloat

    @model_validator(mode="after")
    def _brackets(self) -> Self:
        for limits in (self.sales_t, self.margins):
            if any(b <= a for a, b in pairwise(limits)):
                raise ValueError("los límites de los tramos deben ser crecientes")
        if len(self.sales_rates) != len(self.sales_t) - 1 or len(self.margin_rates) != len(
            self.margins
        ):
            raise ValueError("cada tramo necesita una tasa")
        return self


class TaxConfig(_FrozenModel):
    """Impuestos de Chile (tarea 6.5, ADR-038).

    Attributes:
        income_rate: impuesto de primera categoría (fracción).
        depreciation_years: vida útil normal de la inversión (años).
        accelerated_years: vida útil acelerada (años).
        royalty: royalty minero.
    """

    income_rate: Rate
    depreciation_years: PositiveInt
    accelerated_years: PositiveInt
    royalty: RoyaltyConfig


class PriceRiskConfig(_FrozenModel):
    """Escenarios de precio (tarea 6.3).

    Attributes:
        window_years: años de historia para medir la volatilidad.
        horizon_years: plazo de las variaciones que se miden (años).
        paths: número de trayectorias.
    """

    window_years: PositiveInt
    horizon_years: PositiveInt
    paths: PositiveInt

    @model_validator(mode="after")
    def _enough_history(self) -> Self:
        if self.window_years <= self.horizon_years:
            raise ValueError("window_years debe superar horizon_years")
        return self


class PlanSensitivityConfig(_FrozenModel):
    """Valores alternativos del plan, de a un parámetro (tarea 6.3).

    Attributes:
        price_usd_oz: precios del Au (USD/oz).
        cost_factor: factores sobre los costos de mina, planta y G&A.
        capex_factor: factores sobre la inversión inicial.
        discount_rate: tasas de descuento (fracción).
        plant_mt_y: capacidades de planta (Mt/año).
        mining_mt_y: capacidades de mina (Mt/año).
        max_benches_y: bancos que una fase puede bajar en un año.
    """

    price_usd_oz: tuple[PositiveFloat, ...]
    cost_factor: tuple[PositiveFloat, ...]
    capex_factor: tuple[PositiveFloat, ...]
    discount_rate: tuple[Annotated[float, Field(ge=0, lt=1)], ...]
    plant_mt_y: tuple[PositiveFloat, ...]
    mining_mt_y: tuple[PositiveFloat, ...]
    max_benches_y: tuple[PositiveInt, ...]


class MinePlanConfig(_FrozenModel):
    """Rajos anidados, plan minero y VAN (`configs/mine_plan.yaml`, tarea 6.3).

    Attributes:
        nested: rajos anidados.
        schedule: capacidades y alternativas del plan.
        finance: inversión y descuento.
        fixed_costs: costos que no bajan cuando falta mineral.
        tax: royalty minero e impuesto a la renta.
        price_risk: escenarios de precio.
        sensitivity: valores alternativos.
    """

    nested: NestedPitsConfig
    schedule: ScheduleConfig
    finance: FinanceConfig
    fixed_costs: FixedCostsConfig
    tax: TaxConfig
    price_risk: PriceRiskConfig
    sensitivity: PlanSensitivityConfig

    @model_validator(mode="after")
    def _varies(self) -> Self:
        current = {
            "cost_factor": 1.0,
            "capex_factor": 1.0,
            "discount_rate": self.finance.discount_rate,
            "plant_mt_y": self.schedule.plant_mt_y,
            "mining_mt_y": self.schedule.mining_mt_y,
            "max_benches_y": self.schedule.max_benches_y,
        }
        for name, value in current.items():
            values = (value, *getattr(self.sensitivity, name))
            if len(set(values)) < len(values):
                raise ValueError(f"sensitivity.{name} repite un valor o incluye el vigente")
        return self


class CrossValidationConfig(_FrozenModel):
    """Grupos de la validación cruzada de los modelos de ML (tarea 7.1).

    Attributes:
        folds: grupos de validación; con menos grupos espaciales se usan los que haya.
        repeats: repartos distintos de los grupos en el caso 1.
        pad_m: distancia máxima entre collares de una plataforma (m).
        block_m: lado del bloque espacial en planta (m).
    """

    folds: int = Field(ge=2)
    repeats: int = Field(ge=1)
    pad_m: float = Field(gt=0)
    block_m: float = Field(gt=0)


class BoostingConfig(_FrozenModel):
    """Parámetros de LightGBM (tarea 7.1).

    Attributes:
        trees: número de árboles.
        learning_rate: aporte de cada árbol (fracción).
        leaves: hojas por árbol.
        min_leaf_samples: muestras mínimas por hoja.
        row_fraction: filas al azar por árbol (fracción).
        column_fraction: variables al azar por árbol (fracción).
        threads: hilos de cálculo por ajuste; no cambia el resultado.
        workers: ajustes simultáneos; no cambia el resultado.
    """

    trees: int = Field(ge=1)
    learning_rate: float = Field(gt=0, le=1)
    leaves: int = Field(ge=2)
    min_leaf_samples: int = Field(ge=1)
    row_fraction: float = Field(gt=0, le=1)
    column_fraction: float = Field(gt=0, le=1)
    threads: int = Field(ge=1)
    workers: int = Field(ge=1)


class PlantValidationConfig(_FrozenModel):
    """Validación temporal del sensor virtual (tarea 10.1).

    Attributes:
        first_train: parte inicial de las horas que solo entrena (fracción).
        splits: tramos sucesivos que se predicen.
        gap_h: horas libres entre entrenamiento y prueba.
        draws: sorteos de semanas para el intervalo de la ganancia.
    """

    first_train: float = Field(gt=0, lt=1)
    splits: int = Field(ge=1)
    gap_h: int = Field(ge=0)
    draws: int = Field(ge=2)


class DriftConfig(_FrozenModel):
    """Índice de estabilidad (PSI) de los sensores (tarea 10.1).

    Attributes:
        bins: clases de igual frecuencia en el período de referencia.
        strong: PSI desde el que el cambio es fuerte.
    """

    bins: int = Field(ge=2)
    strong: float = Field(gt=0)


class PlantConfig(_FrozenModel):
    """Módulo de planta (`configs/plant.yaml`, tarea 10.1).

    Attributes:
        source: dataset público de flotación.
        start: primera hora que se usa.
        frozen_hours: horas seguidas con el mismo ensayo desde las que el laboratorio está parado.
        lab_delay_h: atraso del laboratorio en el modelo principal (h).
        lab_delays_h: atrasos que se comparan (h).
        lab_lags: ensayos anteriores que usa el modelo.
        lab_window_h: ventana del promedio de ensayos anteriores (h).
        sensor_windows_h: ventanas de los promedios móviles de los sensores (h).
        validation: validación temporal.
        model: parámetros de LightGBM.
        drift: índice de estabilidad de los sensores.
    """

    source: ExternalSource
    start: datetime
    frozen_hours: int = Field(ge=2)
    lab_delay_h: int = Field(ge=1)
    lab_delays_h: tuple[int, ...] = Field(min_length=1)
    lab_lags: int = Field(ge=1)
    lab_window_h: int = Field(ge=2)
    sensor_windows_h: tuple[int, ...]
    validation: PlantValidationConfig
    model: BoostingConfig
    drift: DriftConfig

    @model_validator(mode="after")
    def _delays(self) -> Self:
        if min(self.lab_delays_h) < 1:
            raise ValueError("lab_delays_h: un ensayo no puede llegar antes de que termine su hora")
        if self.lab_delay_h not in self.lab_delays_h:
            raise ValueError("lab_delay_h debe estar en lab_delays_h")
        return self


class GrindingLimitsConfig(_FrozenModel):
    """Horas utilizables de la planta de oro (tarea 10.2).

    Attributes:
        min_throughput: tonelaje mínimo con la planta en marcha (t/h).
        size_um: rango creíble del tamaño de partícula (µm).
        recovery_pct: rango creíble de la recuperación rougher (%).
        min_feed_au: ley mínima de alimentación (unidad de la fuente).
        min_tail_au: ley mínima de cola (unidad de la fuente).
    """

    min_throughput: float = Field(gt=0)
    size_um: tuple[float, float]
    recovery_pct: tuple[float, float]
    min_feed_au: float = Field(gt=0)
    min_tail_au: float = Field(gt=0)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        for name in ("size_um", "recovery_pct"):
            low, high = getattr(self, name)
            if not 0 < low < high:
                raise ValueError(f"{name}: el mínimo debe ser positivo y menor que el máximo")
        return self


class GrindingEffectConfig(_FrozenModel):
    """Efecto del tamaño de partícula en la recuperación (tarea 10.2).

    Attributes:
        finer: reducción del tamaño que se informa (fracción).
        draws: sorteos de semanas para el intervalo.
        coverage: cobertura del intervalo (fracción).
        lags_h: desfases entre la molienda y la recuperación (h).
    """

    finer: float = Field(gt=0, lt=1)
    draws: int = Field(ge=2)
    coverage: float = Field(gt=0, lt=1)
    lags_h: tuple[Annotated[int, Field(ge=0)], ...] = Field(min_length=1)


class BondConfig(_FrozenModel):
    """Energía de molienda según Bond (tarea 10.2).

    Attributes:
        work_index: índice de trabajo (kWh/t).
        feed_um: F80 de la alimentación a molienda (µm).
        energy_usd_kwh: precio de la energía (USD/kWh).
        gold_usd_oz: precio del oro (USD/oz).
    """

    work_index: float = Field(gt=0)
    feed_um: float = Field(gt=0)
    energy_usd_kwh: float = Field(gt=0)
    gold_usd_oz: float = Field(gt=0)


class GrindingConfig(_FrozenModel):
    """Módulo de molienda (`configs/grinding.yaml`, tarea 10.2).

    Attributes:
        source: registro público de la planta de oro.
        limits: horas utilizables.
        effect: efecto del tamaño en la recuperación.
        bond: energía de molienda.
    """

    source: ExternalSource
    limits: GrindingLimitsConfig
    effect: GrindingEffectConfig
    bond: BondConfig

    @model_validator(mode="after")
    def _feed_is_coarser(self) -> Self:
        if self.bond.feed_um <= self.limits.size_um[1]:
            raise ValueError("bond.feed_um debe superar el tamaño máximo del producto")
        return self


class GradeModelConfig(_FrozenModel):
    """Caso 1: ley de Au desde la geoquímica (tarea 7.1).

    Attributes:
        target: columna de Au de los compósitos (ppb).
        elements: columnas de los elementos que la explican (ppm).
        coverage: cobertura del rango P10–P90 (fracción).
        shap_samples: compósitos con que se calcula la importancia de cada variable.
        min_calibration: compósitos mínimos para corregir el rango de un dominio por separado.
        noticeable_gain: cambio de R² desde el que una mejora se considera real.
        buffers_m: anchos de la franja sin datos alrededor de la prueba, de menor a mayor (m).
        bias_draws: sorteos de bloques para el intervalo del sesgo.
        min_bias_blocks: bloques mínimos de un dominio para informar ese intervalo.
        rich_blocks: bloques con más metal que se miden aparte.
    """

    target: str
    elements: tuple[str, ...] = Field(min_length=1)
    coverage: float = Field(gt=0, lt=1)
    shap_samples: int = Field(ge=1)
    min_calibration: int = Field(ge=1)
    noticeable_gain: float = Field(ge=0)
    buffers_m: tuple[float, ...] = Field(min_length=1)
    bias_draws: int = Field(ge=2)
    min_bias_blocks: int = Field(ge=2)
    rich_blocks: int = Field(ge=1)

    @field_validator("buffers_m")
    @classmethod
    def _buffers_increase(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        if value[0] <= 0 or any(b <= a for a, b in pairwise(value)):
            raise ValueError("buffers_m debe tener anchos positivos, de menor a mayor")
        return value

    @model_validator(mode="after")
    def _target_is_not_a_feature(self) -> Self:
        if self.target in self.elements:
            raise ValueError("target no puede estar entre los elementos que lo explican")
        return self


class DomainModelConfig(_FrozenModel):
    """Caso 2: dominio desde la geoquímica (tarea 7.1).

    Attributes:
        max_logged_probability: probabilidad máxima del dominio logueado para avisar (fracción).
        min_other_probability: probabilidad mínima del otro dominio para avisar (fracción).
        min_run_m: largo mínimo del tramo que se informa (m).
    """

    max_logged_probability: float = Field(gt=0, lt=1)
    min_other_probability: float = Field(gt=0, lt=1)
    min_run_m: float = Field(gt=0)

    @model_validator(mode="after")
    def _contradicts(self) -> Self:
        if self.min_other_probability <= self.max_logged_probability:
            raise ValueError("min_other_probability debe superar max_logged_probability")
        return self


class AnomalyConfig(_FrozenModel):
    """Caso 3: ensayos anómalos (tarea 7.1).

    Attributes:
        elements: columnas de `intervals_merged` (Au en ppb; el resto en ppm).
        neighbors: muestras vecinas a cada lado, en el mismo sondaje.
        trees: árboles del Isolation Forest.
        samples_per_tree: muestras al azar por árbol.
        review_share: parte de las muestras que se entrega para revisar (fracción).
        injected_share: parte de las muestras que se altera para medir la detección (fracción).
        min_scale: dispersión mínima de un elemento (log10).
        repeats: sorteos de errores que se promedian.
    """

    elements: tuple[str, ...]
    neighbors: int = Field(ge=1)
    trees: int = Field(ge=1)
    samples_per_tree: int = Field(ge=2)
    review_share: float = Field(gt=0, lt=1)
    injected_share: float = Field(gt=0, le=0.5)
    min_scale: float = Field(gt=0)
    repeats: int = Field(ge=1)

    @model_validator(mode="after")
    def _can_inject(self) -> Self:
        if not {"au_ppb", "as_ppm", "cu_ppm"} <= set(self.elements):
            raise ValueError("los elementos deben incluir au_ppb, as_ppm y cu_ppm")
        return self


class RegistryConfig(_FrozenModel):
    """Registro de experimentos y modelo que sirve la API (tarea 7.2, ADR-034).

    Attributes:
        experiment: nombre del experimento en MLflow.
        model: nombre del modelo registrado.
        alias: alias de la versión que sirve la API.
        refresh_s: cada cuánto la API revisa si cambió la versión (s).
    """

    experiment: str = Field(min_length=1)
    model: str = Field(min_length=1)
    alias: str = Field(min_length=1)
    refresh_s: float = Field(ge=0)


class MlConfig(_FrozenModel):
    """Casos de machine learning (`configs/ml.yaml`, tarea 7.1, ADR-012 y ADR-032).

    Attributes:
        log_floor: piso antes del logaritmo (unidad del elemento).
        cv: grupos de la validación cruzada.
        model: parámetros de LightGBM.
        grade: caso 1, ley de Au.
        domain: caso 2, dominio.
        anomaly: caso 3, ensayos anómalos.
        registry: registro en MLflow y modelo que sirve la API.
    """

    log_floor: float = Field(gt=0)
    cv: CrossValidationConfig
    model: BoostingConfig
    grade: GradeModelConfig
    domain: DomainModelConfig
    anomaly: AnomalyConfig
    registry: RegistryConfig


def load_project_config(path: Path) -> ProjectConfig:
    """Carga `configs/project.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Configuración global validada e inmutable.
    """
    return ProjectConfig.from_yaml(path)


def load_ingest_config(path: Path) -> IngestConfig:
    """Carga `configs/ingest.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Configuración de ingesta validada e inmutable.
    """
    return IngestConfig.model_validate(_read_yaml_mapping(path))


def load_silver_config(path: Path) -> SilverConfig:
    """Carga `configs/silver.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Configuración de silver validada e inmutable.
    """
    return SilverConfig.model_validate(_read_yaml_mapping(path))


def load_eda_config(path: Path) -> EdaConfig:
    """Carga `configs/eda.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Configuración de la EDA validada e inmutable.
    """
    return EdaConfig.model_validate(_read_yaml_mapping(path))


def load_contrast_config(path: Path) -> ContrastConfig:
    """Carga `configs/contrast.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Configuración del contraste validada e inmutable.
    """
    return ContrastConfig.model_validate(_read_yaml_mapping(path))


def load_domains_config(path: Path) -> DomainsConfig:
    """Carga `configs/domains.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Dominios de estimación y parámetros de contactos, validados e inmutables.
    """
    return DomainsConfig.model_validate(_read_yaml_mapping(path))


def load_solids_config(path: Path) -> SolidsConfig:
    """Carga `configs/solids.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Parámetros del modelamiento implícito, validados e inmutables.
    """
    return SolidsConfig.model_validate(_read_yaml_mapping(path))


def load_composites_config(path: Path) -> CompositesConfig:
    """Carga `configs/composites.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Parámetros de los compósitos, validados e inmutables.
    """
    return CompositesConfig.model_validate(_read_yaml_mapping(path))


def load_variography_config(path: Path) -> VariographyConfig:
    """Carga `configs/variography.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Parámetros de la variografía, validados e inmutables.
    """
    return VariographyConfig.model_validate(_read_yaml_mapping(path))


def load_kriging_config(path: Path) -> KrigingConfig:
    """Carga `configs/kriging.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Parámetros del modelo de bloques y del kriging, validados e inmutables.
    """
    return KrigingConfig.model_validate(_read_yaml_mapping(path))


def load_validation_config(path: Path) -> ValidationConfig:
    """Carga `configs/validation.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Parámetros de la validación del modelo, validados e inmutables.
    """
    return ValidationConfig.model_validate(_read_yaml_mapping(path))


def load_ik_config(path: Path) -> IkConfig:
    """Carga `configs/ik.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Parámetros del kriging de indicadores, validados e inmutables.
    """
    return IkConfig.model_validate(_read_yaml_mapping(path))


def load_sgs_config(path: Path) -> SgsConfig:
    """Carga `configs/sgs.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Parámetros de la simulación, validados e inmutables.
    """
    return SgsConfig.model_validate(_read_yaml_mapping(path))


def load_densities_config(path: Path) -> DensitiesConfig:
    """Carga `configs/densities.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Densidades por dominio, validadas e inmutables.
    """
    return DensitiesConfig.model_validate(_read_yaml_mapping(path))


def load_resources_config(path: Path) -> ResourcesConfig:
    """Carga `configs/resources.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Parámetros de clasificación y curvas, validados e inmutables.
    """
    return ResourcesConfig.model_validate(_read_yaml_mapping(path))


def load_geomet_config(path: Path) -> GeometConfig:
    """Carga `configs/geomet.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Parámetros geometalúrgicos, validados e inmutables.
    """
    return GeometConfig.model_validate(_read_yaml_mapping(path))


def load_economics_config(path: Path) -> EconomicsConfig:
    """Carga `configs/economics.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Parámetros económicos y del rajo, validados e inmutables.
    """
    return EconomicsConfig.model_validate(_read_yaml_mapping(path))


def load_prices_config(path: Path) -> PricesConfig:
    """Carga `configs/prices.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Fuentes, avisos y programación de los precios, validados e inmutables.
    """
    return PricesConfig.model_validate(_read_yaml_mapping(path))


def load_plant_config(path: Path) -> PlantConfig:
    """Lee `configs/plant.yaml`.

    Args:
        path: ruta del archivo YAML.

    Returns:
        Configuración validada.
    """
    return PlantConfig.model_validate(_read_yaml_mapping(path))


def load_grinding_config(path: Path) -> GrindingConfig:
    """Lee `configs/grinding.yaml`.

    Args:
        path: ruta del archivo YAML.

    Returns:
        Configuración validada.
    """
    return GrindingConfig.model_validate(_read_yaml_mapping(path))


def load_ml_config(path: Path) -> MlConfig:
    """Carga `configs/ml.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Parámetros de los casos de ML, validados e inmutables.
    """
    return MlConfig.model_validate(_read_yaml_mapping(path))


def load_api_config(path: Path) -> ApiConfig:
    """Carga `configs/api.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Límites de la API de datos, validados e inmutables.
    """
    return ApiConfig.model_validate(_read_yaml_mapping(path))


def load_sources_config(path: Path) -> SourcesConfig:
    """Carga `configs/sources.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Fuentes de los supuestos, validadas e inmutables.
    """
    return SourcesConfig.model_validate(_read_yaml_mapping(path))


def load_mine_plan_config(path: Path) -> MinePlanConfig:
    """Carga `configs/mine_plan.yaml`.

    Args:
        path: ruta al archivo YAML.

    Returns:
        Parámetros del plan minero y del VAN, validados e inmutables.
    """
    return MinePlanConfig.model_validate(_read_yaml_mapping(path))


def find_project_root(start: Path, marker: str = "pyproject.toml") -> Path:
    """Busca hacia arriba el primer directorio que contiene `marker`.

    Args:
        start: directorio (o archivo) desde donde empezar a buscar.
        marker: nombre del archivo que identifica la raíz del repo.

    Returns:
        Ruta absoluta de la raíz del repositorio.

    Raises:
        FileNotFoundError: si ningún ancestro contiene `marker`.
    """
    current = start.resolve()
    for candidate in (current, *current.parents):
        if (candidate / marker).is_file():
            return candidate
    msg = f"no se encontró {marker} en {current} ni en sus ancestros"
    raise FileNotFoundError(msg)
