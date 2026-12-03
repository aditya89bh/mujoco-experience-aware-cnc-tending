"""Geometry- and symmetry-aware compatibility and similarity (geometry/2)."""

import math

from cnc_tending.memory.action import ActionRepresentation
from cnc_tending.memory.normalization import NormalisedVector
from cnc_tending.memory.v2.geometry import (
    cross_shape_allowed,
    parameters_valid_v2,
    physical_similarity_v2,
    shape_factor,
)


def test_cross_shape_only_for_machine_level_recoveries() -> None:
    assert cross_shape_allowed("prepare_machine")
    assert cross_shape_allowed("close_door")
    for stage in ("acquire_workpiece", "transport_to_machine", "seat_workpiece",
                  "clamp", "extract"):
        assert not cross_shape_allowed(stage)
    assert shape_factor("billet", "billet") == 1.0
    assert shape_factor("billet", "cylinder") < 1.0


def test_parameter_bounds_follow_v2_grid() -> None:
    def a(raise_m: float) -> ActionRepresentation:
        return ActionRepresentation("reroute", "replan", f"reroute@{raise_m}",
                                    (("raise_m", raise_m),), (), "", ())
    assert parameters_valid_v2(a(0.075))
    assert not parameters_valid_v2(a(0.2))


def test_unobservable_yaw_does_not_reduce_coverage() -> None:
    names = ["part.rel_tcp_z_m", "part.yaw_sin", "grasp.stability"]
    cylinder = NormalisedVector({n: 0.0 for n in names},
                                {"part.rel_tcp_z_m": True, "part.yaw_sin": False,
                                 "grasp.stability": True})
    same = physical_similarity_v2(cylinder, cylinder)
    assert same.similarity == 1.0 and same.coverage == 1.0
    moved = NormalisedVector({**cylinder.values, "part.rel_tcp_z_m": 1.0},
                             cylinder.valid)
    near = physical_similarity_v2(cylinder, moved)
    assert math.isclose(near.distance, math.sqrt(1 / 2))
