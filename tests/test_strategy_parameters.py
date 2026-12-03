"""Action parameters (Phase 6C item 02)."""

import pytest

from cnc_tending.manipulation.grasping import GraspSettings
from cnc_tending.manipulation.trajectory import HELD_LIMITS
from cnc_tending.strategy.parameters import (
    NOMINAL,
    ActionOption,
    CarryParameters,
    GripParameters,
    InsertionParameters,
    from_dict,
)
from cnc_tending.tending.cnc import APPROACH_HEIGHT_M, DOOR_VIA_Y, GRASP_TILT_DEG


def test_defaults_reproduce_the_validated_cycle() -> None:
    grip, carry, insertion = NOMINAL["grip"], NOMINAL["carry"], NOMINAL["insertion"]
    assert isinstance(grip, GripParameters) and isinstance(carry, CarryParameters)
    assert isinstance(insertion, InsertionParameters)
    assert grip.offset_m == 0 and grip.closing == 0
    assert grip.depth_m == GraspSettings().engagement_m
    assert grip.tilt_deg == GRASP_TILT_DEG
    assert carry.speed_m_s == HELD_LIMITS.max_tcp_speed_m_s
    assert carry.acceleration_m_s2 == HELD_LIMITS.max_tcp_acceleration_m_s2
    assert insertion.approach_height_m == APPROACH_HEIGHT_M
    assert insertion.door_via_y_m == DOOR_VIA_Y and insertion.align_height_m == 0
    for parameters in NOMINAL.values():
        assert parameters.violations() == []


@pytest.mark.parametrize("parameters", [
    GripParameters(offset_m=0.03), GripParameters(depth_m=0.004),
    GripParameters(tilt_deg=60.0), GripParameters(closing=2),
    CarryParameters(speed_m_s=0.6), CarryParameters(acceleration_m_s2=0.1),
    InsertionParameters(approach_height_m=0.3),
    InsertionParameters(descent_speed_m_s=0.5)])
def test_values_outside_declared_limits_are_reported(parameters: object) -> None:
    assert parameters.violations()  # type: ignore[attr-defined]


def test_round_trip_and_labels() -> None:
    option = ActionOption("offset+10", GripParameters(offset_m=0.01, depth_m=0.02))
    data = option.to_dict()
    assert data["choice"] == "grip"
    assert ActionOption.from_dict(data) == option
    assert option.parameters.label().startswith("grip(offset_m=0.01,")
    with pytest.raises(ValueError):
        from_dict("carry", {"speed_m_s": 0.2, "colour": 1})
