"""Physical recovery primitives."""

import mujoco
import numpy as np
import pytest
from failure_helpers import cell, load

from cnc_tending.manipulation.planning import MotionError
from cnc_tending.recovery.primitives import retreat
from cnc_tending.recovery.results import ActionStatus
from cnc_tending.recovery.safety import PartControl, safety_context
from cnc_tending.recovery.stopping import safe_stop, verify_terminal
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


def test_safe_stop_of_an_idle_cell_and_of_a_held_part() -> None:
    c = cell()
    stop = safe_stop(c, "initialise")
    assert stop.status is ActionStatus.VERIFIED
    assert all(r.ok for r in load(c, (), until="enter_machine"))
    stop = safe_stop(c, "align_with_fixture", "test")
    assert stop.status is ActionStatus.VERIFIED, stop.reason
    assert verify_terminal(c).safety.part_control is PartControl.HELD


def test_a_dropped_part_is_a_stop_but_not_a_safe_one() -> None:
    c = cell()
    adr = c.model.joint("workpiece_free").qposadr[0]
    c.data.qpos[adr:adr + 3] = (-0.1, -0.35, 0.50)  # test setup: on the bare table
    mujoco.mj_forward(c.model, c.data)
    stop = safe_stop(c, "transport_to_machine")
    assert stop.status is ActionStatus.COMPLETED and "part is loose" in stop.reason


def test_safe_stop_halts_machining_with_the_part_clamped_behind_the_door() -> None:
    c = cell(machining_s=5.0)
    assert all(r.ok for r in load(c, ()))
    assert all(r.ok for r in c.withdraw())
    assert c._machine_op("close_door", "close_door").ok
    assert c._machine_op("start_machining", "start_machining").ok
    stop = safe_stop(c, "machining", "test stop")
    assert stop.status is ActionStatus.VERIFIED, stop.reason
    report = verify_terminal(c)
    assert report.safety.machine_state == "fault" and report.safety.door_closed
    assert report.safety.part_control is PartControl.CLAMPED
