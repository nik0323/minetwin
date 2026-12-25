"""Sistema visual de la plataforma: colores, escalas y plantilla Plotly (tarea 2.6).

Diseño en `docs/superpowers/specs/2026-12-17-visor-3d-design.md`. Fondo de roca oscura (basalto),
texto de planilla de logueo y una sola cosa luminosa: la ley de Au, en una escala secuencial de un
tono que va de gris roca a oro. Los dominios usan los ocho tonos validados de la paleta categórica
de referencia (modo oscuro), en orden fijo por código de dominio.
"""

import math
from collections.abc import Mapping
from typing import Final

import plotly.graph_objects as go

BASALT: Final = "#1E2528"
"""Fondo de la app y de la escena 3D."""
CORE_TRAY: Final = "#273034"
"""Barra lateral y paneles."""
BENCH: Final = "#3A464B"
"""Grilla, bordes y trazas de contexto."""
LOGSHEET: Final = "#E8E3D6"
"""Texto principal."""
PENCIL: Final = "#A3ABAD"
"""Texto secundario y ejes."""
LIMONITE: Final = "#D19A3B"
"""Acento de interacción (selección, foco)."""

FONT_FAMILY: Final = "Barlow, 'Segoe UI', sans-serif"
HEADING_FAMILY: Final = "BarlowSemiCondensed, Barlow, 'Segoe UI', sans-serif"

GRADE_STOPS: Final = ("#3E4A50", "#6E6A4C", "#A4843E", "#D19A3B", "#F2C44F", "#FFE9A3")
"""Escala de ley de Au: de gris roca (ley baja) a oro luminoso (ley alta)."""
AU_RANGE_GPT: Final = (0.01, 10.0)
"""Rango de la escala de ley (g/t Au); se representa en log10."""
BELOW_DL_COLOR: Final = "#4A5357"
"""Tramos con Au bajo el límite de detección."""

DOMAIN_PALETTE: Final = (
    "#338CED",
    "#E76624",
    "#00A888",
    "#D28E05",
    "#E24D8B",
    "#0AAC23",
    "#9887EF",
    "#EB6263",
)
"""Paleta categórica de referencia (pasos de modo oscuro), en orden fijo."""


SEQUENTIAL_COLORSCALE: Final = (
    (0.0, "#26323A"),
    (0.35, "#2A5B8C"),
    (0.7, "#338CED"),
    (1.0, "#A9D0FA"),
)
"""Rampa secuencial de un tono (azul de la paleta categórica, slot 1): lo bajo se funde con el
fondo. Para desviaciones, rangos y probabilidades."""
RECOVERY_COLORSCALE: Final = ((0.0, "#23507D"), (0.55, "#338CED"), (1.0, "#C4DFFC"))
"""La rampa azul sin su extremo oscuro: la recuperación baja es lo que importa y no debe fundirse
con el fondo."""
ARSENIC_COLORSCALE: Final = (
    (0.0, "#2F2A31"),
    (0.35, "#7A2C52"),
    (0.7, "#E24D8B"),
    (1.0, "#F9C6DB"),
)
"""Rampa secuencial de un tono (magenta de la paleta categórica, slot 5) para el As y su costo: no
se confunde con el oro de la ley de Au ni con el azul de la incertidumbre."""
CATEGORY_COLORS: Final = {
    "Medido": "#BFDCFB",
    "Indicado": "#338CED",
    "Inferido": "#2B5F93",
    "Sin clasificar": "#3F4A4F",
}
"""Categorías de recursos: rampa ordenada de un tono (azul), más clara = más confianza."""


def grade_colorscale() -> list[tuple[float, str]]:
    """Escala de color de la ley de Au para Plotly (posiciones 0–1 equiespaciadas).

    Returns:
        Pares `(posición, color)` sobre el rango log10 de `AU_RANGE_GPT`.
    """
    n = len(GRADE_STOPS) - 1
    return [(i / n, color) for i, color in enumerate(GRADE_STOPS)]


def grade_to_color_value(au_gpt: float) -> float:
    """Valor de color de una ley: log10 recortado a `AU_RANGE_GPT`.

    Args:
        au_gpt: ley de Au (g/t).

    Returns:
        log10 de la ley recortada (adimensional); NaN si la ley es NaN.
    """
    if math.isnan(au_gpt):
        return float("nan")
    low, high = AU_RANGE_GPT
    return math.log10(min(max(au_gpt, low), high))


def domain_colors(codes: Mapping[str, int]) -> dict[str, str]:
    """Color de cada dominio según su código (1 → primer tono de la paleta).

    Args:
        codes: dominio → código (1–8, `configs/domain_mapping.csv`).

    Returns:
        Dominio → color hex.

    Raises:
        ValueError: si un código cae fuera de la paleta (nunca se reciclan tonos).
    """
    out: dict[str, str] = {}
    for domain, code in sorted(codes.items(), key=lambda item: item[1]):
        if not 1 <= code <= len(DOMAIN_PALETTE):
            raise ValueError(f"código de dominio {code} fuera de la paleta (1–8): {domain}")
        out[domain] = DOMAIN_PALETTE[code - 1]
    return out


def plotly_template() -> go.layout.Template:
    """Plantilla Plotly con los tokens del sistema visual.

    Returns:
        Plantilla para `layout.template`.
    """
    axis = {
        "gridcolor": BENCH,
        "linecolor": BENCH,
        "zerolinecolor": BENCH,
        "tickcolor": BENCH,
        "tickfont": {"color": PENCIL, "size": 12},
        "title": {"font": {"color": PENCIL, "size": 13}},
    }
    return go.layout.Template(
        layout={
            "paper_bgcolor": BASALT,
            "plot_bgcolor": BASALT,
            "font": {"family": FONT_FAMILY, "color": LOGSHEET, "size": 13},
            "separators": ". ",  # punto decimal y espacio de miles, como en los textos
            "xaxis": axis,
            "yaxis": axis,
            "hoverlabel": {
                "bgcolor": CORE_TRAY,
                "bordercolor": BENCH,
                "font": {"family": FONT_FAMILY, "color": LOGSHEET, "size": 13},
            },
            "legend": {"bgcolor": "rgba(0,0,0,0)", "font": {"color": LOGSHEET}},
            "margin": {"l": 0, "r": 0, "t": 0, "b": 0},
        }
    )
