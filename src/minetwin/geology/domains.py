"""Mapeo litología → dominio geológico (tarea 1.4; auditoría Q10, Q14; ADR-021).

La tabla de codificación entregada (`Lithologies_Domain_Codification___Agrupation.csv`) está en
formato ancho y no tabular (Q14). Se reescribió a mano como `configs/domain_mapping.csv`, una fila
por descripción litológica, y `parse_codification_table` + `compare_with_codification` verifican
que la versión escrita a mano coincide con el original.

La clave es la **descripción** (`short_description`), no `rock_type`: la codificación original
está escrita por descripción y en los datos hay códigos `rock_type` reutilizados (p. ej. `MRBX`
aparece como "Marble Breccia" y como "Mixed Breccia"). Q10 se resuelve aquí: "Marble Breccia"
(Rock_Code 13 en los datos, sin `Rock_Domain`) pertenece al dominio Breccia.
"""

import re
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

MAPPING_COLUMNS: tuple[str, ...] = (
    "description",
    "rock_type",
    "domain",
    "domain_code",
    "domain_group",
)

# Pares (columna de dominio, columna de descripciones = grupo) de la tabla ancha original.
_WIDE_GROUPS: tuple[tuple[str, str], ...] = (
    ("DOMAINS", "Host_Rock"),
    ("DOMAINS_2", "Minz_Host"),
    ("DOMAINS_3", "Breccia"),
    ("DOMAINS_4", "Intrusive"),
    ("DOMAINS_5", "Others"),
)
# Pie de la tabla original: nombre del dominio en DOMAINS_3 y su código en la columna Breccia.
_CODE_NAME_COLUMN, _CODE_VALUE_COLUMN = "DOMAINS_3", "Breccia"


def _stripped(series: "pd.Series[str]") -> "pd.Series[bool]":
    return series == series.str.strip()


def _one_to_one(df: pd.DataFrame, left: str, right: str) -> bool:
    pairs = df[[left, right]].drop_duplicates()
    return bool(pairs[left].is_unique and pairs[right].is_unique)


def _functional(df: pd.DataFrame, key: str, value: str) -> bool:
    return bool(df.groupby(key)[value].nunique().le(1).all())


_TEXT = pa.Check(_stripped, name="sin_espacios_de_relleno")

DOMAIN_MAPPING = pa.DataFrameSchema(
    {
        "description": pa.Column(str, _TEXT, unique=True),
        "rock_type": pa.Column(str, _TEXT, unique=True),
        "domain": pa.Column(str, _TEXT),
        "domain_code": pa.Column("int64", pa.Check.ge(1)),
        "domain_group": pa.Column(str, _TEXT),
    },
    checks=[
        pa.Check(
            lambda df: _one_to_one(df, "domain", "domain_code"),
            name="dominio_y_codigo_uno_a_uno",
            element_wise=False,
        ),
        pa.Check(
            lambda df: _functional(df, "domain", "domain_group"),
            name="cada_dominio_en_un_solo_grupo",
            element_wise=False,
        ),
    ],
    strict=True,
    ordered=True,
    name="domain_mapping",
)
"""Esquema de `configs/domain_mapping.csv` (y de la tabla silver `domain_mapping`)."""


def load_domain_mapping(path: Path) -> pd.DataFrame:
    """Lee y valida `configs/domain_mapping.csv`.

    Args:
        path: ruta al CSV (UTF-8, separador `,`).

    Returns:
        Una fila por descripción litológica: `description`, `rock_type` (código canónico),
        `domain`, `domain_code` (entero, código de la codificación original) y `domain_group`.

    Raises:
        pandera.errors.SchemaError: si el CSV no cumple el esquema (descripción o `rock_type`
            repetidos, dominio con dos códigos o en dos grupos, espacios de relleno).
    """
    df = pd.read_csv(path, dtype={c: "str" for c in MAPPING_COLUMNS if c != "domain_code"})
    df["domain_code"] = df["domain_code"].astype("int64")
    validated: pd.DataFrame = DOMAIN_MAPPING.validate(df)
    return validated


def check_domain_assignment(df: pd.DataFrame, mapping: pd.DataFrame) -> "pd.Series[str]":
    """Q14: rechaza filas cuya litología no se puede asignar a un dominio sin ambigüedad.

    El dominio sale de la descripción. Si además `rock_type` es el código canónico de otra
    descripción con **otro** dominio, el registro se contradice y se rechaza; si el dominio es el
    mismo (p. ej. `MRBX` con "Mixed Breccia", ambos Breccia) se acepta.

    Args:
        df: litologías con `rock_type` y `description`.
        mapping: resultado de `load_domain_mapping`.

    Returns:
        Detalle por fila (`None` si el dominio se puede asignar).
    """
    by_description = mapping.set_index("description")["domain"].to_dict()
    by_code = mapping.set_index("rock_type")[["description", "domain"]].to_dict("index")
    messages: list[str | None] = []
    for code, description in zip(df["rock_type"].tolist(), df["description"].tolist(), strict=True):
        if not isinstance(description, str):
            messages.append("descripción vacía: no se puede asignar dominio")
            continue
        domain = by_description.get(description)
        if domain is None:
            messages.append(f"descripción {description!r} sin dominio en domain_mapping.csv")
            continue
        canonical = by_code.get(code)
        if canonical is not None and canonical["domain"] != domain:
            messages.append(
                f"rock_type {code} ({canonical['description']} → {canonical['domain']}) "
                f"contradice la descripción {description!r} (→ {domain})"
            )
            continue
        messages.append(None)
    return pd.Series(messages, index=df.index, dtype=object)


def assign_domains(df: pd.DataFrame, mapping: pd.DataFrame) -> pd.DataFrame:
    """Dominio y grupo de cada litología según su descripción (Q10).

    Args:
        df: litologías con `description`; todas deben pasar `check_domain_assignment`.
        mapping: resultado de `load_domain_mapping`.

    Returns:
        Columnas `domain` y `domain_group` (texto), con el índice de `df`.
    """
    lookup = mapping.set_index("description")
    return pd.DataFrame(
        {
            "domain": df["description"].map(lookup["domain"]).astype("str"),
            "domain_group": df["description"].map(lookup["domain_group"]).astype("str"),
        },
        index=df.index,
    )


def _key(name: str) -> str:
    """Normaliza un nombre de dominio para comparar (`Q.D.P` = `QDP`, `Fine-Clastic` = ...)."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


def parse_codification_table(wide: pd.DataFrame) -> pd.DataFrame:
    """Convierte la tabla de codificación original (formato ancho) a formato largo.

    Específica del archivo entregado (Q14): cada par de columnas `DOMAINS*` + grupo lista las
    descripciones de cada dominio (el nombre del dominio aparece solo en la primera fila de su
    bloque), y el pie de la tabla da el código de cada dominio (`DOMAINS_3` → `Breccia`).

    Args:
        wide: tabla bronze `domain_codification` (columnas de texto).

    Returns:
        Columnas `description`, `domain` (nombre del pie de la tabla), `domain_code` (entero) y
        `domain_group`, en el orden en que aparecen.

    Raises:
        ValueError: si un dominio del cuerpo no tiene código en el pie de la tabla.
    """
    codes: dict[str, tuple[str, int]] = {}
    for name, value in zip(
        wide[_CODE_NAME_COLUMN].tolist(), wide[_CODE_VALUE_COLUMN].tolist(), strict=True
    ):
        if isinstance(name, str) and isinstance(value, str) and value.isdigit():
            codes[_key(name)] = (name, int(value))
    records: list[tuple[str, str, int, str]] = []
    for domain_column, group in _WIDE_GROUPS:
        current: str | None = None
        for domain, description in zip(
            wide[domain_column].tolist(), wide[group].tolist(), strict=True
        ):
            if isinstance(domain, str):
                current = domain
            if not isinstance(description, str) or current is None:
                continue
            if description.isdigit() or _key(current) in {"olddomains", "newdomains"}:
                continue  # pie de la tabla
            if _key(current) not in codes:
                msg = f"dominio {current!r} sin código en el pie de la tabla de codificación"
                raise ValueError(msg)
            name, code = codes[_key(current)]
            records.append((description, name, code, group))
    return pd.DataFrame.from_records(
        records, columns=["description", "domain", "domain_code", "domain_group"]
    ).astype({"description": "str", "domain": "str", "domain_code": "int64", "domain_group": "str"})


def compare_with_codification(mapping: pd.DataFrame, parsed: pd.DataFrame) -> list[str]:
    """Diferencias entre `domain_mapping.csv` y la codificación original (ignora `rock_type`).

    Args:
        mapping: resultado de `load_domain_mapping`.
        parsed: resultado de `parse_codification_table`.

    Returns:
        Un texto por descripción faltante, sobrante o con dominio, código o grupo distinto,
        ordenado por descripción (vacío si coinciden).
    """
    fields = ["domain", "domain_code", "domain_group"]
    ours = mapping.set_index("description")[fields]
    theirs = parsed.set_index("description")[fields]
    differences: list[tuple[str, str]] = []
    for description in sorted(set(ours.index) | set(theirs.index)):
        if description not in ours.index:
            values = ", ".join(str(v) for v in theirs.loc[description].tolist())
            differences.append(
                (description, f"falta en domain_mapping.csv: {description!r} ({values})")
            )
        elif description not in theirs.index:
            differences.append((description, f"sobra en domain_mapping.csv: {description!r}"))
        else:
            a, b = ours.loc[description].tolist(), theirs.loc[description].tolist()
            if a != b:
                differences.append(
                    (
                        description,
                        f"distinto para {description!r}: mapping ({', '.join(map(str, a))}) ≠ "
                        f"codificación ({', '.join(map(str, b))})",
                    )
                )
    return [text for _, text in differences]
