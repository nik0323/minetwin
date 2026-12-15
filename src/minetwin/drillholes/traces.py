"""E/S de la tabla gold `drillhole_traces` (tarea 2.1; PLAN §5.2).

La lógica está en `minetwin.drillholes.desurvey`; aquí solo se lee silver, se valida y se escribe
`data/03_gold/drillhole_traces.parquet` de forma atómica.
"""

import os
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from minetwin.drillholes.desurvey import build_traces
from minetwin.schemas.gold import DRILLHOLE_TRACES

TRACES_TABLE = "drillhole_traces"


def write_traces(silver_dir: Path, gold_dir: Path) -> pd.DataFrame:
    """Desurvea todos los sondajes de silver y escribe la tabla gold.

    Args:
        silver_dir: directorio `data/02_silver/` (usa `collar` y `survey`).
        gold_dir: directorio `data/03_gold/`; se crea si falta.

    Returns:
        La tabla escrita, validada con `minetwin.schemas.gold.DRILLHOLE_TRACES`.
    """
    collar = pd.read_parquet(silver_dir / "collar.parquet")
    survey = pd.read_parquet(silver_dir / "survey.parquet")
    traces: pd.DataFrame = DRILLHOLE_TRACES.validate(build_traces(collar, survey), lazy=True)
    gold_dir.mkdir(parents=True, exist_ok=True)
    path = gold_dir / f"{TRACES_TABLE}.parquet"
    tmp = path.with_name(path.name + ".tmp")
    pq.write_table(pa.Table.from_pandas(traces, preserve_index=False), tmp)
    os.replace(tmp, path)
    return traces


def read_gold(gold_dir: Path, table: str) -> pd.DataFrame:
    """Lee una tabla gold.

    Args:
        gold_dir: directorio `data/03_gold/`.
        table: nombre de la tabla.

    Returns:
        La tabla, con los tipos con que se escribió.
    """
    return pd.read_parquet(gold_dir / f"{table}.parquet")


def holes_above_collar(traces: pd.DataFrame, *, tol_m: float) -> list[str]:
    """Sondajes cuya traza sube por encima del collar (auditoría Q11: dip positivo).

    Con la convención interna (dip negativo hacia abajo), un dip positivo registrado hace que la
    traza suba; si la convención real del dato es otra, estos son los sondajes afectados.

    Args:
        traces: tabla `drillhole_traces` (la primera estación de cada sondaje es el collar).
        tol_m: elevación mínima sobre el collar para contar (m).

    Returns:
        Ids de sondaje, ordenados.
    """
    ordered = traces.sort_values(["hole_id", "depth"])
    collar_z = ordered.groupby("hole_id")["z"].transform("first")
    rising = ordered.loc[ordered["z"] > collar_z + tol_m, "hole_id"]
    return sorted(set(rising.tolist()))
