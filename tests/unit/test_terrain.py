"""Terreno interpolado desde los collares (`minetwin.economics.terrain`)."""

import numpy as np
import pytest

from minetwin.economics.terrain import (
    Terrain,
    pad_conflicts,
    raise_over_samples,
    terrain_errors,
    terrain_from_collars,
)


def test_nearby_collars_form_one_pad() -> None:
    collars = np.array([[0.0, 0, 100], [10, 0, 102], [20, 0, 104], [500, 0, 200]])
    pads = terrain_from_collars(collars, 15.0).pads
    np.testing.assert_allclose(pads[np.argsort(pads[:, 0])], [[10, 0, 102], [500, 0, 200]])


def test_surface_honours_the_pads_and_stays_in_their_range() -> None:
    rng = np.random.default_rng(3)
    pads = np.column_stack([rng.uniform(0, 1000, (30, 2)), rng.uniform(1700, 2600, 30)])
    terrain = Terrain(pads)
    np.testing.assert_allclose(terrain.elevation(pads[:, :2]), pads[:, 2], atol=1e-6)
    far = terrain.elevation(rng.uniform(-5000, 6000, (500, 2)))
    assert far.min() >= pads[:, 2].min()
    assert far.max() <= terrain.top == pads[:, 2].max()


def test_shift_moves_the_whole_surface() -> None:
    pads = np.array([[0.0, 0, 100], [100, 0, 200]])
    at = np.array([[50.0, 0]])
    raised = Terrain(pads, shift_m=40.0)
    np.testing.assert_allclose(raised.elevation(at), Terrain(pads).elevation(at) + 40)
    assert raised.top == 240


def test_leave_one_out_errors() -> None:
    # Con dos plataformas, cada una se predice con la otra.
    errors = terrain_errors(Terrain(np.array([[0.0, 0, 100], [100, 0, 130]])))
    np.testing.assert_allclose(errors, [30, -30])


def test_terrain_needs_collars() -> None:
    with pytest.raises(ValueError, match="no hay collares"):
        terrain_from_collars(np.zeros((0, 3)), 15.0)


def test_terrain_rises_over_the_drilled_rock() -> None:
    # Un sondaje sale de la plataforma baja y se mete bajo un cerro que los collares no ven.
    flat = Terrain(np.array([[0.0, 0, 100], [400, 0, 100]]))
    x = np.linspace(100, 300, 41)
    samples = np.column_stack([x, np.zeros(41), 150 - np.abs(x - 200) / 2])
    raised = raise_over_samples(flat, samples, 20.0)
    assert (samples[:, 2] - raised.elevation(samples[:, :2])).max() <= 1.0
    np.testing.assert_allclose(raised.elevation(flat.pads[:, :2]), 100, atol=1e-6)
    assert raised.top == 150
    assert len(terrain_errors(raised)) == 2  # el error se mide solo en las plataformas


def test_samples_below_the_surface_do_not_change_it() -> None:
    flat = Terrain(np.array([[0.0, 0, 100]]))
    assert raise_over_samples(flat, np.array([[50.0, 0, 80]]), 20.0) is flat


def test_terrain_that_does_not_converge_is_an_error() -> None:
    flat = Terrain(np.array([[0.0, 0, 100]]))
    with pytest.raises(ValueError, match="no converge"):
        raise_over_samples(flat, np.array([[50.0, 0, 180]]), 20.0, max_rounds=1)


def test_a_low_sample_does_not_hold_the_surface_down() -> None:
    # La muestra baja (120) entra primero si está sola en su celda; la alta (180), vecina, manda.
    flat = Terrain(np.array([[0.0, 0, 100], [400, 0, 100]]))
    high, low = np.array([[199.0, 0, 180]]), np.array([[201.0, 0, 120]])
    alone = raise_over_samples(flat, high, 20.0)
    both = raise_over_samples(flat, np.concatenate([high, low]), 20.0)
    np.testing.assert_allclose(both.contacts, alone.contacts)
    at = np.array([[201.0, 0]])
    assert both.elevation(at)[0] > 170


def test_pads_that_contradict_a_neighbour_hole_are_reported() -> None:
    pads = np.array([[0.0, 0, 100], [400, 0, 100]])
    np.testing.assert_allclose(
        pad_conflicts(Terrain(pads, np.array([[10.0, 0, 170], [200, 0, 190]])), 20.0), [70]
    )
    assert not len(pad_conflicts(Terrain(pads), 20.0))
