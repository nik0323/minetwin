"""Arranque de la web en Docker: `python serve.py [opciones de streamlit run]`.

Streamlit importa la app con la primera visita. Aquí se importa antes de abrir el puerto, así esa
visita no espera varios segundos por las librerías.
"""

import importlib
import sys

from streamlit.web import cli

# `datasets` importa las figuras de casi todas las páginas; `overview`, las del Resumen.
for name in ("plotly.graph_objects", "minetwin.viz.datasets", "minetwin.viz.overview"):
    importlib.import_module(name)

if __name__ == "__main__":
    sys.argv = ["streamlit", "run", "app.py", *sys.argv[1:]]
    cli.main()
