"""Validated motion construction: configuration selection and checked moves.

This is waypoint sequencing, not a search-based planner. Callers name the
waypoints (for example "above the tray, then down"); each move is built as a
joint or Cartesian trajectory and validated for joint limits, dynamic limits
and clearance before it may be executed. Failures raise ``MotionError`` with
the reason.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from cnc_tending.manipulation.trajectory import (
    MotionLimits,
    Trajectory,
    TrajectoryError,
    cartesian_trajectory,
    joint_trajectory,
    validate,
)
from cnc_tending.robot.collision import AllowedPairs, CollisionChecker, HeldObject
from cnc_tending.robot.ik import IKSolver
from cnc_tending.robot.kinematics import FloatArray, Pose


class MotionError(RuntimeError):
    """A motion could not be constructed or validated; the message says why."""


@dataclass(frozen=True)
class MotionContext:
    """What the arm carries during a motion and which contacts are permitted."""

    held: HeldObject | None = None
    finger_opening_m: float | None = None
    allowed: AllowedPairs | None = None
    clearance_m: float = 0.01


class MotionPlanner:
    def __init__(self, solver: IKSolver, checker: CollisionChecker,
                 limits: MotionLimits, dt: float, seeds: int = 24,
                 rng_seed: int = 0) -> None:
        self.solver = solver
        self.checker = checker
        self.limits = limits
        self.dt = dt
        self.seeds = seeds
        self.rng_seed = rng_seed

    def _clear(self, q: FloatArray, context: MotionContext) -> bool:
        report = self.checker.check(q, held=context.held,
                                    finger_opening_m=context.finger_opening_m,
                                    allowed=context.allowed)
        return report.clear(context.clearance_m)

    def configuration(self, pose: Pose, near: FloatArray,
                      context: MotionContext) -> FloatArray:
        """The clear IK solution closest (max joint difference) to ``near``."""
        seeds = [near] + self.solver.seeds(self.seeds,
                                           np.random.default_rng(self.rng_seed))
        results = self.solver.solve_all(pose, seeds)
        converged = [r for r in results if r.success]
        clear = [r for r in converged if self._clear(r.q, context)]
        if not clear:
            raise MotionError(
                f"no clear IK solution at {np.round(pose.position, 3).tolist()}: "
                f"{len(converged)}/{len(results)} converged, none with "
                f"{context.clearance_m * 1e3:.0f} mm clearance")
        best = min(clear, key=lambda r: float(np.max(np.abs(r.q - near))))
        return best.q

    def _checked(self, trajectory: Trajectory, context: MotionContext) -> Trajectory:
        check = validate(trajectory, self.checker, self.limits, self.solver.kin.lower,
                         self.solver.kin.upper, context.clearance_m,
                         held=context.held, finger_opening_m=context.finger_opening_m,
                         allowed=context.allowed)
        if not check.valid:
            raise MotionError(f"{trajectory.label}: {check.reason}")
        return trajectory

    def joint_move(self, start: FloatArray, goal: FloatArray, context: MotionContext,
                   label: str = "joint move") -> Trajectory:
        return self._checked(
            joint_trajectory([start, goal], self.limits, self.dt, label), context)

    def linear_move(self, start: FloatArray, goal: Pose, context: MotionContext,
                    label: str = "linear move") -> Trajectory:
        try:
            trajectory = cartesian_trajectory(self.solver, start, goal, self.limits,
                                              self.dt, label)
        except TrajectoryError as error:
            raise MotionError(str(error)) from error
        return self._checked(trajectory, context)
