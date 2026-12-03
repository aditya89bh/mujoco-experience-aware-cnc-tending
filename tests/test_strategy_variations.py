"""Controlled physical variations (Phase 6C item 08)."""

import math

import numpy as np
import pytest
from strategy_helpers import model_data

from cnc_tending.strategy.cell import new_strategy_cell
from cnc_tending.strategy.variations import (
    FRICTION,
    MASS_KG,
    PART_BODY,
    PhysicalVariation,
    build_part,
    sample,
)


def test_samples_are_reproducible_and_within_declared_ranges() -> None:
    dims = (0.07, 0.07, 0.07)
    assert sample(6010, dims) == sample(6010, dims)
    seen = [sample(s, dims) for s in range(6000, 6040)]
    assert len({v.mass_kg for v in seen}) == len(seen)
    for v in seen:
        assert v.mass_kg is not None and MASS_KG[0] <= v.mass_kg <= MASS_KG[1]
        assert v.friction is not None and FRICTION[0] <= v.friction <= FRICTION[1]
        assert all(abs(c) <= 0.4 * 0.035 + 1e-9 for c in v.com_offset_m[:2])
        assert abs(v.yaw_deg) <= 8.0
        assert PhysicalVariation.from_dict(v.to_dict()) == v


def test_no_variation_builds_the_unvaried_model() -> None:
    model, data = build_part("billet", 6001, PhysicalVariation.none())
    plain_model, plain_data = model_data("billet", 6001)
    body = model.body(PART_BODY).id
    assert np.array_equal(model.body_ipos[body], plain_model.body_ipos[body])
    assert model.body_mass[body] == plain_model.body_mass[body]
    assert np.array_equal(data.qpos, plain_data.qpos)


def test_variation_changes_the_physical_part() -> None:
    variation = PhysicalVariation(0.9, 0.4, (0.01, -0.005, 0.002), 6.0)
    model, data = build_part("billet", 6001, variation)
    body = model.body(PART_BODY).id
    assert model.body_mass[body] == pytest.approx(0.9)
    assert np.allclose(model.body_ipos[body], (0.01, -0.005, 0.002))
    geom = model.geom("workpiece").id
    assert model.geom_friction[geom][0] == pytest.approx(0.4)
    rotation = data.xmat[body].reshape(3, 3)
    assert math.degrees(math.atan2(rotation[1, 0], rotation[0, 0])) == pytest.approx(
        6.0, abs=0.5)


def test_centre_of_mass_outside_the_part_is_refused() -> None:
    with pytest.raises(ValueError):
        build_part("billet", 6001, PhysicalVariation(com_offset_m=(0.05, 0.0, 0.0)))


def test_controller_context_never_contains_the_variation() -> None:
    variation = PhysicalVariation(1.1, 0.35, (0.012, 0.0, 0.0), 3.0)
    cell = new_strategy_cell(*build_part("billet", 6001, variation))
    context = cell.context()
    values = {round(float(v), 6) for v in context.values()
              if isinstance(v, float)}
    assert not {1.1, 0.35, 0.012} & values
    assert not {"mass_kg", "friction", "com_offset_m"} & set(context)


def test_a_turned_start_does_not_turn_the_designed_orientation() -> None:
    from cnc_tending.strategy.variations import designed_rotation, varied_cell

    cell = varied_cell("billet", 6001, PhysicalVariation(yaw_deg=6.0))
    assert np.allclose(cell.expected_rotation, designed_rotation("billet"))
    measured = cell.robot.part_pose().rotation
    turn = math.degrees(math.atan2(measured[1, 0], measured[0, 0]))
    assert math.isclose(turn, 6.0, abs_tol=0.3)
    assert math.isclose(cell.part_view().yaw_offset_deg, turn, abs_tol=1e-6)


def test_fixture_variation_moves_the_vise_and_leaves_the_part_sample() -> None:
    from cnc_tending.strategy.variations import varied_cell, with_fixture

    base = sample(6001, (0.07, 0.07, 0.07))
    varied = with_fixture(base, 6001)
    assert varied == with_fixture(base, 6001)                 # reproducible
    assert (varied.mass_kg, varied.friction, varied.yaw_deg) == (
        base.mass_kg, base.friction, base.yaw_deg)
    assert max(abs(v) for v in varied.fixture_offset_m) <= 0.01
    nominal = varied_cell("billet", 6001, PhysicalVariation.none())
    moved = varied_cell("billet", 6001,
                        PhysicalVariation(fixture_offset_m=(0.01, -0.008)))
    shift = moved.part_target(clamped=False) - nominal.part_target(clamped=False)
    assert np.allclose(shift, (0.01, -0.008, 0.0))
    assert PhysicalVariation.from_dict(varied.to_dict()) == varied
