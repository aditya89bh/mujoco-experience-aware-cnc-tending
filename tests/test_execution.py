"""Physical trajectory execution through the position actuators."""


import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.reset import reset
from cnc_tending.manipulation.execution import (
    ArmController,
    ExecutionLimits,
    ExecutionStatus,
)
from cnc_tending.manipulation.planning import MotionContext, MotionPlanner
from cnc_tending.manipulation.trajectory import (
    MotionLimits,
    joint_trajectory,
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


def _live() -> tuple[mujoco.MjModel, mujoco.MjData, ArmController]:
    model = build_model()
    data = mujoco.MjData(model)
    reset(model, data)
    return model, data, ArmController(model, data)


def _above_input(planner: MotionPlanner) -> np.ndarray:
    return planner.configuration(Pose(np.array((-0.48, -0.18, 0.65)), DOWN),
                                 np.array(HOME_POSTURE), FREE)


def _executed(planner: MotionPlanner) -> tuple[mujoco.MjData, list[float]]:
    _, data, arm = _live()
    above = _above_input(planner)
    errors = []
    for trajectory in (
            planner.joint_move(arm.q, above, FREE, "to tray"),
            planner.linear_move(above, Pose(np.array((-0.48, -0.18, 0.58)), DOWN),
                                FREE, "lower")):
        result = arm.execute(trajectory)
        assert result.succeeded, result.reason
        errors.append(result.max_tcp_error_m)
    return data, errors


def test_execution_tracks_within_5mm_and_is_repeatable(
        planner: MotionPlanner) -> None:
    first, errors = _executed(planner)
    assert max(errors) < 0.005
    second, _ = _executed(planner)
    assert np.array_equal(first.qpos, second.qpos)
    assert first.time == second.time


def test_execution_rejects_a_trajectory_not_starting_here(
        planner: MotionPlanner) -> None:
    _, data, arm = _live()
    above = _above_input(planner)
    elsewhere = joint_trajectory([above, above + 0.1], LIMITS, DT)
    before = data.qpos.copy()
    result = arm.execute(elsewhere)
    assert result.status is ExecutionStatus.REJECTED
    assert np.array_equal(data.qpos, before) and data.time == 0.0


def test_unexpected_contact_stops_and_holds(planner: MotionPlanner) -> None:
    model, data, arm = _live()
    above = _above_input(planner)
    into_table = planner.solver.solve_from(
        Pose(np.array((-0.10, -0.10, 0.38)), DOWN), above).q
    assert arm.execute(planner.joint_move(arm.q, above, FREE)).succeeded
    result = arm.execute(joint_trajectory([arm.q, into_table], LIMITS, DT))
    assert result.status is ExecutionStatus.UNEXPECTED_CONTACT
    stopped = arm.q
    for _ in range(250):  # the hold command keeps the arm where it stopped
        mujoco.mj_step(model, data)
    assert np.max(np.abs(arm.q - stopped)) < 0.01


def test_tracking_and_settling_monitors_trip(planner: MotionPlanner) -> None:
    _, _, arm = _live()
    move = planner.joint_move(arm.q, _above_input(planner), FREE)
    strict = ExecutionLimits(max_tcp_error_m=1e-7)
    assert arm.execute(move, limits=strict).status is ExecutionStatus.TRACKING_ERROR
    _, _, arm = _live()
    impatient = ExecutionLimits(settle_tcp_error_m=1e-9, settle_timeout_s=0.01)
    assert arm.execute(move, limits=impatient).status is ExecutionStatus.TIMEOUT
