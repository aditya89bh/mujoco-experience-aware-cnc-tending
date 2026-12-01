"""Fixture and seating recovery.

The fixture is a known object whose pose the cell measures the same way
it measures the part: from exact simulator state, standing in for a
fixture probe. Unknown objects (an obstacle, debris) are not measured;
the controller only learns of them through contact.
"""

from __future__ import annotations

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
from cnc_tending.recovery.primitives import retreat
from cnc_tending.recovery.results import ActionResult, ActionStatus
from cnc_tending.recovery.transport import GraspState, assess_slip, carry_rotation
from cnc_tending.robot.kinematics import Pose
from cnc_tending.tending.cnc import CncCell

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
