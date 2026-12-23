"""Fases y programa anual (`minetwin.economics.schedule`)."""

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from minetwin.economics.schedule import per_year, phase_sums, split_phases, yearly_shares

BIG = 1e9


def test_phases_split_the_ore_evenly() -> None:
    ore = np.array([0.0, 10.0, 19.0, 30.0, 42.0, 60.0, 60.0, 80.0])
    assert split_phases(ore, 5, 1) == (5,)
    assert split_phases(ore, 5, 2) == (3, 5)
    assert split_phases(ore, 5, 3) == (2, 4, 5)
    # Sin rajos intermedios distintos no hay más fases.
    assert split_phases(np.array([0.0, 50.0, 50.0]), 2, 3) == (2,)


def test_phase_sums_leave_out_what_is_beyond_the_last_pit() -> None:
    values = np.arange(12.0).reshape(4, 3)
    np.testing.assert_array_equal(phase_sums(values, (1, 2)), [[3, 5, 7], [6, 7, 8]])


def test_mining_capacity_fills_each_year() -> None:
    rock = np.array([[10.0, 10.0]])
    shares = yearly_shares(rock, np.zeros((1, 2)), 0, False, 8.0, BIG, 10)
    np.testing.assert_allclose(shares[:, 0], [[0.8, 0], [0.2, 0.6], [0, 0.4]], atol=1e-12)
    np.testing.assert_allclose(per_year(shares, rock), [8, 8, 4])


def test_plant_capacity_and_bench_limit() -> None:
    rock, ore = np.array([[10.0, 10.0, 10.0]]), np.array([[0.0, 6.0, 6.0]])
    np.testing.assert_allclose(per_year(yearly_shares(rock, ore, 0, False, BIG, 4.0, 10), ore), 4)
    shares = yearly_shares(rock, ore, 0, False, BIG, BIG, 1)
    np.testing.assert_allclose(shares[:, 0], np.eye(3))


def test_lag_and_prestrip_change_which_phase_advances() -> None:
    rock = np.full((2, 2), 10.0)
    ore = np.array([[0.0, 10.0], [0.0, 10.0]])
    level = yearly_shares(rock, ore, 0, False, 20.0, BIG, 10)
    np.testing.assert_allclose(level[0], [[1, 0], [1, 0]])
    phased = yearly_shares(rock, ore, 5, False, 20.0, BIG, 10)
    np.testing.assert_allclose(phased[0], [[1, 1], [0, 0]])
    # Con la planta llena, el destape de la segunda fase sale el primer año o espera.
    waits = yearly_shares(rock, ore, 5, False, BIG, 5.0, 10)
    ahead = yearly_shares(rock, ore, 5, True, BIG, 5.0, 10)
    np.testing.assert_allclose(waits[0], np.array([[1, 0.5], [0, 0]]))
    np.testing.assert_allclose(ahead[0], np.array([[1, 0.5], [1, 0]]))


def test_a_full_plant_only_stops_phases_with_less_priority() -> None:
    # Con desfase 1, el estéril del primer banco de la fase 2 va antes que el banco 3 de la fase 1.
    rock = np.array([[10.0, 10.0, 10.0], [10.0, 10.0, 10.0]])
    ore = np.array([[10.0, 0.0, 10.0], [0.0, 0.0, 10.0]])
    first = yearly_shares(rock, ore, 1, False, BIG, 10.0, 10)[0]
    np.testing.assert_allclose(first, np.array([[1.0, 1.0, 0.0], [1.0, 0.0, 0.0]]))


def test_empty_benches_are_skipped_and_an_empty_pit_has_no_years() -> None:
    rock = np.array([[0.0, 5.0, 0.0, 5.0]])
    np.testing.assert_allclose(
        yearly_shares(rock, np.zeros((1, 4)), 0, False, BIG, BIG, 2)[0, 0], [0, 1, 0, 1]
    )
    assert yearly_shares(np.zeros((1, 3)), np.zeros((1, 3)), 0, False, 1.0, 1.0, 1).shape[0] == 0


@settings(max_examples=150, deadline=None)
@given(
    seed=st.integers(0, 10_000),
    phases=st.integers(1, 4),
    benches=st.integers(1, 7),
    lag=st.integers(0, 8),
    prestrip=st.booleans(),
    limit=st.integers(1, 4),
)
def test_any_plan_respects_slope_and_capacities(
    seed: int, phases: int, benches: int, lag: int, prestrip: bool, limit: int
) -> None:
    rng = np.random.default_rng(seed)
    rock = rng.uniform(1, 10, (phases, benches)) * (rng.random((phases, benches)) < 0.8)
    ore = rock * rng.random((phases, benches)) * (rng.random((phases, benches)) < 0.6)
    shares = yearly_shares(rock, ore, lag, prestrip, 12.0, 3.0, limit)
    np.testing.assert_allclose(shares.sum(axis=0), rock > 0, atol=1e-6)
    assert (per_year(shares, rock) <= 12 + 1e-6).all()
    assert (per_year(shares, ore) <= 3 + 1e-6).all()
    assert (shares.sum(axis=2) <= limit + 1e-6).all()
    # Todo año termina con los bancos de más arriba, de esta fase y las anteriores, agotados.
    done = np.cumsum(shares, axis=0)
    for year in done:
        for p, b in np.argwhere(year > 1e-6):
            above = rock[: p + 1, :b] > 0
            assert (year[: p + 1, :b][above] >= 1 - 1e-6).all()
