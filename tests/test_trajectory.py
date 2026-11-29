"""Trajectory generation, limits, validation and validated move construction."""

from dataclasses import replace

import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.reset import reset
from cnc_tending.manipulation.planning import MotionContext, MotionError, MotionPlanner
from cnc_tending.manipulation.trajectory import (
    MotionLimits,
    Trajectory,
    cartesian_trajectory,
    joint_trajectory,
    validate,
)
from cnc_tending.robot.collision import CollisionChecker
from cnc_tending.robot.franka import HOME_POSTURE
from cnc_tending.robot.ik import IKSolver
from cnc_tending.robot.kinematics import ArmKinematics, Pose

DOWN = np.diag((1.0, -1.0, -1.0))
FREE = MotionContext(finger_opening_m=0.04)
LIMITS = MotionLimits()
DT = 0.002


@pytest.fixture(scope="module")
def planner() -> MotionPlanner:
    model = build_model()
    data = mujoco.MjData(model)
    reset(model, data)
    checker = CollisionChecker(model)
    checker.set_scene(data.qpos)
    return MotionPlanner(IKSolver(ArmKinematics(model)), checker, LIMITS, DT)


def _above_input(planner: MotionPlanner) -> np.ndarray:
    return planner.configuration(Pose(np.array((-0.48, -0.18, 0.65)), DOWN),
                                 np.array(HOME_POSTURE), FREE)


def test_joint_trajectory_respects_limits_and_rests_at_ends() -> None:
    start, goal = np.array(HOME_POSTURE), np.array(HOME_POSTURE) + 0.6
    trajectory = joint_trajectory([start, goal, start], LIMITS, DT)
    assert np.allclose(trajectory.q[0], start) and np.allclose(trajectory.q[-1], start)
    assert np.all(np.diff(trajectory.times) > 0)
    for rest in (0, -1):
        assert np.allclose(trajectory.qd[rest], 0)
        assert np.allclose(trajectory.qdd[rest], 0)
    assert np.max(np.abs(trajectory.qd) / LIMITS.velocity) <= 1.0 + 1e-6
    assert np.max(np.abs(trajectory.qdd) / LIMITS.acceleration) <= 1.0 + 1e-6
    # The intermediate waypoint is reached at rest (waypoint sequencing).
    middle = int(np.argmin(np.abs(trajectory.q - goal).max(axis=1)))
    assert np.allclose(trajectory.q[middle], goal, atol=1e-6)
    assert np.allclose(trajectory.qd[middle], 0, atol=1e-9)


def test_cartesian_trajectory_follows_line_within_speed_limit(
        planner: MotionPlanner) -> None:
    start = _above_input(planner)
    goal = Pose(np.array((-0.48, -0.18, 0.55)), DOWN)
    trajectory = cartesian_trajectory(planner.solver, start, goal, LIMITS, DT)
    tcp = np.array([planner.solver.kin.forward(q).position for q in trajectory.q])
    assert np.max(np.linalg.norm(tcp[:, :2] - (-0.48, -0.18), axis=1)) < 1e-3
    speed = np.linalg.norm(np.diff(tcp, axis=0), axis=1) / np.diff(trajectory.times)
    assert speed.max() <= LIMITS.max_tcp_speed_m_s * 1.02
    assert np.linalg.norm(tcp[-1] - goal.position) < 1e-3


def test_validation_rejects_collisions_limits_and_excess_speed(
        planner: MotionPlanner) -> None:
    kin = planner.solver.kin
    above = _above_input(planner)
    into_table = planner.solver.solve_from(
        Pose(np.array((-0.10, -0.10, 0.38)), DOWN), above)
    crash = joint_trajectory([above, into_table.q], LIMITS, DT)
    check = validate(crash, planner.checker, LIMITS, kin.lower, kin.upper)
    assert not check.valid and check.reason.startswith("collision")

    beyond = joint_trajectory([above, above], LIMITS, DT)
    beyond_q = beyond.q.copy()
    beyond_q[:, 3] = kin.upper[3] + 0.05
    check = validate(replace(beyond, q=beyond_q), planner.checker, LIMITS,
                     kin.lower, kin.upper)
    assert not check.valid and "joint limit" in check.reason

    fast = Trajectory(beyond.times, beyond.q, beyond.qd + 10.0, beyond.qdd, "fast")
    check = validate(fast, planner.checker, LIMITS, kin.lower, kin.upper)
    assert not check.valid and "dynamic limits" in check.reason


def test_planner_reports_unreachable_and_colliding_moves(
        planner: MotionPlanner) -> None:
    with pytest.raises(MotionError, match="no clear IK solution"):
        planner.configuration(Pose(np.array((1.5, 0.0, 0.6)), DOWN),
                              np.array(HOME_POSTURE), FREE)
    above = _above_input(planner)
    with pytest.raises(MotionError, match="collision"):
        planner.linear_move(above, Pose(np.array((-0.48, -0.18, 0.40)), DOWN), FREE)
