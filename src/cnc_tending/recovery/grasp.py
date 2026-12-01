"""Grasp and acquisition recovery.

Part state comes from the same simulator-state observation the nominal
controller uses (exact pose; no camera or perception model). Grasps are
the nominal tilted grasp, re-oriented to the part as observed, and are
executed and verified with the nominal primitives.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.results import ActionResult, ActionStatus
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
