"""Contrato de entrada y salida de la API (Pydantic v2)."""

from datetime import datetime
from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Field

MAX_SAMPLES: Final = 1000
"""Muestras por llamada. [SUPUESTO: un sondaje completo cabe varias veces.]"""

Grade = Annotated[float, Field(ge=0, allow_inf_nan=False, strict=True)]
Code = Annotated[str, Field(min_length=1, max_length=40)]


class Sample(BaseModel):
    """Una muestra con su geoquímica completa: el modelo no se validó con datos que faltan."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "domain": "BX",
                "rock_type": "MXBX",
                "ag_ppm": 0.25,
                "as_ppm": 120,
                "cu_ppm": 15,
                "zn_ppm": 40,
            }
        },
    )

    domain: Code = Field(description="Dominio de estimación; `/ml/models` lista los conocidos.")
    rock_type: Code = Field(description="Código de roca logueado, de los vistos en ese dominio.")
    ag_ppm: Grade = Field(description="Ag (ppm).")
    as_ppm: Grade = Field(description="As (ppm).")
    cu_ppm: Grade = Field(description="Cu (ppm).")
    zn_ppm: Grade = Field(description="Zn (ppm).")


class PredictRequest(BaseModel):
    """Muestras que se predicen."""

    model_config = ConfigDict(extra="forbid")

    samples: list[Sample] = Field(min_length=1, max_length=MAX_SAMPLES)


class ModelRef(BaseModel):
    """Versión que respondió."""

    name: str
    version: int


class Prediction(BaseModel):
    """Ley de Au, con tope, de una muestra."""

    au_gpt: float = Field(description="Ley media esperada (g/t).")
    p10_gpt: float = Field(description="Límite inferior del rango (g/t).")
    p50_gpt: float = Field(description="Mediana (g/t).")
    p90_gpt: float = Field(description="Límite superior del rango (g/t).")
    domain_bias: float = Field(
        description="Sesgo de la media en ese dominio, medido en bloques que el modelo no vio "
        "(fracción; −0.12 = subestima 12 %), contra el Au con tope. Es el "
        "que queda después del factor único del modelo (ADR-040)."
    )
    domain_bias_uncapped: float = Field(
        description="El mismo sesgo contra el Au sin tope (fracción): el que corresponde "
        "al completar ensayos."
    )
    domain_composites: int = Field(description="Compósitos de entrenamiento del dominio.")
    warnings: list[str] = Field(
        description="Valores fuera del rango del dominio: se usa el límite."
    )


class PredictResponse(BaseModel):
    """Predicciones, en el orden de las muestras."""

    model: ModelRef
    target: str = Field(description="Qué se predice.")
    disclaimer: str
    predictions: list[Prediction]


class ModelVersion(BaseModel):
    """Una versión del registro."""

    version: int
    served: bool = Field(description="Si es la que responde en `/ml/predict/au`.")
    created: datetime
    run_id: str
    r2_block: float | None = Field(description="R² en bloques que el modelo no vio.")
    evaluation: str = Field(
        description="Huella de datos y validación: solo se comparan versiones con la misma."
    )


class ElementSummary(BaseModel):
    """Contenido de un elemento en el entrenamiento, con tope (ppm)."""

    element: str
    min_ppm: float
    typical_ppm: float = Field(description="Mediana.")
    max_ppm: float


class DomainSummary(BaseModel):
    """Lo que se sabe del modelo en un dominio."""

    domain: str
    composites: int
    bias: float
    bias_uncapped: float
    rock_types: list[str] = Field(description="Del más al menos frecuente.")
    elements: list[ElementSummary]


class ServingModel(BaseModel):
    """Lo que conoce el modelo vigente."""

    version: int
    domains: list[DomainSummary]


class ModelsResponse(BaseModel):
    """Versiones registradas y detalle de la vigente."""

    registry_available: bool = Field(
        description="Falso si MLflow no responde: la lista sale vacía y el modelo cargado sigue."
    )
    versions: list[ModelVersion]
    serving: ServingModel | None


class Health(BaseModel):
    """Estado del servicio."""

    status: str


class FieldError(BaseModel):
    """Un campo inválido."""

    field: str
    message: str


class Problem(BaseModel):
    """Error según RFC 7807 (`application/problem+json`)."""

    type: str = "about:blank"
    title: str
    status: int
    detail: str
    instance: str
    errors: list[FieldError] = []
