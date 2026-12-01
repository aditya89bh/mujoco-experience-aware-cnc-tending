"""Transport and slip recovery."""

import math

from failure_helpers import cell

from cnc_tending.recovery.transport import GraspState, assess_slip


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
