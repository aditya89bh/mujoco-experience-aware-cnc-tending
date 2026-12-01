"""Grasp and acquisition recovery.

Part state comes from the same simulator-state observation the nominal
controller uses (exact pose; no camera or perception model). Grasps are
the nominal tilted grasp, re-oriented to the part as observed, and are
executed and verified with the nominal primitives.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from cnc_tending.manipulation.grasping import StageResult
from cnc_tending.manipulation.planning import MotionContext, MotionError
from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.primitives import retreat
from cnc_tending.recovery.results import ActionResult, ActionStatus
from cnc_tending.robot.kinematics import Pose
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.observations import SUPPORTS

SETTLE_TIMEOUT_S = 1.0
REST_SPEED_M_S = 1e-3


@dataclass(frozen=True)
class PartEstimate:
    position_m: tuple[float, float, float]
    yaw_rad: float                 # rotation of the part's x axis about world z
    tilt_rad: float
    supports: tuple[str, ...]
    at_rest: bool

    def to_measurements(self) -> dict[str, float]:
        x, y, z = self.position_m
        return {"x_m": x, "y_m": y, "z_m": z, "yaw_rad": self.yaw_rad,
                "tilt_rad": self.tilt_rad}


def estimate_part(cell: CncCell) -> PartEstimate:
    robot = cell.robot
    pose = robot.part_pose()
    rotation = pose.rotation
    return PartEstimate(
        tuple(float(v) for v in pose.position),  # type: ignore[arg-type]
        math.atan2(rotation[1, 0], rotation[0, 0]),
        float(np.arccos(np.clip(rotation[2, 2], -1.0, 1.0))),
        tuple(s for s in SUPPORTS if robot.touching(s)),
        robot.part_speed() < REST_SPEED_M_S)


def reobserve(cell: CncCell, stage: str,
              settle_timeout_s: float = SETTLE_TIMEOUT_S) -> ActionResult:
    """Hold the arm, let the part come to rest (bounded), and measure it.
    Verified when the part is at rest on a known support or in the hand."""
    start = float(cell.data.time)
    robot = cell.robot
    robot.arm.hold()
    while robot.part_speed() >= REST_SPEED_M_S and \
            cell.data.time - start < settle_timeout_s:
        robot.arm.step()
    estimate = estimate_part(cell)
    held = robot.gripper.contact().both
    located = estimate.at_rest and (bool(estimate.supports) or held)
    status = ActionStatus.VERIFIED if located else ActionStatus.COMPLETED
    reason = "ok" if located else (
        "part still moving" if not estimate.at_rest else "part on no known support")
    return ActionResult(RecoveryAction.REOBSERVE, stage, status, reason,
                        start_s=start, end_s=float(cell.data.time),
                        measurements=estimate.to_measurements())


def _wrap(angle: float, period: float) -> float:
    """``angle`` reduced to (-period/2, period/2]."""
    reduced = math.remainder(angle, period)
    return period / 2 if math.isclose(reduced, -period / 2) else reduced


def yaw_period(shape: str) -> float | None:
    """The part's yaw symmetry for grasping and seating: the square billet
    repeats every 90 degrees, the cylinder is rotationally symmetric (None)
    and the irregular part (lobe on one side) only every 360 degrees."""
    return {"billet": math.pi / 2, "cylinder": None}.get(shape, 2 * math.pi)


def grasp_yaw_offset(cell: CncCell, estimate: PartEstimate) -> float:
    """How far to turn the nominal grasp about the vertical so the fingers
    close across the part's faces as it actually lies: the observed yaw
    relative to the designed orientation, reduced by the part's symmetry."""
    period = yaw_period(cell.robot.config.workpiece.shape.value)
    if period is None:
        return 0.0
    expected = math.atan2(cell.expected_rotation[1, 0], cell.expected_rotation[0, 0])
    return _wrap(estimate.yaw_rad - expected, period)


def turned(rotation: np.ndarray, yaw: float) -> np.ndarray:
    c, s = math.cos(yaw), math.sin(yaw)
    turn = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
    return np.asarray(turn @ rotation, dtype=float)


def oriented_grasp_rotations(cell: CncCell, estimate: PartEstimate
                             ) -> tuple[np.ndarray, ...]:
    """The nominal tilted grasp rotations turned by the part's yaw offset."""
    offset = grasp_yaw_offset(cell, estimate)
    return tuple(turned(r, offset) for r in cell.grasp_rotations)


MAX_OPENING_M = 0.075      # fingers open to 80 mm; keep 5 mm clearance
FACE_ALIGNMENT_RAD = math.radians(5.0)
MAX_WRIST_TILT_RAD = math.radians(35.0)
MAX_PART_TILT_RAD = math.radians(10.0)   # resting on its base face


@dataclass(frozen=True)
class GraspCandidate:
    rotation: np.ndarray
    yaw_offset_rad: float
    width_m: float
    reasons: tuple[str, ...] = ()

    @property
    def valid(self) -> bool:
        return not self.reasons


def _check(cell: CncCell, rotation: np.ndarray, offset: float) -> GraspCandidate:
    robot = cell.robot
    part = robot.part_pose()
    dims = np.asarray(robot.config.workpiece.dimensions_m, dtype=float)
    closing = part.rotation.T @ rotation[:, 1]          # in the part's frame
    width = float(np.abs(closing) @ dims)
    reasons = []
    shape = robot.config.workpiece.shape.value
    part_tilt = float(np.arccos(np.clip(part.rotation[2, 2], -1.0, 1.0)))
    if shape != "cylinder" and part_tilt > MAX_PART_TILT_RAD:
        # Seating needs the base face down; a part knocked onto a side face
        # cannot be grasped for seating without regrasping it upright.
        reasons.append(f"part not upright (tilted {math.degrees(part_tilt):.0f} deg)")
    if width > MAX_OPENING_M:
        reasons.append(f"needs {width * 1e3:.0f} mm opening")
    if yaw_period(robot.config.workpiece.shape.value) is not None:
        # Pads flat on a face: the closing direction along a face normal.
        off_face = math.acos(min(1.0, float(np.max(np.abs(closing[:2])))
                                 / max(1e-9, float(np.linalg.norm(closing[:2])))))
        if off_face > FACE_ALIGNMENT_RAD:
            reasons.append(f"closes {math.degrees(off_face):.1f} deg off the faces")
    tilt = math.acos(min(1.0, -float(rotation[2, 2])))
    if tilt > MAX_WRIST_TILT_RAD:
        reasons.append(f"wrist tilted {math.degrees(tilt):.0f} deg")
    if not reasons:
        above = robot._grasp_pose(part.position, rotation)
        above = Pose(above.position + (0, 0, robot.settings.approach_height_m),
                     rotation)
        robot.checker.set_scene(cell.data.qpos)
        for label, pose in (("approach", above),
                            ("grasp", robot._grasp_pose(part.position, rotation))):
            try:
                robot.planner.configuration(pose, robot.arm.q,
                                            MotionContext(finger_opening_m=0.04))
            except MotionError as error:
                reasons.append(f"{label} pose unreachable or not clear: {error}")
                break
    return GraspCandidate(rotation, offset, width, tuple(reasons))


def grasp_candidates(cell: CncCell, estimate: PartEstimate) -> list[GraspCandidate]:
    """Physically meaningful grasps for the part as observed, validated for
    gripper opening, pad-face alignment, wrist orientation, reachability and
    clearance; valid ones first, smallest turn first. Symmetric alternatives
    are the other face pairs of the billet (offset +-90 deg) and the mirrored
    closing direction of the nominal grasp."""
    offset = grasp_yaw_offset(cell, estimate)
    offsets = [offset]
    if yaw_period(cell.robot.config.workpiece.shape.value) == math.pi / 2:
        offsets += [offset - math.pi / 2, offset + math.pi / 2]
    candidates = [_check(cell, turned(r, o), o)
                  for o in offsets for r in cell.grasp_rotations]
    return sorted(candidates, key=lambda c: (not c.valid, abs(c.yaw_offset_rad)))


@dataclass(frozen=True)
class TriedGrasp:
    """A grasp already attempted in this episode, and where the part was."""

    rotation: np.ndarray
    part_position_m: np.ndarray


REPEAT_TOLERANCE_M = 0.001
REPEAT_TOLERANCE_RAD = math.radians(1.0)


def _same(rotation: np.ndarray, position: np.ndarray, tried: TriedGrasp) -> bool:
    turn = rotation.T @ tried.rotation
    angle = math.acos(max(-1.0, min(1.0, (float(np.trace(turn)) - 1.0) / 2.0)))
    return (angle < REPEAT_TOLERANCE_RAD
            and float(np.linalg.norm(position - tried.part_position_m))
            < REPEAT_TOLERANCE_M)


def retry_grasp(cell: CncCell, stage: str, tried: list[TriedGrasp]) -> ActionResult:
    """Recover a missed or failed grasp with a new, validated grasp.

    Opens the gripper and retreats home along a planned path (so the next
    approach starts clear), reobserves the part, and executes the nominal
    approach, align, close-and-verify and lift with the best valid
    candidate that was not already tried on the part where it now lies. A
    retry never repeats a failed grasp on an unmoved part. ``tried`` is
    this episode's record and gains the grasp used.
    """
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
    fresh = [k for k in grasp_candidates(cell, estimate)
             if k.valid and not any(_same(k.rotation, position, t) for t in tried)]
    if not fresh:
        return ActionResult(RecoveryAction.RETRY_GRASP, stage, ActionStatus.ATTEMPTED,
                            "no untried valid grasp for the part as it lies",
                            start_s=start, end_s=float(cell.data.time))
    robot.source_support = estimate.supports[0]
    steps = [robot.open_gripper()]
    # Candidates whose approach cannot be planned are skipped (nothing has
    # moved); the first one that can be approached is executed.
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


HOLD_CHECK_S = 0.3


@dataclass(frozen=True)
class GraspCheck:
    problems: tuple[str, ...]
    measurements: dict[str, float]

    @property
    def ok(self) -> bool:
        return not self.problems


def verify_grasp_hold(cell: CncCell, expected_width_m: float,
                      hold_s: float = HOLD_CHECK_S) -> GraspCheck:
    """Measure a lifted grasp while holding still: both fingers press the
    part with at least the nominal minimum force, their separation matches
    the part's width across the pads, the part is clear of every support,
    and it does not move in the hand. A closed gripper alone is not a
    grasp."""
    robot, settings = cell.robot, cell.robot.settings
    robot.arm.hold()
    before = robot.part_in_tcp()
    for _ in range(int(round(hold_s / cell.model.opt.timestep))):
        robot.arm.step()
    contact = robot.gripper.contact()
    slip = float(np.linalg.norm(robot.part_in_tcp() - before))
    minimum = settings.min_force_fraction * robot.config.gripper.force_n
    supports = [s for s in SUPPORTS if robot.touching(s)]
    width_error = abs(contact.separation_m - expected_width_m)
    problems = [p for ok, p in (
        (contact.both, "part not touched by both fingers"),
        (min(contact.left_force_n, contact.right_force_n) >= minimum,
         f"finger force below {minimum:.1f} N"),
        (width_error <= settings.width_tolerance_m,
         f"finger separation {width_error * 1e3:.1f} mm from the part width"),
        (not supports, f"part still on {', '.join(supports)}"),
        (slip <= settings.max_slip_m, f"part slipped {slip * 1e3:.1f} mm"),
    ) if not ok]
    return GraspCheck(tuple(problems), {
        "left_force_n": contact.left_force_n, "right_force_n": contact.right_force_n,
        "width_error_m": width_error, "hold_slip_m": slip})


def rotation_angle(rotation: np.ndarray) -> float:
    return math.acos(max(-1.0, min(1.0, (float(np.trace(rotation)) - 1.0) / 2.0)))


def symmetric_seat_target(cell: CncCell) -> np.ndarray:
    """The seated part orientation to aim for, respecting its symmetry.

    The designed orientation turned about the vertical by a symmetry step
    of the part (90 degrees for the square billet) is an equally correct
    seat. Of those, choose the one for which the wrist, holding the part as
    it is held, is closest to one of the nominal tilted grasp orientations,
    with which the vise was found reachable. The irregular part has no such
    symmetry and keeps its designed orientation; for the cylinder,
    insertion already levels only its axis."""
    designed = np.asarray(cell.expected_rotation, dtype=float)
    period = yaw_period(cell.robot.config.workpiece.shape.value)
    robot = cell.robot
    if period is None or period >= 2 * math.pi or robot.held is None:
        return designed
    in_hand = robot.held.tcp_from_object.rotation
    steps = int(round(2 * math.pi / period))
    options = [turned(designed, k * period) for k in range(steps)]
    nominals = cell.grasp_rotations
    return min(options, key=lambda r: min(
        rotation_angle(nominal.T @ (r @ in_hand.T)) for nominal in nominals))
