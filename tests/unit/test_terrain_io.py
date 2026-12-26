"""Terreno compartido por los recursos y el rajo (ADR-048)."""

import numpy as np
import pandas as pd

from minetwin.economics.terrain import Terrain
from minetwin.economics.terrain_io import above_terrain


def test_a_block_is_air_when_its_centre_reaches_the_terrain() -> None:
    slope = Terrain(np.array([[0.0, 0.0, 100.0], [100.0, 0.0, 200.0]]))
    blocks = pd.DataFrame(
        {
            # Una columna en cada extremo, en desorden: el terreno está a 100 y a 200 m.
            "x": [100.0, 0.0, 0.0, 100.0, 0.0],
            "y": 0.0,
            "z": [199.0, 101.0, 99.0, 201.0, 100.0],
        }
    )
    assert above_terrain(slope, blocks).tolist() == [False, True, False, True, True]
