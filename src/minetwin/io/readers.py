"""Lectores robustos de CSV crudos (tarea 1.2; auditoría Q1–Q3 y Q15).

Todas las celdas se leen como texto: el tipado ocurre en silver (tarea 1.3). Lo único que se
normaliza aquí es lo que no cambia el significado del dato:

- Codificación: UTF-8 (con o sin BOM); si falla, cp1252; en último caso, latin-1.
- Separador: se detecta en la línea de encabezado (Q2: `;` en assays, `,` en el resto).
- Encabezados: sin espacios; los vacíos pasan a `unnamed_<i>` (Q15) y los repetidos a
  `<nombre>_<k>`.
- Celdas: sin espacios de relleno (Q1); vacías o iguales a un centinela de "sin dato" → `None` (Q3).
"""

import csv
import io
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

DELIMITER_CANDIDATES: tuple[str, ...] = (",", ";", "\t", "|")
_FALLBACK_ENCODINGS: tuple[str, ...] = ("cp1252", "latin-1")

Cell = str | None


@dataclass(frozen=True)
class RawTable:
    """Contenido de un CSV crudo, normalizado pero sin tipar.

    Attributes:
        columns: nombres de columna normalizados (únicos, en el orden del archivo).
        rows: filas de datos; cada celda es texto sin espacios de relleno o `None` (sin dato).
        line_numbers: número de línea física (1 = encabezado) donde termina cada fila de datos.
        delimiter: separador detectado.
        encoding: codificación con la que se decodificó el archivo.
    """

    columns: tuple[str, ...]
    rows: tuple[tuple[Cell, ...], ...]
    line_numbers: tuple[int, ...]
    delimiter: str
    encoding: str

    @property
    def n_rows(self) -> int:
        """Cantidad de filas de datos."""
        return len(self.rows)

    def column(self, name: str) -> tuple[Cell, ...]:
        """Valores de una columna.

        Args:
            name: nombre normalizado de la columna.

        Returns:
            Valores de la columna, en el orden de las filas.

        Raises:
            KeyError: si la columna no existe.
        """
        if name not in self.columns:
            raise KeyError(name)
        index = self.columns.index(name)
        return tuple(row[index] for row in self.rows)


def decode_bytes(data: bytes) -> tuple[str, str]:
    """Decodifica el contenido de un archivo probando codificaciones en orden.

    Args:
        data: bytes del archivo.

    Returns:
        Texto decodificado (sin BOM) y nombre de la codificación usada
        (`utf-8`, `cp1252` o `latin-1`).
    """
    try:
        return data.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        pass
    for encoding in _FALLBACK_ENCODINGS[:-1]:
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    last = _FALLBACK_ENCODINGS[-1]
    return data.decode(last), last  # latin-1 decodifica cualquier secuencia de bytes


def detect_delimiter(header: str, candidates: Iterable[str] = DELIMITER_CANDIDATES) -> str:
    """Detecta el separador como el candidato que más aparece en la línea de encabezado.

    Args:
        header: primera línea no vacía del archivo.
        candidates: separadores posibles.

    Returns:
        El separador detectado.

    Raises:
        ValueError: si ningún candidato aparece o si hay empate entre los más frecuentes.
    """
    counts = {c: header.count(c) for c in candidates}
    best = max(counts.values())
    if best == 0:
        msg = f"no se encontró separador en el encabezado: {header!r}"
        raise ValueError(msg)
    winners = [c for c, n in counts.items() if n == best]
    if len(winners) > 1:
        msg = f"separador ambiguo en el encabezado (empate entre {winners!r}): {header!r}"
        raise ValueError(msg)
    return winners[0]


def normalize_header(names: Iterable[str]) -> tuple[str, ...]:
    """Normaliza los nombres de columna para que sean no vacíos y únicos.

    Args:
        names: nombres tal como vienen en el archivo.

    Returns:
        Nombres sin espacios de relleno; los vacíos pasan a `unnamed_<i>` (`i` = posición desde 0)
        y los repetidos a `<nombre>_<k>` con el menor `k ≥ 2` que no choque con otro nombre.
    """
    stripped = [n.strip() or f"unnamed_{i}" for i, n in enumerate(names)]
    reserved = set(stripped)
    used: set[str] = set()
    result: list[str] = []
    for name in stripped:
        candidate = name
        k = 2
        while candidate in used:
            candidate = f"{name}_{k}"
            if candidate in reserved:  # el nombre existe más adelante en el archivo
                candidate = name
            k += 1
        used.add(candidate)
        result.append(candidate)
    return tuple(result)


def clean_cell(value: str, missing_sentinels: frozenset[float]) -> Cell:
    """Quita espacios de relleno y convierte "sin dato" en `None`.

    Args:
        value: texto de la celda tal como viene en el archivo.
        missing_sentinels: valores numéricos que significan "sin dato" (p. ej. `-99`).

    Returns:
        `None` si la celda está vacía o su valor numérico es un centinela; si no, el texto
        sin espacios de relleno.
    """
    text = value.strip()
    if not text:
        return None
    if missing_sentinels:
        try:
            number = float(text)
        except ValueError:
            return text
        if number in missing_sentinels:
            return None
    return text


def parse_csv_text(
    text: str, *, missing_sentinels: frozenset[float], encoding: str = "utf-8"
) -> RawTable:
    """Interpreta el texto de un CSV crudo.

    Args:
        text: contenido ya decodificado.
        missing_sentinels: valores numéricos que significan "sin dato".
        encoding: codificación de origen (solo se registra en el resultado).

    Returns:
        Tabla normalizada. Las líneas completamente vacías se ignoran.

    Raises:
        ValueError: si el texto no tiene encabezado, si no se puede detectar el separador o si
            una fila tiene un número de campos distinto al encabezado.
    """
    header_line = next((line for line in text.splitlines() if line.strip()), None)
    if header_line is None:
        msg = "el archivo está vacío (sin encabezado)"
        raise ValueError(msg)
    delimiter = detect_delimiter(header_line)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    records = (fields for fields in reader if fields)  # omite líneas vacías
    columns = normalize_header(next(records))  # existe: header_line no es vacía
    rows: list[tuple[Cell, ...]] = []
    line_numbers: list[int] = []
    for fields in records:
        if len(fields) != len(columns):
            msg = (
                f"línea {reader.line_num}: {len(fields)} campos, el encabezado tiene {len(columns)}"
            )
            raise ValueError(msg)
        rows.append(tuple(clean_cell(v, missing_sentinels) for v in fields))
        line_numbers.append(reader.line_num)
    return RawTable(
        columns=columns,
        rows=tuple(rows),
        line_numbers=tuple(line_numbers),
        delimiter=delimiter,
        encoding=encoding,
    )


def read_raw_csv(path: Path, *, missing_sentinels: frozenset[float]) -> RawTable:
    """Lee un CSV crudo desde disco (detecta codificación y separador).

    Args:
        path: ruta al archivo.
        missing_sentinels: valores numéricos que significan "sin dato".

    Returns:
        Tabla normalizada.
    """
    text, encoding = decode_bytes(path.read_bytes())
    return parse_csv_text(text, missing_sentinels=missing_sentinels, encoding=encoding)
