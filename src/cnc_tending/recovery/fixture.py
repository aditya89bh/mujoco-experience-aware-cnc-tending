"""Fixture and seating recovery.

The fixture is a known object whose pose the cell measures the same way
it measures the part: from exact simulator state, standing in for a
fixture probe. Unknown objects (an obstacle, debris) are not measured;
the controller only learns of them through contact.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from cnc_tending.environment.geometry import refit_body_bvh
from cnc_tending.fixtures.vise import (
    FIXED_JAW_GEOM,
    FIXTURE_BASE_GEOM,
    MOVABLE_JAW_GEOM,
    FixtureGeometry,
    fixture_geometry,
)
from cnc_tending.manipulation.grasping import StageResult
from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.grasp import (
    estimate_part,
    grasp_yaw_offset,
    rotation_angle,
    symmetric_seat_target,
    turned,
)
from cnc_tending.recovery.primitives import retreat
from cnc_tending.recovery.results import ActionResult, ActionStatus
from cnc_tending.recovery.transport import GraspState, assess_slip, carry_rotation
from cnc_tending.robot.kinematics import Pose
from cnc_tending.tending.cnc import VISE_SUPPORTS, CncCell

RECALIBRATE_M = 0.0005


def fixture_offset(old: FixtureGeometry, new: FixtureGeometry) -> np.ndarray:
    return np.array((new.centre_x - old.centre_x,
                     new.fixed_jaw_face_y - old.fixed_jaw_face_y,
                     new.base_top_z - old.base_top_z))


def recalibrate_fixture(cell: CncCell, stage: str) -> ActionResult:
    """Measure the vise and, if it is away from the cell's calibration,
    update the robot's seat targets, the machine's seating reference and
    the planning model's copy of the vise (with its collision hierarchy
    refitted). Verified when calibration and measurement agree."""
    start = float(cell.data.time)
    measured = fixture_geometry(cell.model)
    offset = fixture_offset(cell.vise, measured)
    measurements = {"offset_x_m": float(offset[0]), "offset_y_m": float(offset[1]),
                    "offset_z_m": float(offset[2])}
    if float(np.max(np.abs(offset))) > RECALIBRATE_M:
        cell.vise = measured
        cell.machine._fixture = measured
        checker = cell.robot.checker.model
        bodies = set()
        for name in (FIXTURE_BASE_GEOM, FIXED_JAW_GEOM):
            geom = cell.model.geom(name).id
            checker.geom_pos[geom] = cell.model.geom_pos[geom]
            bodies.add(int(cell.model.geom_bodyid[geom]))
        jaw = int(cell.model.geom_bodyid[cell.model.geom(MOVABLE_JAW_GEOM).id])
        checker.body_pos[jaw] = cell.model.body_pos[jaw]
        for body in bodies:
            refit_body_bvh(checker, body)
    agreed = float(np.max(np.abs(fixture_offset(cell.vise, measured)))) <= RECALIBRATE_M
    return ActionResult(RecoveryAction.REOBSERVE, stage,
                        ActionStatus.VERIFIED if agreed else ActionStatus.COMPLETED,
                        "fixture recalibrated" if np.max(np.abs(offset)) >
                        RECALIBRATE_M else "fixture as calibrated", start_s=start,
                        end_s=float(cell.data.time), measurements=measurements)


ENTRY_RAISES_M = (0.05, 0.10)


def reroute_entry(cell: CncCell, stage: str, raise_m: float) -> ActionResult:
    """Enter the machine again along raised waypoints after the approach
    was blocked by something the planner does not know about.

    The held part is lifted clear and carried out of the machine (safe
    retreat, stopping outside the door), up by ``raise_m`` outside it,
    across to above the seat at that height, and straight down to the
    nominal approach height above the seat. Every leg is a straight,
    collision-checked, tracking- and contact-monitored move. Verified when
    the arm arrives above the seat with the part still held securely and
    touching nothing. The obstacle itself is not moved or removed."""
    start = float(cell.data.time)
    robot = cell.robot
    back = retreat(cell, stage, home=False)
    if not back.verified:
        return ActionResult(RecoveryAction.REPLAN, stage, ActionStatus.ATTEMPTED,
                            f"could not withdraw: {back.reason}", start_s=start,
                            end_s=float(cell.data.time))
    robot.refresh_held()
    rotation = carry_rotation(cell)
    above = cell.above_seat(rotation)
    via = cell.door_via(rotation)
    raised_via = Pose(via.position + (0, 0, raise_m), via.rotation)
    raised_above = Pose(above.position + (0, 0, raise_m), above.rotation)
    steps: list[StageResult] = []
    for pose, label in ((raised_via, "raise_at_door"), (raised_above, "raised_entry"),
                        (above, "descend_to_seat")):
        if steps and not steps[-1].ok:
            break
        steps.append(robot.move_linear(pose, label))
    end = float(cell.data.time)
    failed = next((s for s in steps if not s.ok), None)
    measurements = {"raise_m": raise_m}
    if failed is not None:
        robot.arm.hold()
        return ActionResult(RecoveryAction.REPLAN, stage, ActionStatus.COMPLETED,
                            f"{failed.stage}: {failed.reason}", start_s=start,
                            end_s=end, retry_eligible=True, measurements=measurements)
    if assess_slip(cell).state is not GraspState.SECURE:
        return ActionResult(RecoveryAction.REPLAN, stage, ActionStatus.COMPLETED,
                            "part no longer held securely", start_s=start, end_s=end,
                            measurements=measurements)
    return ActionResult(RecoveryAction.REPLAN, stage, ActionStatus.VERIFIED, "ok",
                        start_s=start, end_s=end, resume_stage="seat_workpiece",
                        measurements=measurements)


RESEAT_LIFT_M = 0.03


def _grasp_on_fixture(cell: CncCell) -> list[StageResult]:
    """Grasp a part resting in the open vise, turned to its observed yaw."""
    robot = cell.robot
    estimate = estimate_part(cell)
    rotation = turned(cell.grasp_rotations[0], grasp_yaw_offset(cell, estimate))
    robot.source_support = "fixture_base"
    steps = [robot.open_gripper()]
    sequence: list[Callable[[], StageResult]] = [
        robot.retreat, lambda: robot.approach([rotation]), robot.align,
        robot.close_and_verify]
    for step in sequence:
        if not steps[-1].ok:
            break
        steps.append(step())
    return steps


def reseat(cell: CncCell, stage: str) -> ActionResult:
    """Lift a badly seated part from the open vise and seat it again.

    A part still in the hand (insertion stopped) is used as held; a part
    already released on the fixture is grasped there first, turned to its
    observed yaw. The part is lifted just clear of the base and jaws, the
    fixture is measured again, and the nominal insertion (which squares the
    part from its measured in-hand rotation), contact check, release and
    seating verification run again. Verified only when both the robot's
    seating check and the machine's own seating measurement pass; the task
    then continues with clamping."""
    start = float(cell.data.time)
    robot = cell.robot
    steps: list[StageResult] = []
    if not robot.gripper.contact().both:
        steps += _grasp_on_fixture(cell)
    else:
        robot.refresh_held()
    if all(s.ok for s in steps):
        # Straight up to the nominal approach height above the seat, clear of
        # the jaw tops, where the nominal insertion starts.
        tcp = robot.tcp_pose()
        height = max(float(cell.above_seat(tcp.rotation).position[2]),
                     float(tcp.position[2]) + RESEAT_LIFT_M)
        up = Pose(np.array((tcp.position[0], tcp.position[1], height)), tcp.rotation)
        steps.append(robot.move_linear(up, "reseat_lift", VISE_SUPPORTS))
    if all(s.ok for s in steps):
        recalibrate_fixture(cell, stage)
        reorient_seat_target(cell, stage)
        sequence: list[Callable[[], StageResult]] = [
            cell.insert, cell.verify_contact, cell.release_on_fixture,
            cell.verify_seating]
        for step in sequence:
            steps.append(step())
            if not steps[-1].ok:
                break
    end = float(cell.data.time)
    failed = next((s for s in steps if not s.ok), None)
    if failed is not None:
        robot.arm.hold()
        return ActionResult(RecoveryAction.RESEAT, stage, ActionStatus.COMPLETED,
                            f"{failed.stage}: {failed.reason}", start_s=start,
                            end_s=end, retry_eligible=True)
    seating = steps[-1].metrics
    problem = cell.machine.seating_problem()
    if problem is not None:  # the machine's own seating measurement decides too
        return ActionResult(RecoveryAction.RESEAT, stage, ActionStatus.COMPLETED,
                            f"machine: {problem}", start_s=start, end_s=end,
                            retry_eligible=True)
    return ActionResult(RecoveryAction.RESEAT, stage, ActionStatus.VERIFIED, "ok",
                        start_s=start, end_s=end, resume_stage="clamp",
                        measurements={k: v for k, v in seating.items()
                                      if k in ("position_error_m", "yaw_rad",
                                               "tilt_rad")})


def reorient_seat_target(cell: CncCell, stage: str) -> ActionResult:
    """Recalculate the seat orientation for the part as held (see
    ``symmetric_seat_target``) before (re)seating."""
    start = float(cell.data.time)
    target = symmetric_seat_target(cell)
    turn = rotation_angle(np.asarray(cell.expected_rotation).T @ target)
    cell.expected_rotation = target
    return ActionResult(RecoveryAction.RECALCULATE_GRASP, stage, ActionStatus.VERIFIED,
                        "seat orientation recalculated", start_s=start, end_s=start,
                        measurements={"turn_rad": turn})


def recover_clamp_displacement(cell: CncCell, stage: str) -> ActionResult:
    """Recover a part displaced while the vise closed (or clamped out of
    tolerance), before machining.

    The robot grasps the part where it lies in the vise (turned to its
    observed yaw); the machine opens the vise only once it measures that
    grasp (``release_for_reseat``); the part is then reseated with the
    nominal insertion and verified by the robot and the machine. Verified
    when reseated; the task resumes with clamping. Never used once
    machining has started (the machine refuses)."""
    start = float(cell.data.time)
    steps = _grasp_on_fixture(cell)
    if all(s.ok for s in steps):
        steps.append(cell._machine_op("release_for_reseat", "release_for_reseat"))
    failed = next((s for s in steps if not s.ok), None)
    if failed is not None:
        cell.robot.arm.hold()
        return ActionResult(RecoveryAction.RESEAT, stage, ActionStatus.COMPLETED,
                            f"{failed.stage}: {failed.reason}", start_s=start,
                            end_s=float(cell.data.time), retry_eligible=True)
    result = reseat(cell, stage)
    return ActionResult(RecoveryAction.RESEAT, stage, result.status, result.reason,
                        start_s=start, end_s=result.end_s,
                        retry_eligible=result.retry_eligible,
                        resume_stage=result.resume_stage,
                        measurements=result.measurements)
