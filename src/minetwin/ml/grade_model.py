"""Modelo final de ley de Au que se registra en MLflow y sirve la API (tarea 7.2, ADR-034).

Es el modelo de geoquímica y roca del caso 1, ajustado con todos los compósitos. Se guarda como
texto de LightGBM más un JSON (sin pickle) y `mlflow.pyfunc` lo carga con `_load_pyfunc`.
"""

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Final, Self

import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray

from minetwin.config import MlConfig
from minetwin.ml.boosting import fit_mean, fit_quantile
from minetwin.ml.features import grade_features, log_elements
from minetwin.ml.grade import QUANTILES
from minetwin.utils.seeds import derive_seed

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
class DomainInfo:
    """Lo que se sabe del modelo en un dominio.

    Attributes:
        composites: compósitos con que se entrenó.
        bias: sesgo relativo de la media en bloques que no vio (fracción).
        widening: ampliación del rango P10–P90 (log10 de ppb).
    """

    composites: int
    bias: float
    widening: float


@dataclass(frozen=True)
class GradeModel:
    """Modelo de ley de Au desde Ag, As, Cu, Zn, roca y dominio.

    Attributes:
        boosters: modelo de la media (ppb) y de cada cuantil (log10 de ppb), por nombre.
        ranges: mínimo y máximo de cada elemento en el entrenamiento (ppm), en el orden del modelo.
        rocks: códigos de roca conocidos.
        domains: dominios conocidos.
        floor: piso antes del logaritmo (ppm).
    """

    boosters: Mapping[str, lgb.Booster]
    ranges: Mapping[str, tuple[float, float]]
    rocks: tuple[str, ...]
    domains: Mapping[str, DomainInfo]
    floor: float

    def _check(self, samples: pd.DataFrame) -> None:
        unknown = sorted(set(samples["domain"].astype(str)) - set(self.domains))
        if unknown:
            raise ValueError(
                f"dominio desconocido: {', '.join(unknown)}; el modelo conoce "
                f"{', '.join(self.domains)}"
            )
        if samples[list(self.ranges)].isna().all(axis=1).any():
            names = ", ".join(map(element_symbol, self.ranges))
            raise ValueError(f"cada muestra necesita al menos un elemento ({names})")

    def _warnings(self, sample: Mapping[str, object]) -> list[str]:
        out = []
        for name, (low, high) in self.ranges.items():
            value = float(str(sample[name])) if pd.notna(sample[name]) else np.nan
            symbol = element_symbol(name)
            if np.isnan(value):
                out.append(f"sin {symbol}: el modelo responde con menos información")
            elif not low <= value <= high:
                out.append(
                    f"{symbol} = {value:g} ppm está fuera del rango de entrenamiento "
                    f"({low:g} a {high:g} ppm)"
                )
        rock = sample["rock_type"]
        if pd.isna(rock):
            out.append("sin roca: el modelo responde con menos información")
        elif rock not in self.rocks:
            out.append(f"roca {rock} desconocida: se trata como sin dato")
        return out

    def predict(self, samples: pd.DataFrame) -> pd.DataFrame:
        """Ley de Au de cada muestra, con su rango y sus avisos.

        Args:
            samples: `domain`, `rock_type` y los elementos de `ranges` (ppm); sin dato = nulo.

        Returns:
            `au_ppb` (media), `p10_ppb`, `p50_ppb`, `p90_ppb`, `domain_bias` (fracción),
            `domain_composites` y `warnings` (lista de textos), en el orden de `samples`.

        Raises:
            ValueError: si el dominio no está en el entrenamiento o falta todo elemento.
        """
        elements = list(self.ranges)
        table = samples.reindex(columns=["domain", "rock_type", *elements]).reset_index(drop=True)
        self._check(table)
        table[elements] = table[elements].astype(np.float64)
        x = log_elements(table, elements, self.floor)
        known = table["rock_type"].where(table["rock_type"].isin(self.rocks))
        x["rock_type"] = pd.Categorical(known, categories=list(self.rocks))
        x["domain"] = pd.Categorical(table["domain"].astype(str), categories=list(self.domains))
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
                "au_ppb": mean,
                "p10_ppb": ordered[:, 0],
                "p50_ppb": ordered[:, 1],
                "p90_ppb": ordered[:, 2],
                "domain_bias": [d.bias for d in info],
                "domain_composites": [d.composites for d in info],
                "warnings": [
                    self._warnings({str(k): v for k, v in row.items()})
                    for row in table.to_dict("records")
                ],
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
            "ranges": dict(self.ranges),
            "rocks": self.rocks,
            "domains": {name: asdict(info) for name, info in self.domains.items()},
            "floor": self.floor,
        }
        (folder / _META).write_text(
            json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
        )

    @classmethod
    def load(cls, folder: Path) -> Self:
        """Lee un modelo escrito por `save`."""
        meta = json.loads((folder / _META).read_text(encoding="utf-8"))
        return cls(
            boosters={
                name: lgb.Booster(model_str=(folder / f"{name}.txt").read_text(encoding="utf-8"))
                for name in BOOSTERS
            },
            ranges={
                name: (float(low), float(high)) for name, (low, high) in meta["ranges"].items()
            },
            rocks=tuple(meta["rocks"]),
            domains={name: DomainInfo(**info) for name, info in meta["domains"].items()},
            floor=float(meta["floor"]),
        )


def _load_pyfunc(path: str) -> GradeModel:
    """Cargador que exige `mlflow.pyfunc` (`loader_module`)."""
    return GradeModel.load(Path(path))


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
    table = quality.set_index("domain")
    names = [str(d) for d in x["domain"].cat.categories]
    return GradeModel(
        boosters={name: m.booster_ for name, m in zip(BOOSTERS, fitted, strict=True)},
        ranges={
            new: (float(composites[old].min()), float(composites[old].max()))
            for old, new in columns.items()
        },
        rocks=tuple(str(r) for r in x["rock_type"].cat.categories),
        domains={
            d: DomainInfo(
                composites=int(table["n"].to_dict()[d]),
                bias=float(table["bias"].to_dict()[d]),
                widening=float(table["widening"].to_dict()[d]),
            )
            for d in names
        },
        floor=config.log_floor,
    )
