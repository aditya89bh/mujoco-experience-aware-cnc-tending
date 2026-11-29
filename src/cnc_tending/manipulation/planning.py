"""Validated motion construction: configuration selection and checked moves.

This is waypoint sequencing, not a search-based planner. Callers name the
waypoints (for example "above the tray, then down"); each move is built as a
joint or Cartesian trajectory and validated for joint limits, dynamic limits
and clearance before it may be executed. Failures raise ``MotionError`` with
the reason.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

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
from cnc_tending.robot.rrt import RRTSettings, rrt_connect


class MotionError(RuntimeError):
    """A motion could not be constructed or validated; the message says why."""


@dataclass(frozen=True)
class MotionContext:
    """What the arm carries during a motion and which contacts are permitted."""

    held: HeldObject | None = None
    finger_opening_m: float | None = None
    allowed: AllowedPairs | None = None
    clearance_m: float = 0.01
    limits: MotionLimits | None = None  # overrides the planner's limits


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
        limits = context.limits or self.limits
        check = validate(trajectory, self.checker, limits, self.solver.kin.lower,
                         self.solver.kin.upper, context.clearance_m,
                         held=context.held, finger_opening_m=context.finger_opening_m,
                         allowed=context.allowed)
        if not check.valid:
            raise MotionError(f"{trajectory.label}: {check.reason}")
        return trajectory

    def joint_move(self, start: FloatArray, goal: FloatArray, context: MotionContext,
                   label: str = "joint move") -> Trajectory:
        return self._checked(
            joint_trajectory([start, goal], context.limits or self.limits, self.dt,
                             label,
                             self.solver.kin), context)

    def linear_move(self, start: FloatArray, goal: Pose, context: MotionContext,
                    label: str = "linear move") -> Trajectory:
        try:
            trajectory = cartesian_trajectory(self.solver, start, goal,
                                              context.limits or self.limits,
                                              self.dt, label)
        except TrajectoryError as error:
            raise MotionError(str(error)) from error
        return self._checked(trajectory, context)

    def joint_route(self, start: FloatArray, goal: FloatArray, context: MotionContext,
                    label: str = "joint route",
                    rrt: RRTSettings | None = None) -> Trajectory:
        """A straight joint move if it validates, otherwise a seeded RRT-Connect
        path (shortcut-smoothed) through rest-to-rest waypoints."""
        try:
            return self.joint_move(start, goal, context, label)
        except MotionError as direct:
            reason = str(direct)

        # A 2 mm margin over the requested clearance: RRT edges are checked
        # at 0.02 rad, the final trajectory at 0.01 rad, and an edge that
        # only just clears could otherwise fail the final validation.
        margin = replace(context, clearance_m=context.clearance_m + 0.002)

        def valid(q: FloatArray) -> bool:
            return bool(np.all(q >= self.solver.kin.lower)
                        and np.all(q <= self.solver.kin.upper)
                        and self._clear(q, margin))

        path = rrt_connect(np.asarray(start, float), np.asarray(goal, float),
                           self.solver.kin.lower, self.solver.kin.upper, valid,
                           np.random.default_rng(self.rng_seed), rrt)
        if path is None:
            raise MotionError(f"{label}: no route found (direct move: {reason})")
        limits = context.limits or self.limits
        return self._checked(joint_trajectory(path, limits, self.dt, label,
                                              self.solver.kin), context)
