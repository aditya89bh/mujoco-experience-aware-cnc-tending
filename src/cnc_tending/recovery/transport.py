"""Transport and slip recovery.

Slip is assessed from the controller's own measurements: finger contacts
and the part's measured pose in the hand compared with the pose recorded
when the grasp was verified. Recovery holds the arm, lets the situation
settle, and then continues, regrasps from a support, or escalates.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from cnc_tending.manipulation.grasping import StageResult
from cnc_tending.manipulation.trajectory import HELD_LIMITS, MotionLimits
from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.grasp import (
    TriedGrasp,
    retry_grasp,
    rotation_angle,
    symmetric_seat_target,
)
from cnc_tending.recovery.results import ActionResult, ActionStatus
from cnc_tending.robot.kinematics import Pose
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.observations import SUPPORTS

MINOR_TRANSLATION_M = 0.010
MINOR_ROTATION_RAD = math.radians(10.0)


class GraspState(StrEnum):
    SECURE = "secure"                # both fingers, small in-hand motion
    SHIFTED = "shifted"              # both fingers, large translation
    ROTATED = "rotated"              # both fingers, large rotation in the hand
    PARTIAL = "partial"              # one finger only
    LOST_ON_SUPPORT = "lost_on_support"  # out of the hand, on a known support
    LOST = "lost"                    # out of the hand, on no known support


@dataclass(frozen=True)
class SlipAssessment:
    state: GraspState
    translation_m: float
    rotation_rad: float
    forces_n: tuple[float, float]
    supports: tuple[str, ...]

    def to_measurements(self) -> dict[str, float]:
        return {"slip_translation_m": self.translation_m,
                "slip_rotation_rad": self.rotation_rad,
                "left_force_n": self.forces_n[0], "right_force_n": self.forces_n[1]}


def assess_slip(cell: CncCell) -> SlipAssessment:
    """Classify the grasp against the in-hand pose recorded at the last
    verified grasp (``robot.held``)."""
    robot = cell.robot
    contact = robot.gripper.contact()
    forces = (contact.left_force_n, contact.right_force_n)
    supports = tuple(s for s in SUPPORTS if robot.touching(s))
    translation = rotation = float("nan")
    if robot.held is not None:
        reference = robot.held.tcp_from_object
        tcp = cell.data.site_xmat[cell.model.site("tcp").id].reshape(3, 3)
        relative = reference.rotation.T @ (tcp.T @ robot.part_pose().rotation)
        translation = float(np.linalg.norm(robot.part_in_tcp() - reference.position))
        rotation = math.acos(max(-1.0, min(1.0, (float(np.trace(relative)) - 1) / 2)))
    if contact.both:
        if robot.held is None or translation > MINOR_TRANSLATION_M:
            state = GraspState.SHIFTED
        elif rotation > MINOR_ROTATION_RAD:
            state = GraspState.ROTATED
        else:
            state = GraspState.SECURE
    elif max(forces) > 0.0:
        state = GraspState.PARTIAL
    else:
        state = GraspState.LOST_ON_SUPPORT if supports else GraspState.LOST
    return SlipAssessment(state, translation, rotation, forces, supports)


SETTLE_TIMEOUT_S = 0.5
SETTLED_SPEED_M_S = 2e-3
# After a slip, carry at half the validated held-transfer limits.
CAREFUL_LIMITS = MotionLimits(max_tcp_speed_m_s=HELD_LIMITS.max_tcp_speed_m_s / 2,
                              max_tcp_acceleration_m_s2=(
                                  HELD_LIMITS.max_tcp_acceleration_m_s2 / 2))
HELD_STATES = frozenset({GraspState.SECURE, GraspState.SHIFTED, GraspState.ROTATED})


def stabilise(cell: CncCell, stage: str,
              settle_timeout_s: float = SETTLE_TIMEOUT_S) -> ActionResult:
    """Stop the arm and hold the part still, then reassess the grasp.

    The arm holds its measured position (a controlled stop: commanded
    velocity and acceleration zero) until the part has come to rest, within
    a bounded time. If both fingers still hold the part, its in-hand pose is
    re-measured for the planners and later carries use half the validated
    held-transfer speed and acceleration; gripper force stays at its
    validated value. Verified when the part is held and at rest."""
    start = float(cell.data.time)
    robot = cell.robot
    robot.arm.hold()
    while cell.data.time - start < settle_timeout_s:
        robot.arm.step()
        if robot.part_speed() < SETTLED_SPEED_M_S and \
                cell.data.time - start > 0.05:
            break
    assessment = assess_slip(cell)
    end = float(cell.data.time)
    measurements = assessment.to_measurements()
    if assessment.state in HELD_STATES and robot.part_speed() < SETTLED_SPEED_M_S:
        if robot.held is not None:
            robot.refresh_held()
        robot.held_limits = CAREFUL_LIMITS
        return ActionResult(RecoveryAction.STABILISE, stage, ActionStatus.VERIFIED,
                            f"held ({assessment.state.value})", start_s=start,
                            end_s=end,
                            measurements={k: v for k, v in measurements.items()
                                          if math.isfinite(v)})
    if assessment.state not in HELD_STATES:
        robot.held = None
    return ActionResult(RecoveryAction.STABILISE, stage, ActionStatus.COMPLETED,
                        f"part {assessment.state.value}", start_s=start, end_s=end,
                        measurements={k: v for k, v in measurements.items()
                                      if math.isfinite(v)})


SET_DOWN_SUPPORT = "input_tray"


def _tray_target(cell: CncCell) -> np.ndarray:
    """Part centre resting at the middle of the input tray."""
    model, data = cell.model, cell.data
    tray = model.geom(SET_DOWN_SUPPORT).id
    centre = data.geom_xpos[tray].copy()
    centre[2] += model.geom_size[tray][2] + cell.robot.part_extents()[2] / 2
    return np.asarray(centre, dtype=float)


def set_down(cell: CncCell, stage: str) -> ActionResult:
    """Carry a part held by both fingers to the input tray and set it down
    (planned carry, placement and release, then a vertical retreat)."""
    start = float(cell.data.time)
    robot = cell.robot
    robot.refresh_held()
    if robot.grasp_rotation is None:
        robot.grasp_rotation = robot.tcp_pose().rotation
    target = _tray_target(cell)
    steps = [robot.transport(target)]
    sequence: list[Callable[[], StageResult]] = [
        lambda: robot.place(target, SET_DOWN_SUPPORT),
        lambda: robot.release(SET_DOWN_SUPPORT), robot.retreat]
    for step in sequence:
        if not steps[-1].ok:
            break
        steps.append(step())
    failed = next((s for s in steps if not s.ok), None)
    end = float(cell.data.time)
    if failed is not None:
        robot.arm.hold()
        return ActionResult(RecoveryAction.REGRASP, stage, ActionStatus.COMPLETED,
                            f"set-down {failed.stage}: {failed.reason}",
                            start_s=start, end_s=end)
    return ActionResult(RecoveryAction.REGRASP, stage, ActionStatus.VERIFIED,
                        "set down on the input tray", start_s=start, end_s=end)


def regrasp(cell: CncCell, stage: str, tried: list[TriedGrasp]) -> ActionResult:
    """Get a secure grasp again after a slip.

    A part still held by both fingers is first set down on the input tray;
    a part that has fallen onto a known support is picked up from there.
    A part hanging from one finger is never released in mid-air, and a part
    on no known support is not chased: both need escalation."""
    start = float(cell.data.time)
    assessment = assess_slip(cell)
    if assessment.state is GraspState.PARTIAL:
        return ActionResult(RecoveryAction.REGRASP, stage, ActionStatus.ATTEMPTED,
                            "part held by one finger: will not release it in "
                            "mid-air", start_s=start, end_s=start)
    if assessment.state is GraspState.LOST:
        return ActionResult(RecoveryAction.REGRASP, stage, ActionStatus.ATTEMPTED,
                            "part on no known support: not retrievable",
                            start_s=start, end_s=start)
    if assessment.state in HELD_STATES:
        placed = set_down(cell, stage)
        if not placed.verified:
            return placed
    retry = retry_grasp(cell, stage, tried)
    return ActionResult(RecoveryAction.REGRASP, stage, retry.status, retry.reason,
                        start_s=start, end_s=retry.end_s,
                        retry_eligible=retry.retry_eligible,
                        resume_stage="verify_grasp" if retry.verified else "",
                        measurements=retry.measurements)


def carry_rotation(cell: CncCell) -> np.ndarray:
    """TCP orientation for carrying the held part to the vise: the one that
    holds the part in its (symmetry-aware) seat orientation, so the wrist
    arrives at the seat as in the nominal cycle whichever way the part was
    grasped."""
    robot = cell.robot
    if robot.held is None:
        return np.asarray(robot.tcp_pose().rotation, dtype=float)
    target = symmetric_seat_target(cell)
    return np.asarray(target @ robot.held.tcp_from_object.rotation.T, dtype=float)


REORIENT_TOLERANCE_RAD = math.radians(2.0)


def orient_for_carry(cell: CncCell, lift_m: float = 0.0) -> StageResult | None:
    """Turn the wrist, carrying the part, to the carry orientation (seat
    planning assumes the wrist already holds it), rising ``lift_m`` in the
    same collision-checked move. Commits the cell to the matching seat
    orientation. None if no turn was needed."""
    robot = cell.robot
    rotation = carry_rotation(cell)
    cell.expected_rotation = symmetric_seat_target(cell)
    if rotation_angle(robot.tcp_pose().rotation.T @ rotation) <= REORIENT_TOLERANCE_RAD:
        return None
    goal = robot.tcp_pose().position + (0.0, 0.0, lift_m)
    return robot.move_to(Pose(goal, rotation), "orient_for_carry")


def replan_transport(cell: CncCell, stage: str) -> ActionResult:
    """Plan and execute a new carry to the machine door from the current
    state: the in-hand pose is re-measured first, and the route is planned
    from the arm's present configuration with RRT-Connect, the nominal
    collision checks, and the current held-transfer limits (halved after a
    slip). Verified when the arm is at the door with the part still held
    securely; the task can then continue with the fixture alignment."""
    start = float(cell.data.time)
    robot = cell.robot
    if not robot.gripper.contact().both or robot.held is None:
        return ActionResult(RecoveryAction.REPLAN, stage, ActionStatus.ATTEMPTED,
                            "no part held to carry", start_s=start, end_s=start)
    robot.refresh_held()
    turn = orient_for_carry(cell)
    if turn is not None and not turn.ok:
        robot.arm.hold()
        return ActionResult(RecoveryAction.REPLAN, stage, ActionStatus.ATTEMPTED,
                            f"{turn.stage}: {turn.reason}", start_s=start,
                            end_s=float(cell.data.time))
    route = cell._route_to_door(True, carry_rotation(cell))
    end = float(cell.data.time)
    if not route.ok:
        robot.arm.hold()
        status = ActionStatus.ATTEMPTED if route.reason.startswith("planning") \
            else ActionStatus.COMPLETED
        return ActionResult(RecoveryAction.REPLAN, stage, status,
                            f"{route.stage}: {route.reason}", start_s=start, end_s=end,
                            retry_eligible=status is ActionStatus.COMPLETED)
    assessment = assess_slip(cell)
    measurements = {k: v for k, v in assessment.to_measurements().items()
                    if math.isfinite(v)}
    if assessment.state is not GraspState.SECURE:
        return ActionResult(RecoveryAction.REPLAN, stage, ActionStatus.COMPLETED,
                            f"arrived with the part {assessment.state.value}",
                            start_s=start, end_s=end, measurements=measurements)
    return ActionResult(RecoveryAction.REPLAN, stage, ActionStatus.VERIFIED, "ok",
                        start_s=start, end_s=end, resume_stage="align_with_fixture",
                        measurements=measurements)
