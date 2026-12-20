"""Capa de sólidos de dominio del visor 3D (tarea 3.2).

Lee los VTK de `data/03_gold/solids/` (escritos por `minetwin.geology.solids_io`) y los dibuja como
mallas Plotly semitransparentes, del color de la litología principal de cada dominio de estimación.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pandas as pd
import plotly.graph_objects as go

from minetwin.config import DomainsConfig
from minetwin.geology.solids_io import SOLIDS_DIR, TABLE
from minetwin.io.vtk import TriangleMesh, read_vtk_polydata
from minetwin.viz.theme import PENCIL

OPACITY: Final = 0.38
"""Opacidad de los sólidos: deja ver los sondajes adentro."""


@dataclass(frozen=True)
class Solid:
    """Sólido de un dominio de estimación.

    Attributes:
        mesh: malla cerrada (m, msnm).
        volume_m3: volumen de la partición (m³, tabla gold `domain_solids`).
    """

    mesh: TriangleMesh
    volume_m3: float


def load_solids(gold_dir: Path) -> dict[str, Solid]:
    """Sólidos de la capa gold, en el orden de la tabla `domain_solids`.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        Dominio → sólido; vacío si no se corrió `make solids`. Los dominios sin archivo VTK
        (sin muestras) se omiten.
    """
    table_path = gold_dir / f"{TABLE}.parquet"
    if not table_path.is_file():
        return {}
    table = pd.read_parquet(table_path)
    out: dict[str, Solid] = {}
    for record in table.to_dict("records"):
        domain = str(record["domain"])
        path = gold_dir / SOLIDS_DIR / f"{domain}.vtk"
        if path.is_file():
            out[domain] = Solid(read_vtk_polydata(path), float(record["volume_m3"]))
    return out


def estimation_colors(domains: DomainsConfig, lith_colors: Mapping[str, str]) -> dict[str, str]:
    """Color de cada dominio de estimación: el de su primera litología.

    Args:
        domains: agrupación de `configs/domains.yaml`.
        lith_colors: dominio litológico → color (`minetwin.viz.theme.domain_colors`).

    Returns:
        Código de estimación → color; omite los dominios cuya primera litología no tiene color.
    """
    return {
        code: lith_colors[members[0]]
        for code, members in domains.estimation_domains.items()
        if members[0] in lith_colors
    }


def solids_stamp(gold_dir: Path) -> float:
    """Marca de versión de los sólidos para la caché de la web.

    Args:
        gold_dir: `data/03_gold/`.

    Returns:
        Fecha de modificación de `domain_solids.parquet` (s desde la época); 0 si no existe.
    """
    path = gold_dir / f"{TABLE}.parquet"
    return path.stat().st_mtime if path.is_file() else 0.0


def solids_help(domains: DomainsConfig) -> str:
    """Texto de ayuda del control de sólidos: qué litologías agrupa cada dominio.

    Args:
        domains: agrupación de `configs/domains.yaml`.

    Returns:
        Texto para el `help` del control.
    """
    groups = "; ".join(
        f"{code}: {', '.join(members)}" for code, members in domains.estimation_domains.items()
    )
    return f"Volúmenes modelados entre sondajes, por dominio de estimación ({groups})."


def solid_traces(
    solids: Mapping[str, Solid], selected: Sequence[str], colors: Mapping[str, str]
) -> list[go.Mesh3d]:
    """Mallas Plotly de los sólidos elegidos.

    Args:
        solids: salida de `load_solids`.
        selected: dominios a dibujar, en orden; se ignoran los que no tienen sólido.
        colors: dominio de estimación → color (`estimation_colors`); gris si falta.

    Returns:
        Una traza `Mesh3d` por sólido.
    """
    traces = []
    for domain in selected:
        if domain not in solids:
            continue
        solid = solids[domain]
        x, y, z = solid.mesh.vertices.T
        i, j, k = solid.mesh.faces.T
        traces.append(
            go.Mesh3d(
                x=x,
                y=y,
                z=z,
                i=i,
                j=j,
                k=k,
                name=f"Sólido {domain}",
                color=colors.get(domain, PENCIL),
                opacity=OPACITY,
                flatshading=False,
                lighting={"ambient": 0.55, "diffuse": 0.7, "specular": 0.15, "roughness": 0.6},
                lightposition={"x": 1000, "y": -1000, "z": 3000},
                showlegend=True,
                hovertemplate=(
                    f"<b>Sólido {domain}</b><br>{solid.volume_m3 / 1e6:.1f} Mm³ "
                    "en la partición por celdas<extra></extra>"
                ),
            )
        )
    return traces
