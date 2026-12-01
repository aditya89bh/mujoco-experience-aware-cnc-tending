"""Physical recovery primitives shared by every recovery policy.

Each primitive drives the arm, gripper or machine only through the nominal
actuators and planners, with the nominal collision checks, tracking and
contact monitoring, and reports an ``ActionResult`` whose status depends
on a measured postcondition, not on the motion merely finishing.
"""

from __future__ import annotations

import numpy as np

from cnc_tending.manipulation.grasping import StageResult
from cnc_tending.manipulation.planning import MotionError
from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.results import ActionResult, ActionStatus
from cnc_tending.recovery.safety import PartControl, safety_context
from cnc_tending.robot.franka import HOME_POSTURE
from cnc_tending.tending.cnc import CncCell

HOME_TOLERANCE_RAD = 0.02
RETREAT_TIMEOUT_S = 40.0


def sync_grasp(cell: CncCell) -> bool:
    """Match the controller's held-object model to the measured grasp: re-
    measure the part in the hand if both fingers press it, forget it if not."""
    robot = cell.robot
    if robot.gripper.contact().both:
        if robot.held is not None:
            robot.refresh_held()
        return robot.held is not None
    robot.held = None
    return False


def _home(cell: CncCell, label: str) -> StageResult:
    robot = cell.robot
    robot.checker.set_scene(cell.data.qpos)
    context = robot._context(())
    start = float(cell.data.time)
    try:
        trajectory = robot.planner.joint_route(robot.arm.q, np.array(HOME_POSTURE),
                                               context, label)
    except MotionError as error:
        return StageResult(label, False, f"planning: {error}", start, start)
    held = robot.held is not None
    return robot._execute(label, trajectory, context.allowed or robot.checker.allowed,
                          monitor_part=held, slip=held)


NEAR_PART_M = 0.1


def _near_part(cell: CncCell) -> bool:
    """The TCP is within the approach height above the part's top."""
    robot = cell.robot
    top = robot.part_pose().position[2] + robot.part_extents()[2] / 2
    tcp = robot.tcp_pose().position
    horizontal = float(np.linalg.norm(tcp[:2] - robot.part_pose().position[:2]))
    return horizontal < NEAR_PART_M and tcp[2] - top < robot.settings.approach_height_m


def retreat(cell: CncCell, stage: str, timeout_s: float = RETREAT_TIMEOUT_S
            ) -> ActionResult:
    """Withdraw to the home posture: out of the machine first (up to the
    approach height, then out through the door), then a planned joint route
    home. A held part is carried with slip monitoring. Verified when the
    robot is clear of the machine, at home and still in control of anything
    it was holding. If no safe motion exists the result says so, and the
    caller must escalate rather than assume retreat is possible."""
    start = float(cell.data.time)
    robot = cell.robot
    robot.arm.hold()
    holding = sync_grasp(cell)
    steps: list[StageResult] = []
    if not safety_context(cell).robot_clear_of_machine:
        rotation = robot.tcp_pose().rotation
        tcp = robot.tcp_pose().position
        height = max(float(tcp[2]), float(cell.above_seat(rotation).position[2]))
        if height > tcp[2] + 1e-3:
            up = robot.tcp_pose()
            up.position[2] = height
            steps.append(robot.move_linear(up, "retreat_lift"))
        if not steps or steps[-1].ok:
            via = cell.door_via(rotation)
            via.position[2] = height
            steps.append(robot.move_linear(via, "retreat_exit"))
    elif not holding and _near_part(cell):
        # Down beside a part it is not holding: lift the open gripper
        # straight up first, so the route home cannot drag through the part.
        steps.append(robot.retreat())
    if not steps or steps[-1].ok:
        steps.append(_home(cell, "retreat_home"))
    end = float(cell.data.time)
    failed = next((s for s in steps if not s.ok), None)
    if failed is not None:
        robot.arm.hold()
        status = ActionStatus.ATTEMPTED if failed.reason.startswith("planning") \
            else ActionStatus.COMPLETED
        return ActionResult(RecoveryAction.RETRACT, stage, status,
                            f"{failed.stage}: {failed.reason}", start_s=start,
                            end_s=end)
    safety = safety_context(cell)
    at_home = float(np.max(np.abs(robot.arm.q - np.array(HOME_POSTURE))))
    problems = [p for ok, p in (
        (safety.robot_clear_of_machine, "robot still inside the machine"),
        (at_home <= HOME_TOLERANCE_RAD, f"{at_home:.3f} rad from home"),
        (not holding or safety.part_control is PartControl.HELD,
         "lost the part during retreat"),
        (end - start <= timeout_s, f"took {end - start:.1f} s")) if not ok]
    if problems:
        return ActionResult(RecoveryAction.RETRACT, stage, ActionStatus.COMPLETED,
                            "; ".join(problems), start_s=start, end_s=end)
    return ActionResult(RecoveryAction.RETRACT, stage, ActionStatus.VERIFIED, "ok",
                        start_s=start, end_s=end,
                        measurements={"home_error_rad": at_home})
