"""Escritura atómica de tablas en Parquet (silver y gold)."""

import os
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq


def write_parquet_atomic(df: pd.DataFrame, path: Path) -> None:
    """Escribe un DataFrame como Parquet: archivo temporal y luego reemplazo.

    Un fallo a mitad de la escritura nunca deja un Parquet truncado en `path`. Sin índice y sin
    marca de tiempo: la misma tabla produce el mismo archivo, byte a byte.

    Args:
        df: tabla a escribir.
        path: ruta de destino; se crean los directorios faltantes.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), tmp)
    os.replace(tmp, path)
