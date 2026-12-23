"""Contrato de entrada y salida de la API (Pydantic v2)."""

from datetime import datetime
from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Field

MAX_SAMPLES: Final = 1000
"""Muestras por llamada. [SUPUESTO: un sondaje completo cabe varias veces.]"""

Grade = Annotated[float | None, Field(ge=0, allow_inf_nan=False)]


class Sample(BaseModel):
    """Una muestra con su geoquímica."""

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

    domain: str = Field(description="Dominio de estimación; `/ml/models` lista los conocidos.")
    rock_type: str | None = Field(default=None, description="Código de roca logueado.")
    ag_ppm: Grade = Field(default=None, description="Ag (ppm).")
    as_ppm: Grade = Field(default=None, description="As (ppm).")
    cu_ppm: Grade = Field(default=None, description="Cu (ppm).")
    zn_ppm: Grade = Field(default=None, description="Zn (ppm).")


class PredictRequest(BaseModel):
    """Muestras que se predicen."""

    model_config = ConfigDict(extra="forbid")

    samples: list[Sample] = Field(min_length=1, max_length=MAX_SAMPLES)


class ModelRef(BaseModel):
    """Versión que respondió."""

    name: str
    version: int


class Prediction(BaseModel):
    """Ley de Au de una muestra."""

    au_gpt: float = Field(description="Ley media esperada (g/t).")
    p10_gpt: float = Field(description="Límite inferior del rango (g/t).")
    p50_gpt: float = Field(description="Mediana (g/t).")
    p90_gpt: float = Field(description="Límite superior del rango (g/t).")
    domain_bias: float = Field(
        description="Sesgo de la media en ese dominio, medido en bloques que el modelo no vio "
        "(fracción; −0.12 = subestima 12 %). La predicción no lo corrige."
    )
    domain_composites: int = Field(description="Compósitos de entrenamiento del dominio.")
    warnings: list[str] = Field(description="Datos que faltan o que el modelo no conoce.")


class PredictResponse(BaseModel):
    """Predicciones, en el orden de las muestras."""

    model: ModelRef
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


class ElementRange(BaseModel):
    """Rango de un elemento en el entrenamiento (ppm)."""

    element: str
    min_ppm: float
    max_ppm: float


class DomainSummary(BaseModel):
    """Lo que se sabe del modelo en un dominio."""

    domain: str
    composites: int
    bias: float


class ServingModel(BaseModel):
    """Lo que conoce el modelo vigente."""

    version: int
    domains: list[DomainSummary]
    rock_types: list[str]
    elements: list[ElementRange]


class ModelsResponse(BaseModel):
    """Versiones registradas y detalle de la vigente."""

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
