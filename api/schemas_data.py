"""Contrato de los datos: sondajes, bloques, recursos y economía (tarea 8.1)."""

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from minetwin.config import ValueUnit

BlockField = Literal[
    "au_ok",
    "au_sgs",
    "p10",
    "p50",
    "p90",
    "prob_above",
    "as_ppm",
    "recovery",
    "margin_usd_t",
]
Amount = Annotated[float, Field(allow_inf_nan=False)]
Scenario = Literal["ok", "sgs", "ok_as", "sgs_as"]


class Paged(BaseModel):
    """Datos de la paginación."""

    total: int = Field(description="Filas que cumplen el filtro.")
    limit: int
    offset: int


class Collar(BaseModel):
    """Sondaje."""

    hole_id: str
    campaign: int | None = Field(description="Año.")
    hole_type: str | None
    x: float = Field(description="Este, grilla local (m).")
    y: float = Field(description="Norte, grilla local (m).")
    z: float = Field(description="Cota (msnm).")
    max_depth_m: float | None
    au_gpt: float | None = Field(description="Au medio ponderado por largo (g/t).")
    main_domain: str | None = Field(description="Dominio registrado con más metros.")


class CollarPage(Paged):
    """Página de sondajes."""

    items: list[Collar]


class Station(BaseModel):
    """Punto de la traza."""

    depth_m: float
    azimuth_deg: float | None = Field(description="0–360, horario desde el Norte.")
    dip_deg: float | None = Field(description="Negativo hacia abajo.")
    x: float
    y: float
    z: float


class Trace(BaseModel):
    """Traza desurveyada."""

    hole_id: str
    points: list[Station]


class Interval(BaseModel):
    """Tramo de ensayo y litología."""

    depth_from_m: float
    depth_to_m: float
    sample_id: str | None
    au_gpt: float | None
    au_below_dl: bool | None = Field(description="Au bajo el límite de detección.")
    ag_ppm: float | None
    as_ppm: float | None
    cu_ppm: float | None
    zn_ppm: float | None
    rock_type: str | None
    domain: str | None = Field(description="Dominio registrado.")


class HoleDetail(BaseModel):
    """Collar, traza e intervalos."""

    collar: Collar
    survey: list[Station]
    intervals: list[Interval]


class Composite(BaseModel):
    """Compósito del soporte de estimación."""

    hole_id: str
    domain: str = Field(description="Dominio de estimación.")
    depth_from_m: float
    depth_to_m: float
    x: float
    y: float
    z: float
    au_gpt: float | None = Field(description="Au sin tope (g/t).")
    au_capped_gpt: float | None = Field(description="Au con tope (g/t).")
    ag_ppm: float | None
    as_ppm: float | None
    cu_ppm: float | None
    zn_ppm: float | None


class CompositePage(Paged):
    """Página de compósitos."""

    items: list[Composite]


class VariogramRef(BaseModel):
    """Variograma disponible."""

    domain: str
    variable: str = Field(description="`_ns`: normal score.")
    samples: int


class VariogramPoint(BaseModel):
    """Punto del variograma experimental."""

    direction: str
    lag: int
    distance_m: float | None
    gamma: float | None = Field(description="Semivarianza (unidad de la variable al cuadrado).")
    pairs: int


class Variogram(VariogramRef):
    """Modelo ajustado y variograma experimental."""

    variance: float
    model: dict[str, Any] = Field(description="Pepita, ángulos (°) y estructuras (rangos en m).")
    experimental: list[VariogramPoint]


class DomainBlocks(BaseModel):
    """Bloques de un dominio."""

    domain: str
    blocks: int
    estimated_blocks: int
    volume_m3: float
    composites: int
    declustered_au_gpt: float | None = Field(description="Media desagrupada de los compósitos.")
    au_ok_gpt: float | None = Field(description="Media del kriging ordinario.")


class BlockModelSummary(BaseModel):
    """Extensión del modelo (centros de bloque, m) y resumen por dominio."""

    blocks: int
    x_min: float | None
    x_max: float | None
    y_min: float | None
    y_max: float | None
    z_min: float | None
    z_max: float | None
    fields: dict[str, str] = Field(description="Campos que se pueden pedir y su unidad.")
    domains: list[DomainBlocks]


class Slice(BaseModel):
    """Corte del modelo por columnas: el elemento n de cada lista es el mismo bloque."""

    field: str
    unit: str
    cutoff: float | None


class Bench(Slice):
    """Banco: vista en planta."""

    z: float = Field(description="Centro del banco (msnm), el más cercano al pedido.")
    x: list[float]
    y: list[float]
    domain: list[str]
    value: list[float]


class Section(Slice):
    """Sección vertical."""

    axis: Literal["x", "y"]
    at: float = Field(description="Centro del plano de bloques (m), el más cercano al pedido.")
    across: list[float] = Field(description="Norte si `axis` es x; Este si es y (m).")
    z: list[float]
    domain: list[str]
    value: list[float]


class Resource(BaseModel):
    """Recursos sobre una ley de corte; percentiles de la simulación y valor del kriging."""

    domain: str
    category: str
    cutoff_gpt: float
    tonnes_p10: float | None
    tonnes_p50: float | None
    tonnes_p90: float | None
    tonnes_ok: float | None
    grade_gpt_p10: float | None
    grade_gpt_p50: float | None
    grade_gpt_p90: float | None
    grade_gpt_ok: float | None
    ounces_p10: float | None
    ounces_p50: float | None
    ounces_p90: float | None
    ounces_ok: float | None


class Resources(BaseModel):
    """Recursos."""

    disclaimer: str
    items: list[Resource]


class NpvBin(BaseModel):
    """Intervalo del histograma del VAN."""

    risk: str = Field(description="`total`, o solo por ley (`grade`) o por precio (`price`).")
    low_usd: float
    high_usd: float
    share: float = Field(description="Fracción de los casos.")


class NpvDistribution(BaseModel):
    """Plan de un escenario y distribución de su VAN, después de impuestos."""

    disclaimer: str
    scenario: Scenario
    npv_usd: float
    npv_p10_usd: float
    npv_p50_usd: float
    npv_p90_usd: float
    negative_share: float = Field(description="Fracción de los casos con VAN negativo.")
    npv_pretax_usd: float = Field(description="Sin royalty minero ni impuesto a la renta.")
    irr: float | None
    ore_t: float
    total_t: float
    operating_years: float
    bins: list[NpvBin]


class CaseRequest(BaseModel):
    """Supuestos que cambian; los demás quedan en su valor vigente (`configs/`)."""

    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"example": {"price_usd_oz": 3500, "cost_factor": 1.1}}
    )

    price_usd_oz: Amount | None = Field(None, description="Precio del Au (USD/oz).")
    cost_factor: Amount | None = Field(None, description="Factor sobre los costos de operación.")
    capex_factor: Amount | None = Field(None, description="Factor sobre la inversión inicial.")
    discount_rate: Amount | None = Field(None, description="Tasa de descuento anual (fracción).")
    plant_mt_y: Amount | None = Field(None, description="Capacidad de planta (Mt/año).")
    mining_mt_y: Amount | None = Field(None, description="Capacidad de mina (Mt/año).")
    max_benches_y: int | None = Field(None, description="Bancos por fase y año.")
    metal_factor: Amount | None = Field(
        None, description="Factor sobre el oro que se vende: ley y recuperación."
    )


class CaseYear(BaseModel):
    """Un año del plan."""

    year: int = Field(description="1 = primer gasto.")
    rock_t: float
    ore_t: float
    # Las partidas son nulas en los casos guardados por versiones anteriores.
    sales_usd: float | None = Field(
        None, description="Ventas, netas de los cargos de la fundición."
    )
    costs_usd: float | None = Field(None, description="Operación, sostenimiento y cierre.")
    capex_usd: float | None = Field(None, description="Inversión inicial.")
    private_royalty_usd: float | None = None
    taxes_usd: float | None = Field(None, description="Royalty minero e impuesto a la renta.")
    cash_usd: float = Field(description="Flujo después de impuestos.")
    cumulative_npv_usd: float


class PresentValue(BaseModel):
    """Partidas del VAN, descontadas (USD): ventas menos las demás da el VAN."""

    sales_usd: float
    costs_usd: float
    capex_usd: float
    private_royalty_usd: float
    taxes_usd: float


class CaseResult(BaseModel):
    """Plan de mayor VAN con los supuestos pedidos."""

    feasible: bool = Field(description="Falso si no hay mineral que pague la planta.")
    npv_usd: float | None = Field(None, description="VAN después de impuestos.")
    npv_pretax_usd: float | None = Field(
        None, description="VAN del mismo plan sin royalty minero ni impuesto a la renta."
    )
    taxes_usd: float | None = Field(
        None, description="Royalty minero e impuesto a la renta de toda la vida, sin descontar."
    )
    present_value: PresentValue | None = None
    irr: float | None = None
    payback_years: float | None = None
    operating_years: float | None = None
    revenue_factor: float | None = Field(
        None, description="Rajo final: factor sobre el precio vigente, no sobre el del caso."
    )
    largest_pit: bool | None = Field(
        None,
        description="El plan usa el rajo más grande calculado. Con un precio mayor que el vigente "
        "podría convenir uno más grande, y el VAN queda corto.",
    )
    phases: int | None = None
    ore_t: float | None = None
    total_t: float | None = None
    years: list[CaseYear] = []


class EconomicsRun(BaseModel):
    """Estado de un caso económico."""

    disclaimer: str
    id: UUID
    status: Literal["queued", "running", "done", "failed"]
    params: dict[str, float] = Field(description="Supuestos completos, con los vigentes.")
    created_at: datetime
    finished_at: datetime | None
    result: CaseResult | None
    error: str | None


class LeverRef(BaseModel):
    """Control del simulador."""

    name: str = Field(description="Campo de `POST /economics/run`.")
    label: str
    unit: ValueUnit
    help: str
    value: float = Field(description="Valor del caso vigente.")
    min: float
    max: float
    step: float
    assumption: str = Field(description="`key` del supuesto que explica su valor.")


class DocumentRef(BaseModel):
    """Documento público citado."""

    name: str
    url: str


class AssumptionRef(BaseModel):
    """Supuesto con su valor vigente y su fuente."""

    key: str
    group: str
    label: str
    unit: ValueUnit
    kind: Literal["ley", "referencia", "supuesto"]
    value: float
    note: str
    document: DocumentRef | None = Field(description="Nulo si el supuesto no tiene fuente.")


class LastPrice(BaseModel):
    """Último precio mensual del oro (Banco Mundial)."""

    month: str = Field(description="AAAA-MM.")
    price_usd_oz: float


class Assumptions(BaseModel):
    """Supuestos económicos y su origen."""

    disclaimer: str
    last_price: LastPrice | None
    levers: list[LeverRef]
    assumptions: list[AssumptionRef]


class SceneLayer(BaseModel):
    """Capa binaria de la escena, en `GET /scene/{layer}`."""

    rows: int
    version: str = Field(description="Huella del contenido; es el `ETag` del archivo.")


class PlanFacts(BaseModel):
    """Plan minero en cifras."""

    ore_t: float
    au_gpt: float
    strip_ratio: float = Field(description="Toneladas de estéril por tonelada de mineral.")
    operating_years: float


class SceneFacts(BaseModel):
    """Cifras del recorrido."""

    holes: int = Field(description="Sondajes del proyecto.")
    holes_used: int = Field(description="Sondajes que entran a la estimación.")
    holes_shown: int = Field(description="Los que además caen dentro de la vista.")
    metres: float = Field(description="Metros perforados.")
    grade_gpt: dict[str, float] = Field(description="Au medio de cada dominio (g/t).")
    cutoff_gpt: float = Field(description="Ley de corte de las celdas y de `ounces` (g/t).")
    ounces: dict[str, float] = Field(description="Onzas clasificadas: `p10`, `p50` y `p90`.")
    inferred_share: float = Field(
        description="Parte de las onzas que es recurso Inferido (fracción)."
    )
    plan: PlanFacts
    pit_years: list[int] = Field(
        description="Años en que se mueve roca; cada uno, una columna de la capa `pit_years`."
    )


class SceneInfo(BaseModel):
    """Escena 3D del yacimiento."""

    disclaimer: str
    origin: tuple[float, float, float] = Field(
        description="Este, norte (m) y cota (msnm) del cero."
    )
    bounds: tuple[tuple[float, float], tuple[float, float], tuple[float, float]] = Field(
        description="Extensión en cada eje, desde el origen (m)."
    )
    grid: tuple[int, int] = Field(description="Nodos de `surface` en este y en norte.")
    solids: list[str] = Field(description="Dominios con sólido.")
    domains: list[str] = Field(
        description="Dominios del modelo; la posición es su código en la capa `model`."
    )
    layers: dict[str, SceneLayer]
    facts: SceneFacts


class StructureView(BaseModel):
    """Estructura esférica del modelo."""

    sill: float
    range_major_m: float
    range_minor_m: float
    range_vertical_m: float


class VariographyMaps(BaseModel):
    """Mapas por plano. Fila: dos coordenadas de la separación (m), γ y pares."""

    horizontal: list[tuple[float, float, float, float]] = Field(description="Este y norte.")
    mayor: list[tuple[float, float, float, float]] = Field(description="Eje mayor y altura.")
    menor: list[tuple[float, float, float, float]] = Field(description="Eje menor y altura.")


class GradeModel(BaseModel):
    """Modelo de la ley, el que usa el kriging: mismos alcances, otra pepita y otras mesetas."""

    nugget: float
    structures: list[StructureView]


class DomainVariographyView(BaseModel):
    """Variografía de un dominio, sobre leyes en escala normal (γ sin unidad)."""

    domain: str
    n: int = Field(description="Compósitos.")
    variance: float
    azimuth_deg: float = Field(description="Eje mayor, desde el norte.")
    nugget: float
    structures: list[StructureView]
    grade: GradeModel
    center: tuple[float, float, float] = Field(description="Este, norte (m) y cota (msnm).")
    min_pairs: int = Field(description="Pares mínimos de cada clase y celda.")
    directions: dict[str, list[tuple[float, float, float]]] = Field(
        description="Azimut (°) → distancia media (m), γ y pares."
    )
    vertical: list[tuple[float, float, float]]
    scores: dict[str, float] = Field(description="Azimut (°) → γ medio con que se eligió el eje.")
    maps: VariographyMaps


class Variography(BaseModel):
    """Variografía de los dominios con modelo."""

    disclaimer: str
    covered_m: float = Field(description="Separación máxima de los pares (m).")
    cell_m: float = Field(description="Lado de las celdas de los mapas (m).")
    range_limit_m: float = Field(
        description="Tope del ajuste (m): un alcance igual al tope no es un resultado."
    )
    items: list[DomainVariographyView]


class R2Score(BaseModel):
    """R² de un modelo según lo que se deja fuera: media y rango entre repartos."""

    model: str
    scheme: str = Field(description="`random`, `hole`, `pad` (plataforma) o `block`.")
    mean: float
    low: float
    high: float


class FarScore(BaseModel):
    """R² con una franja sin datos alrededor de lo que se predice."""

    buffer_m: float
    r2: float
    control: float = Field(description="R² al quitar la misma cantidad de datos al azar.")


class FeatureWeight(BaseModel):
    """Factor medio por el que una variable sube o baja la ley (1 = nada)."""

    feature: str
    factor: float


class PredictedHole(BaseModel):
    """Sondaje predicho sin haberlo visto."""

    hole_id: str
    rows: list[tuple[float, float, float, float, float, float]] = Field(
        description="Desde y hasta (m); Au ensayado, P10, P50 y P90 (g/t)."
    )


class DomainScore(BaseModel):
    """Acierto del tipo de roca según lo que se deja fuera (fracciones)."""

    scheme: str
    accuracy: float
    balanced_accuracy: float = Field(description="Promedio por tipo de roca.")


class ConfusionCell(BaseModel):
    """Compósitos registrados como una roca y predichos como otra."""

    logged: str
    predicted: str
    n: int
    share: float = Field(description="Fracción de los registrados como `logged`.")


class ReviewInterval(BaseModel):
    """Tramo donde la geoquímica contradice el registro."""

    hole_id: str
    depth_from: float
    depth_to: float
    length_m: float
    logged: str
    predicted: str
    probability: float


class ErrorDetection(BaseModel):
    """Errores inyectados que se encuentran al revisar los ensayos más raros."""

    error: str
    recall: float
    auc: float


class RareAssay(BaseModel):
    """Ensayo muy distinto de sus vecinos. Raro no es erróneo."""

    hole_id: str
    depth_from: float
    domain: str
    element: str
    times_neighbors: float
    au_gpt: float | None
    as_ppm: float | None


class MlView(BaseModel):
    """Resultados de machine learning sobre los sondajes."""

    disclaimer: str
    models: dict[str, str]
    block_m: float = Field(description="Lado del bloque que se deja fuera (m).")
    r2: list[R2Score]
    far: list[FarScore]
    coverage: float = Field(description="Ensayos dentro del rango P10-P90 (fracción).")
    spread: float = Field(description="Cuántas veces P10 es P90, en la mediana.")
    importance: list[FeatureWeight]
    holes: list[PredictedHole]
    domain_accuracy: list[DomainScore]
    confusion: list[ConfusionCell]
    review: list[ReviewInterval]
    review_share: float = Field(description="Parte de los ensayos que se revisa (fracción).")
    detection: list[ErrorDetection]
    rare: list[RareAssay]


class PlantModel(BaseModel):
    """Acierto de un modelo de sílice."""

    model: str
    name: str
    r2: float
    mae: float = Field(description="Error medio absoluto (% de sílice).")


class PlantDelay(BaseModel):
    """R² según lo que demora el laboratorio."""

    delay_h: int
    model: float
    last: float = Field(description="Repetir el último ensayo.")


class PlantMonth(BaseModel):
    """Resultados de un mes de prueba."""

    month: str
    n: int
    silica: float
    rmse: float
    rmse_last: float
    coverage: float


class PlantDrift(BaseModel):
    """Sensores que difieren con fuerza del entrenamiento, por mes (mínimo y máximo)."""

    sensors: int
    test: tuple[int, int] | None
    control: tuple[int, int] | None = Field(description="Un mes de entrenamiento contra los otros.")
    new: list[str] = Field(description="Estables en el entrenamiento, y después no.")


class PlantView(BaseModel):
    """Sensor virtual de sílice, con datos públicos de una planta de hierro."""

    disclaimer: str
    source: str
    delay_h: int = Field(description="Demora supuesta del laboratorio (h).")
    hours: list[tuple[int, float | None, float | None, float | None, float | None, bool]] = Field(
        description="Hora (ms), sílice, predicción, P10 y P90 (%), y si el ensayo es válido."
    )
    models: list[PlantModel]
    leaks: list[PlantModel] = Field(description="Trampas: usan información que no se tendría.")
    delays: list[PlantDelay]
    coverage: float
    tested: int
    monthly: list[PlantMonth]
    drift: PlantDrift


class SizeEffect(BaseModel):
    """Cambio de la recuperación al moler más fino (puntos de %), con su intervalo."""

    effect: float
    low: float
    high: float


class SizeReading(SizeEffect):
    """El mismo cambio según qué horas se comparan."""

    reading: Literal["raw", "month", "week", "main", "day"] = Field(
        description="`raw`, todas juntas; `main`, misma semana con igual ley, tonelaje y sólidos."
    )


class SizeLag(SizeEffect):
    """Comparación principal con la recuperación de horas después."""

    lag_h: int


class SizeBin(BaseModel):
    """Medianas de un grupo de horas."""

    size_um: float
    recovery: float = Field(description="Recuperación (%).")


class SizeBins(BaseModel):
    """Cinco grupos de igual cantidad de horas, del más fino al más grueso."""

    raw: list[SizeBin]
    main: list[SizeBin]


class GrindingTarget(BaseModel):
    """Qué pasa al llevar la molienda a otro tamaño."""

    step: int = Field(description="Cambio del tamaño (%); negativo es más fino.")
    size_um: float
    extra_kwh_t: float = Field(description="Energía adicional según Bond (kWh/t).")
    throughput_change: float = Field(description="Tonelaje a plena potencia (fracción).")
    recovery_gain: float = Field(description="Recuperación (puntos de %).")
    recovery_low: float
    recovery_high: float
    gold_full: float = Field(description="Oro por hora a plena potencia (fracción).")
    gold_spare: float = Field(description="Oro por hora si sobra potencia (fracción).")
    breakeven_gpt: float | None = Field(
        description="Ley (g/t) en que el oro y la energía se compensan: más fino conviene sobre "
        "ella, y más grueso, bajo ella."
    )


class GrindingView(BaseModel):
    """Molienda y recuperación, con el registro público de una planta de oro."""

    disclaimer: str
    source: str
    hours: int
    weeks: int
    finer: float = Field(description="Reducción del tamaño de `effects` y `lags` (fracción).")
    coverage: float
    size_um: float = Field(description="Tamaño mediano (µm).")
    recovery: float = Field(description="Recuperación mediana (%).")
    effects: list[SizeReading]
    lags: list[SizeLag]
    bins: SizeBins
    work_index: float = Field(description="Índice de trabajo supuesto (kWh/t).")
    feed_um: float = Field(description="F80 supuesto (µm).")
    energy_usd_kwh: float
    gold_usd_oz: float
    targets: list[GrindingTarget]


class RockGrades(BaseModel):
    """Leyes de un tipo de roca (g/t), ponderadas por largo."""

    domain: str
    n: int
    metres: float
    mean_gpt: float
    cv: float
    p10_gpt: float
    p25_gpt: float
    p50_gpt: float
    p75_gpt: float
    p90_gpt: float
    max_gpt: float


class ContactPoint(BaseModel):
    """Ley media a una distancia del contacto."""

    domain: str
    distance_m: float = Field(description="Negativa a un lado, positiva al otro.")
    au_gpt: float
    metres: float


class Contact(BaseModel):
    """Contacto entre dos tipos de roca."""

    pair: str
    domain_a: str
    domain_b: str
    n_contacts: int
    kind: str = Field(description="`duro` si la ley salta; `blando` si cambia de a poco.")
    near_a_gpt: float
    near_b_gpt: float
    far_a_gpt: float
    far_b_gpt: float
    profile: list[ContactPoint]


class RocksView(BaseModel):
    """Leyes por tipo de roca y contactos."""

    disclaimer: str
    rocks: list[RockGrades]
    contacts: list[Contact]


class GlobalBias(BaseModel):
    """Ley media del kriging frente al vecino más cercano (g/t) y su diferencia (fracción)."""

    domain: str
    ok_mean: float
    nn_mean: float
    difference: float
    difference_low: float = Field(description="Percentil 5 por muestreo.")
    difference_high: float = Field(description="Percentil 95 por muestreo.")


class Skill(BaseModel):
    """Error cuadrático que el kriging evita frente a usar la media (fracción)."""

    domain: str
    scheme: str = Field(description="Qué se esconde: `hole` o `pad` (plataforma).")
    n: int
    skill: float


class SwathBand(BaseModel):
    """Leyes medias de una franja (g/t)."""

    domain: str
    axis: str
    band_center: float
    blocks: int
    ok_mean: float
    nn_mean: float
    composite_mean: float | None


class SimulationCheck(BaseModel):
    """Control de la simulación en escala normal: se espera media 0 y varianza 1."""

    domain: str
    realizations: int
    ns_mean: float
    ns_variance: float
    variogram_error: float


class ValidationView(BaseModel):
    """Comprobaciones de la estimación."""

    disclaimer: str
    bias: list[GlobalBias]
    skill: list[Skill]
    swaths: list[SwathBand]
    simulation: list[SimulationCheck]


class CurvePoint(BaseModel):
    """Material clasificado sobre una ley de corte. `ok`: kriging; `p10` a `p90`: simulación."""

    domain: str
    cutoff_gpt: float
    tonnes_p10: float
    tonnes_p50: float
    tonnes_p90: float
    tonnes_ok: float
    grade_gpt_p10: float | None
    grade_gpt_p50: float | None
    grade_gpt_p90: float | None
    grade_gpt_ok: float | None
    ounces_p10: float
    ounces_p50: float
    ounces_p90: float
    ounces_ok: float


class CategoryPoint(BaseModel):
    """Material de una categoría sobre una ley de corte (P50)."""

    category: str
    cutoff_gpt: float
    tonnes_p50: float
    ounces_p50: float


class ArsenicBin(BaseModel):
    """Onzas según el arsénico del material (ppm)."""

    as_from_ppm: float
    as_to_ppm: float | None
    ounces: float
    recovered_ounces: float


class RecoveryPoint(BaseModel):
    """Onzas recuperables sobre una ley de corte."""

    cutoff_gpt: float
    recovered_ounces_ok: float
    recovery_ok: float | None


class RecoverySlope(BaseModel):
    """Onzas recuperables si la recuperación cayera a otro ritmo con el arsénico."""

    slope_per_decade: float
    current: bool
    recovered_ounces_ok: float


class ResourcesView(BaseModel):
    """Recursos según la ley de corte."""

    disclaimer: str
    cutoff_gpt: float
    curve: list[CurvePoint]
    categories: list[CategoryPoint]
    arsenic: list[ArsenicBin]
    recovery: list[RecoveryPoint]
    slopes: list[RecoverySlope]


class NestedPit(BaseModel):
    """Rajo óptimo con un precio del oro multiplicado por un factor."""

    revenue_factor: float
    price_usd_oz: float
    total_t: float
    ore_t: float
    strip_ratio: float
    recovered_ounces: float
    value_usd: float = Field(description="Sin descontar ni restar la inversión.")
    npv_plan_usd: float | None = Field(description="VAN del mejor plan con ese rajo final.")
    phase: int = Field(description="Fase del plan elegido que termina en este rajo; 0 si ninguna.")


class MineYear(BaseModel):
    """Movimiento de un año del plan."""

    year: int
    stage: str
    rock_t: float
    ore_t: float
    au_gpt: float | None
    recovered_ounces: float
    recovered_ounces_p10: float
    recovered_ounces_p90: float
    cash_usd: float = Field(description="Flujo del año después de impuestos.")
    cumulative_npv_usd: float = Field(description="Flujos acumulados, descontados.")


class MineScenario(BaseModel):
    """Rajo óptimo sin descontar (`_pit`) y plan elegido (`_plan`) de un escenario."""

    scenario: str
    total_t: float
    ore_t_pit: float
    value_usd: float
    max_depth_m: float
    ore_t_plan: float
    recovered_ounces: float
    npv_usd: float
    irr: float | None
    negative_share: float = Field(description="Casos con VAN negativo, por ley y precio.")
    npv_grade_p50_usd: float = Field(description="VAN central con las leyes simuladas.")


class MineView(BaseModel):
    """Rajo y plan minero."""

    disclaimer: str
    nested: list[NestedPit]
    years: list[MineYear]
    scenarios: list[MineScenario]


class PriceCheck(BaseModel):
    """Diferencia relativa entre las dos fuentes, en valor absoluto."""

    months: int
    first: str
    last: str
    median: float
    worst: float
    worst_month: str


class PriceSource(BaseModel):
    """Fuente de precios."""

    name: str
    role: str
    citation: str
    url: str


class PricesView(BaseModel):
    """Precio del oro (USD/oz, nominal)."""

    disclaimer: str
    base_usd_oz: float
    months: list[tuple[str, float]]
    means: dict[str, float]
    check: PriceCheck
    sources: list[PriceSource]
