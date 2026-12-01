"""Physical recovery primitives."""

import numpy as np
import pytest
from failure_helpers import cell, load

from cnc_tending.manipulation.planning import MotionError
from cnc_tending.recovery.primitives import retreat
from cnc_tending.recovery.results import ActionStatus
from cnc_tending.recovery.safety import PartControl, safety_context
from cnc_tending.robot.franka import HOME_POSTURE


def test_retreat_carries_a_held_part_out_of_the_machine_and_home() -> None:
    c = cell()
    assert all(r.ok for r in load(c, (), until="enter_machine"))
    assert not safety_context(c).robot_clear_of_machine
    result = retreat(c, "align_with_fixture")
    assert result.status is ActionStatus.VERIFIED, result.reason
    s = safety_context(c)
    assert s.robot_clear_of_machine and s.part_control is PartControl.HELD
    assert np.allclose(c.robot.arm.q, HOME_POSTURE, atol=0.02)
    assert result.duration_s > 0


def test_retreat_reports_when_no_safe_motion_exists(
        monkeypatch: pytest.MonkeyPatch) -> None:
    c = cell()
    assert c.open_for_loading().ok

    def unplannable(*args: object, **kwargs: object) -> None:
        raise MotionError("no collision-free route")

    monkeypatch.setattr(c.robot.planner, "joint_route", unplannable)
    result = retreat(c, "transport_to_machine")
    assert result.status is ActionStatus.ATTEMPTED and not result.verified
    assert "no collision-free route" in result.reason
