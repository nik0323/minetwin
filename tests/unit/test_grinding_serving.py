"""Página de molienda (tarea 10.3)."""

import numpy as np
import pandas as pd
import pytest
from api.schemas_data import GrindingView

from minetwin.grinding.effect import MAIN, SPECS
from minetwin.grinding.grinding_io import TABLES, result_frames
from minetwin.serving.grinding import GRINDING_TABLES, build_grinding_view
from minetwin.serving.web_store import TableKey
from tests.unit.test_grinding import config
from tests.unit.test_grinding_io import result


def tables() -> dict[TableKey, pd.DataFrame]:
    frames = dict(zip(TABLES, result_frames(result()), strict=True))
    return {key: frames[key[1]] for key in GRINDING_TABLES}


@pytest.fixture(scope="module")
def view() -> GrindingView:
    found = build_grinding_view(tables(), config())
    return GrindingView.model_validate({"disclaimer": "x", **found})


def test_every_reading_and_lag_is_told(view: GrindingView) -> None:
    assert [e.reading for e in view.effects] == list(SPECS)
    assert [e.lag_h for e in view.lags] == [1, 2, 3]
    assert all(e.low <= e.effect <= e.high for e in [*view.effects, *view.lags])
    assert len(view.bins.raw) == len(view.bins.main) == 5


def test_the_targets_repeat_the_report_and_scale_with_the_logarithm(view: GrindingView) -> None:
    row = result().tradeoff.iloc[0]
    by = {t.step: t for t in view.targets}
    fine = by[-10]
    assert fine.size_um == pytest.approx(row["new_size"])
    assert fine.recovery_gain == pytest.approx(row["recovery_gain"])
    assert fine.gold_full == pytest.approx(row["gold_change"])
    assert fine.extra_kwh_t == pytest.approx(row["extra_kwh_t"])
    assert fine.breakeven_gpt == pytest.approx(row["breakeven_au"])
    main = next(e for e in view.effects if e.reading == MAIN)
    assert (fine.recovery_low, fine.recovery_high) == pytest.approx((main.low, main.high))
    want = main.effect * np.log(1.05) / np.log(0.9)
    assert by[5].recovery_gain == pytest.approx(want)


def test_the_targets_stay_where_the_weeks_can_compare(view: GrindingView) -> None:
    sizes = [b.size_um for b in view.bins.main]
    steps = [t.step for t in view.targets]
    assert steps == list(range(steps[0], steps[-1] + 1))
    assert steps[0] < 0 < steps[-1]
    # En esta planta las semanas varían menos de 10 %: el paso que se informa entra igual.
    assert steps[0] == -10
    assert view.targets[-1].size_um <= sizes[-1] < view.targets[-1].size_um * 1.01
    assert all(t.recovery_low <= t.recovery_gain <= t.recovery_high for t in view.targets)


def test_without_change_there_is_no_breakeven(view: GrindingView) -> None:
    now = next(t for t in view.targets if t.step == 0)
    assert now.breakeven_gpt is None
    assert now.extra_kwh_t == now.gold_full == now.gold_spare == 0
