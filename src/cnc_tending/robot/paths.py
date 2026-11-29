"""Densely sampled path construction and collision validation.

Two path types are supported: straight TCP lines with interpolated
orientation (solved waypoint by waypoint, each warm-started from the
previous solution and checked for joint-space continuity), and linear
joint-space interpolation. Validation checks every sample, so a path is only
reported valid if the whole motion keeps the requested clearance. These are
validation tools, not a motion planner or a time-parameterised trajectory.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace

import mujoco
import numpy as np

from cnc_tending.robot.collision import (
    AllowedPairs,
    CollisionChecker,
    HeldObject,
    ProximityPair,
)
from cnc_tending.robot.ik import IKSolver
from cnc_tending.robot.kinematics import FloatArray, Pose, orientation_error


@dataclass(frozen=True)
class PathResult:
    configurations: tuple[FloatArray, ...]
    reason: str

    @property
    def solved(self) -> bool:
        return self.reason == "ok"


@dataclass(frozen=True)
class PathValidation:
    valid: bool
    samples: int
    min_clearance_m: float
    worst_sample: int
    worst_pair: ProximityPair | None
    reason: str


def _interpolate_rotation(start: FloatArray, end: FloatArray, t: float) -> FloatArray:
    axis_angle = orientation_error(end, start) * t
    quat = np.zeros(4)
    mujoco.mju_axisAngle2Quat(quat, axis_angle / (np.linalg.norm(axis_angle) or 1.0),
                              float(np.linalg.norm(axis_angle)))
    delta = np.zeros(9)
    mujoco.mju_quat2Mat(delta, quat)
    return delta.reshape(3, 3) @ start


def cartesian_path(solver: IKSolver, start_q: Sequence[float] | FloatArray,
                   end: Pose, step_m: float = 0.005,
                   max_joint_step_rad: float = 0.1) -> PathResult:
    """Follow a straight TCP line from FK(start_q) to ``end``.

    Waypoints are solved without the null-space posture term: on a line the
    warm-started minimum-norm step is wanted, and the posture pull otherwise
    drifts the redundant joint by up to ~0.2 rad per waypoint.
    """
    solver = IKSolver(solver.kin, replace(solver.settings, nullspace_gain=0.0),
                      solver.posture)
    q = np.asarray(start_q, dtype=float)
    start = solver.kin.forward(q)
    length = float(np.linalg.norm(end.position - start.position))
    angle = float(np.linalg.norm(orientation_error(end.rotation, start.rotation)))
    count = max(1, math.ceil(max(length / step_m, angle / 0.05)))
    configurations = [q]
    def at(t: float) -> Pose:
        return Pose(start.position + t * (end.position - start.position),
                    _interpolate_rotation(start.rotation, end.rotation, t))

    # Intervals still to traverse, in order. A step whose joint change exceeds
    # the limit is halved (up to four times): a high joint rate near a
    # singularity shrinks with the step, a branch flip does not.
    pending = [(i / count, (i + 1) / count, 0) for i in range(count)]
    pending.reverse()
    while pending:
        t0, t1, depth = pending.pop()
        result = solver.solve_from(at(t1), q)
        if not result.success:
            return PathResult(tuple(configurations),
                              f"ik failed at {t1:.2f} of segment: {result.reason}")
        jump = float(np.max(np.abs(result.q - q)))
        if jump > max_joint_step_rad:
            if depth < 4:
                middle = (t0 + t1) / 2
                pending += [(middle, t1, depth + 1), (t0, middle, depth + 1)]
                continue
            return PathResult(tuple(configurations),
                              f"joint discontinuity {jump:.3f} rad at {t1:.2f}")
        q = result.q
        configurations.append(q)
    return PathResult(tuple(configurations), "ok")


def joint_path(start: Sequence[float] | FloatArray, end: Sequence[float] | FloatArray,
               max_step_rad: float = 0.02) -> PathResult:
    a = np.asarray(start, dtype=float)
    b = np.asarray(end, dtype=float)
    count = max(1, math.ceil(float(np.max(np.abs(b - a))) / max_step_rad))
    return PathResult(tuple(a + (b - a) * (i / count) for i in range(count + 1)), "ok")


def validate_path(checker: CollisionChecker,
                  configurations: Sequence[FloatArray], clearance_m: float, *,
                  held: HeldObject | None = None,
                  finger_opening_m: float | None = None,
                  allowed: AllowedPairs | None = None) -> PathValidation:
    worst = math.inf
    worst_index = -1
    worst_pair = None
    for index, q in enumerate(configurations):
        report = checker.check(q, held=held, finger_opening_m=finger_opening_m,
                               allowed=allowed)
        if report.min_clearance_m < worst:
            worst, worst_index = report.min_clearance_m, index
            worst_pair = report.closest
    if not configurations:
        return PathValidation(False, 0, math.nan, -1, None, "empty path")
    valid = worst >= clearance_m
    if valid:
        reason = "ok"
    else:
        label = (f"{worst_pair.first}/{worst_pair.second}" if worst_pair
                 else "unknown pair")
        kind = "collision" if worst < 0 else "clearance"
        reason = (f"{kind} {worst * 1e3:.1f} mm at sample {worst_index}"
                  f"/{len(configurations) - 1} ({label})")
    return PathValidation(valid, len(configurations), worst, worst_index,
                          worst_pair, reason)
