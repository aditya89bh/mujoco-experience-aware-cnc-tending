"""Relative physical-state representation (representation/2)."""

import math

from memory_helpers import context, observation

from cnc_tending.memory.features import FeatureVector
from cnc_tending.memory.snapshot import snapshot
from cnc_tending.memory.v2.representation import (
    DROPPED,
    normalise_v2,
    relative,
    represent,
    seating_excess,
)


def test_seating_error_saturates_relative_to_tolerance() -> None:
    assert seating_excess(0.0) == 0.0
    assert seating_excess(0.002) == math.log(2)
    assert seating_excess(0.05) < 3.3 < 0.05 / 0.002
    within, far = seating_excess(0.001), seating_excess(0.01)
    assert within < math.log(2) < far


def test_relative_drops_redundant_and_renames() -> None:
    names = ["fixture.seating_error_m", "fixture.movable_jaw_n", "fixture.fixed_jaw_n",
             "contact.depth_m", "fixture.clamp_fraction"]
    vector = FeatureVector({n: 0.004 for n in names}, {n: True for n in names})
    out = relative(vector)
    assert set(out.values) == {"fixture.seating_excess", "fixture.clamp_fraction"}
    assert out.values["fixture.seating_excess"] == round(math.log(3), 9)
    assert not DROPPED & set(out.values)


def test_represent_from_snapshot_is_normalisable() -> None:
    seat = snapshot(context("seat_workpiece", obs=observation()))
    vector = represent(seat)
    assert "fixture.seating_excess" in vector.values
    assert "part.x_m" not in vector.values
    assert "fixture.seating_error_m" not in vector.values
    normalised = normalise_v2(vector)
    assert set(normalised.values) == set(vector.values)
