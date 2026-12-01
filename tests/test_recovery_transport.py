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
    assert result.status is ActionStatus.VERIFIED and result.resume_stage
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
