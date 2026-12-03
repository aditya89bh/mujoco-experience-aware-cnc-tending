"""Grasp retry candidates checked like the nominal grasp (recovery/v2).

The v1 retry (``recovery.grasp.retry_grasp``) validates each candidate
grasp by solving inverse kinematics for the approach pose *and the grasp
pose* with 10 mm clearance between the open fingers and everything,
including the part being grasped. The nominal cycle never asks that: its
descent to the grasp pose allows finger and hand proximity to the part
(``NEAR_PART_PAIRS``), as any grasp must. For a part whose footprint
nearly fills the opening (the irregular part: 80 x 70 mm, lobe on one
side, fingers open to 80 mm), every v1 retry candidate is rejected before
anything moves (Phase 6B item 26).

Version 2 checks the grasp pose with the same allowance as the nominal
descent; the approach pose keeps the full clearance check. Nothing about
verification changes: the retried grasp still has to pass the nominal
close-and-verify (contact on both fingers, width across the pads, force)
and the lifted hold check (``verify_grasp_hold``).
"""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

from cnc_tending.manipulation.grasping import NEAR_PART_PAIRS, StageResult
from cnc_tending.manipulation.planning import MotionContext, MotionError
from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.grasp import (
    FACE_ALIGNMENT_RAD,
    MAX_OPENING_M,
    MAX_PART_TILT_RAD,
    MAX_WRIST_TILT_RAD,
    GraspCandidate,
    TriedGrasp,
    _same,
    estimate_part,
    grasp_yaw_offset,
    reobserve,
    turned,
    verify_grasp_hold,
    yaw_period,
)
from cnc_tending.recovery.primitives import retreat
from cnc_tending.recovery.results import ActionResult, ActionStatus
from cnc_tending.robot.collision import AllowedPairs
from cnc_tending.robot.kinematics import Pose
from cnc_tending.tending.cnc import CncCell


def check_v2(cell: CncCell, rotation: np.ndarray, offset: float) -> GraspCandidate:
    robot = cell.robot
    part = robot.part_pose()
    dims = np.asarray(robot.config.workpiece.dimensions_m, dtype=float)
    closing = part.rotation.T @ rotation[:, 1]
    width = float(np.abs(closing) @ dims)
    reasons = []
    shape = robot.config.workpiece.shape.value
    part_tilt = float(np.arccos(np.clip(part.rotation[2, 2], -1.0, 1.0)))
    if shape != "cylinder" and part_tilt > MAX_PART_TILT_RAD:
        reasons.append(f"part not upright (tilted {math.degrees(part_tilt):.0f} deg)")
    if width > MAX_OPENING_M:
        reasons.append(f"needs {width * 1e3:.0f} mm opening")
    if yaw_period(shape) is not None:
        off_face = math.acos(min(1.0, float(np.max(np.abs(closing[:2])))
                                 / max(1e-9, float(np.linalg.norm(closing[:2])))))
        if off_face > FACE_ALIGNMENT_RAD:
            reasons.append(f"closes {math.degrees(off_face):.1f} deg off the faces")
    tilt = math.acos(min(1.0, -float(rotation[2, 2])))
    if tilt > MAX_WRIST_TILT_RAD:
        reasons.append(f"wrist tilted {math.degrees(tilt):.0f} deg")
    if not reasons:
        grasp = robot._grasp_pose(part.position, rotation)
        above = Pose(grasp.position + (0, 0, robot.settings.approach_height_m),
                     rotation)
        robot.checker.set_scene(cell.data.qpos)
        free = MotionContext(finger_opening_m=0.04)
        near = MotionContext(finger_opening_m=0.04,
                             allowed=AllowedPairs.of(*NEAR_PART_PAIRS))
        for label, pose, context in (("approach", above, free),
                                     ("grasp", grasp, near)):
            try:
                robot.planner.configuration(pose, robot.arm.q, context)
            except MotionError as error:
                reasons.append(f"{label} pose unreachable or not clear: {error}")
                break
    return GraspCandidate(rotation, offset, width, tuple(reasons))


def grasp_candidates_v2(cell: CncCell, estimate: object) -> list[GraspCandidate]:
    offset = grasp_yaw_offset(cell, estimate)  # type: ignore[arg-type]
    offsets = [offset]
    if yaw_period(cell.robot.config.workpiece.shape.value) == math.pi / 2:
        offsets += [offset - math.pi / 2, offset + math.pi / 2]
    found = [check_v2(cell, turned(r, o), o)
             for o in offsets for r in cell.grasp_rotations]
    return sorted(found, key=lambda c: (not c.valid, abs(c.yaw_offset_rad)))


def retry_grasp_v2(cell: CncCell, stage: str, tried: list[TriedGrasp]) -> ActionResult:
    """``recovery.grasp.retry_grasp`` with v2 candidate checks; the motion
    sequence and every verification are the v1 ones."""
    start = float(cell.data.time)
    robot = cell.robot
    robot.gripper.open()
    robot.held = None
    back = retreat(cell, stage)
    if not back.verified:
        return ActionResult(RecoveryAction.RETRY_GRASP, stage, ActionStatus.ATTEMPTED,
                            f"could not clear the part: {back.reason}",
                            start_s=start, end_s=float(cell.data.time))
    seen = reobserve(cell, stage)
    estimate = estimate_part(cell)
    if not seen.verified or not estimate.supports:
        return ActionResult(RecoveryAction.RETRY_GRASP, stage, ActionStatus.ATTEMPTED,
                            f"part not located: {seen.reason}", start_s=start,
                            end_s=float(cell.data.time))
    position = np.asarray(estimate.position_m)
    fresh = [k for k in grasp_candidates_v2(cell, estimate)
             if k.valid and not any(_same(k.rotation, position, t) for t in tried)]
    if not fresh:
        return ActionResult(RecoveryAction.RETRY_GRASP, stage, ActionStatus.ATTEMPTED,
                            "no untried valid grasp for the part as it lies",
                            start_s=start, end_s=float(cell.data.time))
    robot.source_support = estimate.supports[0]
    steps = [robot.open_gripper()]
    candidate = fresh[0]
    for candidate in fresh:
        tried.append(TriedGrasp(candidate.rotation, position))
        approach = robot.approach([candidate.rotation])
        if approach.ok or not approach.reason.startswith("planning"):
            break
    steps.append(approach)
    sequence: list[Callable[[], StageResult]] = [
        robot.align, robot.close_and_verify, robot.lift]
    for step in sequence:
        if not steps[-1].ok:
            break
        steps.append(step())
    end = float(cell.data.time)
    measurements = {"yaw_offset_rad": candidate.yaw_offset_rad,
                    "width_m": candidate.width_m}
    failed = next((s for s in steps if not s.ok), None)
    if failed is not None:
        robot.arm.hold()
        return ActionResult(RecoveryAction.RETRY_GRASP, stage, ActionStatus.COMPLETED,
                            f"{failed.stage}: {failed.reason}", start_s=start,
                            end_s=end, retry_eligible=True, measurements=measurements)
    check = verify_grasp_hold(cell, candidate.width_m)
    measurements.update(check.measurements)
    end = float(cell.data.time)
    if not check.ok:
        return ActionResult(RecoveryAction.RETRY_GRASP, stage, ActionStatus.COMPLETED,
                            "; ".join(check.problems), start_s=start, end_s=end,
                            retry_eligible=True, measurements=measurements)
    return ActionResult(RecoveryAction.RETRY_GRASP, stage, ActionStatus.VERIFIED, "ok",
                        start_s=start, end_s=end, resume_stage="verify_grasp",
                        measurements=measurements)
