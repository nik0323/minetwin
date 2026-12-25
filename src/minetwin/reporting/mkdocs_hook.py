"""Hook de MkDocs: reemplaza `{{ nombre }}` por su cifra al construir el sitio (tarea 11.1).

Actúa en la portada y en `methodology/`; en las demás páginas las llaves dobles son de dbt.
"""

from pathlib import Path
from typing import Any

from minetwin.reporting.embed import fill_markdown
from minetwin.reporting.key_figures import FIGURES_FILE, read_figures


def on_page_markdown(markdown: str, page: Any, config: Any, **_: Any) -> str:
    """Pone las cifras en una página.

    Args:
        markdown: contenido de la página.
        page: página de MkDocs.
        config: configuración de MkDocs.

    Returns:
        El contenido con las cifras.

    Raises:
        MissingFigureError: si la página cita una cifra que no existe (detiene la construcción).
    """
    source = str(page.file.src_uri)
    if source != "index.md" and not source.startswith("methodology/"):
        return markdown
    return fill_markdown(markdown, read_figures(Path(config["docs_dir"]) / FIGURES_FILE))
