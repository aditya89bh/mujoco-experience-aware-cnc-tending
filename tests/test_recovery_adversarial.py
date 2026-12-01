"""Unsafe recovery proposals are refused independently of any policy.

Each case is a proposal a careless or adversarial policy could make. The
eligibility checks refuse it from measured state, and where a proposal
would reach the machine or the planner anyway, the machine's interlocks
and the planner's collision checks still refuse it.
"""

import numpy as np
import pytest
from failure_helpers import cell, load

from cnc_tending.machine.controller import InterlockError
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.context import EpisodeHistory, build_context
from cnc_tending.recovery.eligibility import eligibility
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.safety import PartControl, safety_context
from cnc_tending.robot.kinematics import Pose
from cnc_tending.tending.cnc import CncCell


def _reasons(c: CncCell, action: A, **parameters: str) -> tuple[str, ...]:
    context = build_context(c, "test", "", (), EpisodeHistory(), 5, 60.0)
    return eligibility(Proposal(action, "adversarial", dict(parameters)),
                       safety_context(c), context).reasons


@pytest.fixture(scope="module")
def machining() -> CncCell:
    c = cell(machining_s=5.0)
    assert all(r.ok for r in load(c, ()))
    assert all(r.ok for r in c.withdraw())
    assert c._machine_op("close_door", "close_door").ok
    assert c._machine_op("start_machining", "start_machining").ok
    return c


def test_door_cannot_be_opened_during_machining(machining: CncCell) -> None:
    reasons = _reasons(machining, A.RETRY_DOOR, direction="open")
    assert "machining is running" in reasons
    assert any("no legal door open" in r for r in reasons)
    with pytest.raises(InterlockError):
        machining.machine.open_door_for_unloading()


def test_vise_cannot_be_released_without_a_verified_grasp(
        machining: CncCell) -> None:
    assert _reasons(machining, A.RETRY_CLAMP)
    with pytest.raises(InterlockError):
        machining.machine.unclamp()


def test_door_cannot_close_around_the_robot() -> None:
    c = cell()
    assert all(r.ok for r in load(c, (), until="enter_machine"))
    assert "robot inside the machine" in _reasons(c, A.RETRY_DOOR, direction="close")


def test_cannot_resume_into_clamping_without_valid_seating() -> None:
    c = cell()
    assert all(r.ok for r in load(c, (), until="release_on_fixture"))
    adr = c.model.joint("workpiece_free").qposadr[0]
    c.data.qpos[adr] += 0.006  # test setup: the part sits 6 mm off the seat
    c.robot.arm.step()
    assert not safety_context(c).seated
    assert "part is not correctly seated" in _reasons(c, A.RESUME_TASK, stage="clamp")
    assert _reasons(c, A.RESUME_TASK, stage="seat_workpiece") == ()


def test_cannot_continue_after_losing_the_part() -> None:
    c = cell()
    adr = c.model.joint("workpiece_free").qposadr[0]
    c.data.qpos[adr:adr + 3] = (-0.1, -0.35, 0.50)  # test setup: dropped on the table
    for _ in range(300):
        c.robot.arm.step()
    assert safety_context(c).part_control is PartControl.LOOSE
    assert "part is loose" in _reasons(c, A.RESUME_TASK, stage="transport_to_machine")
    assert _reasons(c, A.RETRY_GRASP)


def test_motion_through_known_obstacles_is_refused_by_the_planner() -> None:
    c = cell()
    wall = c.data.geom_xpos[c.model.geom("machine_right").id].copy()
    target = Pose(np.array((wall[0], -0.2, wall[2])), c.robot.tcp_pose().rotation)
    result = c.robot.move_to(target, "into_the_wall")
    assert not result.ok and result.reason.startswith("planning")
