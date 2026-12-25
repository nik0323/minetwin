"""Pone las cifras del proyecto en Markdown, en el README y en LaTeX (funciones puras)."""

import re
from collections.abc import Mapping
from typing import Final

from minetwin.reporting.key_figures import KeyFigure

_KEY: Final = r"[A-Za-z][\w.-]*"
_MARKDOWN: Final = re.compile(r"\{\{ (" + _KEY + r") \}\}")
_MARKED: Final = re.compile(r"<!-- cifra:(" + _KEY + r") -->(.*?)<!-- /cifra -->")
_LATEX: Final = re.compile(r"\\cifra\{(" + _KEY + r")\}")
NARROW_SPACE: Final = "\u202f"
"""Espacio fino que no corta la línea, para los miles."""


class MissingFigureError(KeyError):
    """Un documento cita una cifra que no existe."""


def _web(figure: KeyFigure) -> str:
    return figure.text.replace(" ", NARROW_SPACE)


def _check(cited: set[str], figures: Mapping[str, KeyFigure]) -> None:
    missing = sorted(cited - set(figures))
    if missing:
        raise MissingFigureError(f"cifras que no existen en docs/cifras.json: {missing}")


def markdown_keys(text: str) -> set[str]:
    """Nombres citados como `{{ nombre }}`."""
    return set(_MARKDOWN.findall(text))


def fill_markdown(text: str, figures: Mapping[str, KeyFigure]) -> str:
    """Reemplaza cada `{{ nombre }}` por su cifra.

    Args:
        text: página en Markdown.
        figures: cifras por nombre.

    Returns:
        La página con las cifras.

    Raises:
        MissingFigureError: si un nombre no existe.
    """
    _check(markdown_keys(text), figures)
    return _MARKDOWN.sub(lambda match: _web(figures[match.group(1)]), text)


def marked_values(text: str) -> dict[str, str]:
    """Cifras escritas entre marcas `<!-- cifra:nombre -->…<!-- /cifra -->`."""
    return dict(_MARKED.findall(text))


def update_marked(text: str, figures: Mapping[str, KeyFigure]) -> str:
    """Actualiza las cifras entre marcas, para archivos que GitHub muestra tal cual.

    Args:
        text: contenido del README.
        figures: cifras por nombre.

    Returns:
        El mismo texto con las cifras vigentes.

    Raises:
        MissingFigureError: si un nombre no existe.
    """
    _check(set(marked_values(text)), figures)
    return _MARKED.sub(
        lambda m: f"<!-- cifra:{m.group(1)} -->{_web(figures[m.group(1)])}<!-- /cifra -->", text
    )


def latex_keys(text: str) -> set[str]:
    r"""Nombres citados como `\cifra{nombre}`, sin mirar los comentarios."""
    return set(_LATEX.findall(re.sub(r"(?<!\\)%.*", "", text)))


def latex_definitions(figures: Mapping[str, KeyFigure]) -> str:
    r"""Archivo `cifras.tex`: una línea `\defcifra{nombre}{texto}` por cifra.

    Args:
        figures: cifras por nombre.

    Returns:
        Contenido del archivo.
    """
    lines = ["% Generado por `make cifras`; no editar a mano."]
    for key, figure in figures.items():
        text = figure.text.replace(" ", r"\,").replace("−", r"\ensuremath{-}")
        text = text.replace("%", r"\%").replace("—", "---")
        lines.append(rf"\defcifra{{{key}}}{{{text}}}")
    return "\n".join(lines) + "\n"
