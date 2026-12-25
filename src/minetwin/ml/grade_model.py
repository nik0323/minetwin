"""Modelo final de ley de Au que se registra en MLflow y sirve la API (tarea 7.2, ADR-034).

Es el modelo de geoquímica y roca del caso 1, ajustado con todos los compósitos. Se guarda como
texto de LightGBM más un JSON (sin pickle) y `mlflow.pyfunc` lo carga con `_load_pyfunc`.
"""

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Self

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import MlConfig
from minetwin.ml.boosting import balance_factor, fit_mean, fit_quantile
from minetwin.ml.features import grade_features, log_elements
from minetwin.ml.grade import QUANTILES
from minetwin.utils.seeds import derive_seed

if TYPE_CHECKING:
    import lightgbm as lgb

FloatArray = NDArray[np.float64]
BOOSTERS: Final = ("mean", "p10", "p50", "p90")
EVALUATION_TAG: Final = "evaluation"
"""Etiqueta de cada versión: huella de los datos y de la validación."""
R2_TAG: Final = "r2_block"
"""Etiqueta de cada versión: R² en bloques que el modelo no vio."""
_META: Final = "model.json"


def element_symbol(column: str) -> str:
    """Símbolo del elemento de una columna: `as_ppm` → `As`."""
    return column.split("_")[0].capitalize()


@dataclass(frozen=True)
class ElementRange:
    """Contenido de un elemento en el entrenamiento, con tope (ppm)."""

    low: float
    median: float
    high: float


@dataclass(frozen=True)
class DomainInfo:
    """Lo que se sabe del modelo en un dominio.

    Attributes:
        composites: compósitos con que se entrenó.
        bias: sesgo relativo de la media en bloques que no vio, contra el Au con tope (fracción).
        bias_uncapped: lo mismo contra el Au sin tope (fracción).
        widening: ampliación del rango P10–P90 (log10 de ppb).
        rocks: códigos de roca vistos, del más al menos frecuente.
        ranges: rango de cada elemento.
    """

    composites: int
    bias: float
    bias_uncapped: float
    widening: float
    rocks: tuple[str, ...]
    ranges: Mapping[str, ElementRange]


@dataclass(frozen=True)
class GradeModel:
    """Modelo de ley de Au (con tope) desde Ag, As, Cu, Zn, roca y dominio.

    Attributes:
        boosters: modelo de la media (ppb) y de cada cuantil (log10 de ppb), por nombre.
        elements: columnas de los elementos (ppm), en el orden del modelo.
        rocks: códigos de roca, en el orden de las categorías del modelo.
        domains: dominios conocidos, en el orden de las categorías del modelo.
        floor: piso antes del logaritmo (ppm).
        factor: multiplica la media para conservar la del entrenamiento (`balance_factor`).
    """

    boosters: "Mapping[str, lgb.Booster]"
    elements: tuple[str, ...]
    rocks: tuple[str, ...]
    domains: Mapping[str, DomainInfo]
    floor: float
    factor: float = 1.0

    def _check(self, samples: pd.DataFrame) -> None:
        """Rechaza lo que no se validó: datos que faltan, dominios o rocas que no se vieron."""
        absent = [str(c) for c in samples.columns if samples[c].isna().any()]
        if absent:
            raise ValueError(f"faltan datos en {', '.join(absent)}: el modelo los necesita todos")
        unknown = sorted(set(samples["domain"].astype(str)) - set(self.domains))
        if unknown:
            raise ValueError(
                f"dominio desconocido: {', '.join(unknown)}; el modelo conoce "
                f"{', '.join(self.domains)}"
            )
        pairs = samples[["domain", "rock_type"]].astype(str).drop_duplicates()
        for domain, rock in pairs.itertuples(index=False, name=None):
            if rock not in self.domains[domain].rocks:
                raise ValueError(
                    f"la roca {rock} no aparece en {domain}; el modelo conoce ahí "
                    f"{', '.join(self.domains[domain].rocks)}"
                )

    def _limit(self, samples: pd.DataFrame) -> tuple[pd.DataFrame, list[list[str]]]:
        """Lleva cada elemento al rango de su dominio; el entrenamiento también tuvo tope."""
        warnings: list[list[str]] = [[] for _ in range(len(samples))]
        domain = samples["domain"].astype(str).tolist()
        out = samples.copy()
        for name in self.elements:
            values = samples[name].to_numpy(dtype=np.float64)
            low = np.array([self.domains[d].ranges[name].low for d in domain])
            high = np.array([self.domains[d].ranges[name].high for d in domain])
            inside = np.clip(values, low, high)
            out[name] = inside
            for k in np.flatnonzero(~np.isclose(values, inside, rtol=1e-9, atol=0)):
                warnings[k].append(
                    f"{element_symbol(name)} = {values[k]:g} ppm está fuera del rango de "
                    f"{domain[k]} ({low[k]:g} a {high[k]:g} ppm): se usa el límite"
                )
        return out, warnings

    def predict(self, samples: pd.DataFrame) -> pd.DataFrame:
        """Ley de Au de cada muestra, con su rango y sus avisos.

        Args:
            samples: `domain`, `rock_type` y `elements` (ppm), sin nulos.

        Returns:
            `au_ppb` (media), `p10_ppb`, `p50_ppb`, `p90_ppb`, `domain_bias` y
            `domain_bias_uncapped` (fracción), `domain_composites` y `warnings` (lista de
            textos), en el orden de `samples`. El Au es con tope, como el del entrenamiento.

        Raises:
            ValueError: si falta un dato, o si el dominio o la roca no se vieron al entrenar.
        """
        columns = ["domain", "rock_type", *self.elements]
        given = samples.reindex(columns=columns).reset_index(drop=True)
        self._check(given)
        table, warnings = self._limit(given)
        x = log_elements(table, self.elements, self.floor)
        x["rock_type"] = pd.Categorical(table["rock_type"].astype(str), list(self.rocks))
        x["domain"] = pd.Categorical(table["domain"].astype(str), list(self.domains))
        mean, low, middle, high = (
            np.asarray(self.boosters[name].predict(x, num_threads=1), dtype=np.float64)
            for name in BOOSTERS
        )
        info = [self.domains[d] for d in table["domain"].astype(str)]
        extra = np.array([d.widening for d in info])
        # Los cuantiles se ajustan por separado y pueden cruzarse: se ordenan por fila.
        ordered = 10 ** np.sort(np.column_stack([low - extra, middle, high + extra]), axis=1)
        return pd.DataFrame(
            {
                "au_ppb": self.factor * mean,
                "p10_ppb": ordered[:, 0],
                "p50_ppb": ordered[:, 1],
                "p90_ppb": ordered[:, 2],
                "domain_bias": [d.bias for d in info],
                "domain_bias_uncapped": [d.bias_uncapped for d in info],
                "domain_composites": [d.composites for d in info],
                "warnings": warnings,
            }
        )

    def get_raw_model(self) -> Self:
        """El propio modelo: así lo entrega `PyFuncModel.get_raw_model` de MLflow."""
        return self

    def save(self, folder: Path) -> None:
        """Escribe el modelo en `folder` (un texto por booster y `model.json`)."""
        folder.mkdir(parents=True, exist_ok=True)
        for name, booster in self.boosters.items():
            (folder / f"{name}.txt").write_text(
                booster.model_to_string(), encoding="utf-8", newline="\n"
            )
        meta = {
            "elements": self.elements,
            "rocks": self.rocks,
            "domains": {name: asdict(info) for name, info in self.domains.items()},
            "floor": self.floor,
            "factor": self.factor,
        }
        (folder / _META).write_text(
            json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
        )

    @classmethod
    def load(cls, folder: Path) -> Self:
        """Lee un modelo escrito por `save`."""
        import lightgbm as lgb

        meta = json.loads((folder / _META).read_text(encoding="utf-8"))
        domains = {}
        for name, info in meta["domains"].items():
            ranges = {element: ElementRange(**r) for element, r in info["ranges"].items()}
            domains[name] = DomainInfo(**(info | {"rocks": tuple(info["rocks"]), "ranges": ranges}))
        return cls(
            boosters={
                name: lgb.Booster(model_str=(folder / f"{name}.txt").read_text(encoding="utf-8"))
                for name in BOOSTERS
            },
            elements=tuple(meta["elements"]),
            rocks=tuple(meta["rocks"]),
            domains=domains,
            floor=float(meta["floor"]),
            # Las versiones anteriores a la 7.4 se guardaron sin factor.
            factor=float(meta.get("factor", 1.0)),
        )


def _load_pyfunc(path: str) -> GradeModel:
    """Cargador que exige `mlflow.pyfunc` (`loader_module`).

    MLflow guarda la ruta con el separador del equipo que registra: la que viene de Windows
    (con barra invertida) no existe en el contenedor de la API si no se normaliza.
    """
    return GradeModel.load(Path(path.replace("\\", "/")))


def train_grade_model(
    composites: pd.DataFrame,
    logged: pd.DataFrame,
    quality: pd.DataFrame,
    config: MlConfig,
    seed: int,
) -> GradeModel:
    """Ajusta el modelo final con todos los compósitos (determinista).

    Args:
        composites: compósitos utilizables (`usable_composites`).
        logged: gold `intervals_merged` (roca logueada).
        quality: tabla `ml_grade_intervals` de la misma corrida: sesgo y ampliación por dominio,
            medidos en bloques que el modelo no vio.
        config: `configs/ml.yaml`.
        seed: la misma semilla que recibió `run_grade_case`.

    Returns:
        Modelo listo para guardar.
    """
    columns = {name: name.removesuffix("_cap") for name in config.grade.elements}
    x = grade_features(composites, logged, config.grade.elements, config.log_floor)
    x = x.rename(columns=columns)
    y = composites[config.grade.target].to_numpy(dtype=np.float64)
    fitted = [fit_mean(x, y, config.model, derive_seed(seed, "grade"))]
    fitted += [
        fit_quantile(x, np.log10(y), level, config.model, derive_seed(seed, "q", k))
        for k, level in enumerate(QUANTILES)
    ]
    known = quality.set_index("domain")

    def describe(domain: str) -> DomainInfo:
        here = (composites["domain"] == domain).to_numpy()
        ranges = {}
        for old, new in columns.items():
            values = composites.loc[here, old].astype(np.float64)
            ranges[new] = ElementRange(
                float(values.min()), float(values.median()), float(values.max())
            )
        rocks = x.loc[here, "rock_type"].dropna().astype(str).value_counts()
        return DomainInfo(
            composites=int(here.sum()),
            bias=float(known["bias"].to_dict()[domain]),
            bias_uncapped=float(known["bias_uncapped"].to_dict()[domain]),
            widening=float(known["widening"].to_dict()[domain]),
            rocks=tuple(str(r) for r in rocks.index),
            ranges=ranges,
        )

    return GradeModel(
        boosters={name: m.booster_ for name, m in zip(BOOSTERS, fitted, strict=True)},
        elements=tuple(columns.values()),
        rocks=tuple(str(r) for r in x["rock_type"].cat.categories),
        domains={str(d): describe(str(d)) for d in x["domain"].cat.categories},
        floor=config.log_floor,
        factor=balance_factor(fitted[0], x, y),
    )
