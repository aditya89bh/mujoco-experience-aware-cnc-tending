"""Transport and slip recovery."""

import math

from failure_helpers import cell, load

from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.manipulation.trajectory import HELD_LIMITS
from cnc_tending.recovery.results import ActionStatus
from cnc_tending.recovery.transport import (
    CAREFUL_LIMITS,
    GraspState,
    assess_slip,
    regrasp,
    replan_transport,
    stabilise,
)


def test_slip_assessment_classifies_grasp_states() -> None:
    c = cell()
    assert assess_slip(c).state is GraspState.LOST_ON_SUPPORT  # never grasped
    assert all(r.ok for r in c.acquire())
    secure = assess_slip(c)
    assert secure.state is GraspState.SECURE
    assert secure.translation_m < 0.002 and secure.rotation_rad < math.radians(2)
    # A held part whose recorded in-hand pose no longer matches is shifted.
    assert c.robot.held is not None
    c.robot.held.tcp_from_object.position[2] += 0.02
    assert assess_slip(c).state is GraspState.SHIFTED
    c.robot.gripper.open()
    for _ in range(500):
        c.robot.arm.step()
    assert assess_slip(c).state in (GraspState.LOST_ON_SUPPORT, GraspState.LOST)


def test_stabilising_a_held_part_slows_later_carries() -> None:
    c = cell()
    assert all(r.ok for r in c.acquire())
    result = stabilise(c, "transport_to_machine")
    assert result.status is ActionStatus.VERIFIED
    assert not result.resume_stage  # held, but the carry is not done
    assert c.robot.held_limits == CAREFUL_LIMITS
    assert CAREFUL_LIMITS.max_tcp_speed_m_s < HELD_LIMITS.max_tcp_speed_m_s
    assert c.robot.config.gripper.force_n == 20.0  # force is not raised


def test_a_part_that_falls_out_is_not_stabilised() -> None:
    config = FailureScenarioConfig(FailureId.F06, Severity.HIGH)
    c = cell()
    injector = FailureInjector([plan(config, "billet")])
    hooks = injector.attach(c, "billet", 0)
    assert all(r.ok for r in load(c, hooks, until="lift"))
    assert not all(r.ok for r in c.enter_machine())  # the slip is detected
    result = stabilise(c, "transport_to_machine")
    assert result.status is ActionStatus.COMPLETED
    assert assess_slip(c).state is GraspState.LOST_ON_SUPPORT
    assert c.robot.held is None
    injector.finish()


def test_a_part_dropped_back_on_the_tray_is_regrasped() -> None:
    config = FailureScenarioConfig(FailureId.F06, Severity.HIGH)
    c = cell()
    injector = FailureInjector([plan(config, "billet")])
    hooks = injector.attach(c, "billet", 0)
    assert all(r.ok for r in load(c, hooks, until="lift"))
    assert not all(r.ok for r in c.enter_machine())
    assert not stabilise(c, "transport_to_machine").verified
    result = regrasp(c, "transport_to_machine", [])
    assert result.status is ActionStatus.VERIFIED, result.reason
    assert result.resume_stage == "verify_grasp"
    assert assess_slip(c).state is GraspState.SECURE
    injector.finish()


def test_a_shifted_part_is_set_down_and_regrasped() -> None:
    c = cell()
    assert all(r.ok for r in c.acquire())
    result = regrasp(c, "transport_to_machine", [])
    assert result.status is ActionStatus.VERIFIED, result.reason
    assert c.robot.gripper.contact().both and not c.robot.touching("input_tray")


def test_a_lost_part_is_not_chased() -> None:
    c = cell()
    adr = c.model.joint("workpiece_free").qposadr[0]
    c.data.qpos[adr:adr + 3] = (-0.1, -0.35, 0.50)  # test setup: on the bare table
    for _ in range(300):
        c.robot.arm.step()
    result = regrasp(c, "transport_to_machine", [])
    assert result.status is ActionStatus.ATTEMPTED
    assert "not retrievable" in result.reason


def test_transport_is_replanned_from_the_current_state_at_reduced_speed() -> None:
    nominal = cell()
    assert nominal.open_for_loading().ok and all(r.ok for r in nominal.acquire())
    base = replan_transport(nominal, "transport_to_machine")
    assert base.status is ActionStatus.VERIFIED, base.reason
    assert base.resume_stage == "align_with_fixture"
    careful = cell()
    assert careful.open_for_loading().ok and all(r.ok for r in careful.acquire())
    assert stabilise(careful, "transport_to_machine").verified
    slow = replan_transport(careful, "transport_to_machine")
    assert slow.status is ActionStatus.VERIFIED, slow.reason
    assert slow.duration_s > 1.3 * base.duration_s


def test_replanning_needs_a_held_part() -> None:
    result = replan_transport(cell(), "transport_to_machine")
    assert result.status is ActionStatus.ATTEMPTED
