"""Pone las cifras del proyecto en Markdown y en LaTeX, y vigila que el PDF esté al día."""

import hashlib
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from minetwin.reporting.key_figures import KeyFigure

_KEY: Final = r"[A-Za-z][\w.-]*"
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


def marked_pages(root: Path) -> list[Path]:
    """Archivos de Markdown que citan cifras.

    Args:
        root: raíz del repositorio.

    Returns:
        El README, la portada del sitio y las páginas de metodología.
    """
    docs = root / "docs"
    return [root / "README.md", docs / "index.md", *sorted((docs / "methodology").glob("*.md"))]


def marked_values(text: str) -> dict[str, str]:
    """Cifras escritas entre marcas `<!-- cifra:nombre -->…<!-- /cifra -->`."""
    return dict(_MARKED.findall(text))


def update_marked(text: str, figures: Mapping[str, KeyFigure]) -> str:
    """Actualiza las cifras entre marcas. El número queda escrito: GitHub lo muestra tal cual.

    Args:
        text: contenido de la página.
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


def report_hash(root: Path) -> str:
    """Huella de lo que entra en el informe: el texto, las cifras y las figuras.

    Args:
        root: raíz del repositorio.

    Returns:
        SHA-256 en hexadecimal. `make informe` lo guarda junto al PDF.
    """
    latex = root / "docs" / "latex"
    digest = hashlib.sha256()
    for path in (latex / "informe.tex", latex / "cifras.tex"):
        digest.update(path.read_text(encoding="utf-8").encode())
    for path in sorted((latex / "figuras").glob("*.pdf")):
        digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()
