"""Cartesian and joint path construction and dense collision validation."""

import math

import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.reset import reset
from cnc_tending.robot.collision import CollisionChecker
from cnc_tending.robot.ik import IKSolver
from cnc_tending.robot.kinematics import ArmKinematics, Pose, orientation_error
from cnc_tending.robot.paths import cartesian_path, joint_path, validate_path

DOWN = np.diag((1.0, -1.0, -1.0))


@pytest.fixture(scope="module")
def tools() -> tuple[IKSolver, CollisionChecker]:
    model = build_model()
    data = mujoco.MjData(model)
    reset(model, data)
    checker = CollisionChecker(model)
    checker.set_scene(data.qpos)
    return IKSolver(ArmKinematics(model)), checker


def _solve(solver: IKSolver, pose: Pose) -> np.ndarray:
    for result in solver.solve_all(pose, solver.seeds(20, np.random.default_rng(0))):
        if result.success:
            return result.q
    raise AssertionError("no IK solution")


def test_cartesian_descent_stays_on_the_line(
        tools: tuple[IKSolver, CollisionChecker]) -> None:
    solver, _ = tools
    above = Pose(np.array((-0.48, -0.18, 0.65)), DOWN)
    below = Pose(np.array((-0.48, -0.18, 0.55)), DOWN)
    path = cartesian_path(solver, _solve(solver, above), below)
    assert path.solved
    assert len(path.configurations) >= 21  # 100 mm at 5 mm spacing
    for q, previous in zip(path.configurations[1:], path.configurations, strict=False):
        pose = solver.kin.forward(q)
        assert np.linalg.norm(pose.position[:2] - (-0.48, -0.18)) < 1e-3
        assert np.linalg.norm(orientation_error(DOWN, pose.rotation)) < 1e-2
        assert np.max(np.abs(q - previous)) <= 0.1


def test_cartesian_path_interpolates_orientation(
        tools: tuple[IKSolver, CollisionChecker]) -> None:
    solver, _ = tools
    start = Pose(np.array((-0.40, -0.10, 0.65)), DOWN)
    yaw = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    end = Pose(start.position, yaw @ DOWN)
    path = cartesian_path(solver, _solve(solver, start), end)
    assert path.solved
    middle = solver.kin.forward(path.configurations[len(path.configurations) // 2])
    turned = float(np.linalg.norm(orientation_error(middle.rotation, DOWN)))
    assert turned == pytest.approx(math.pi / 4, abs=0.06)


def test_joint_path_respects_step_and_endpoints() -> None:
    path = joint_path(np.zeros(7), np.full(7, 0.5), max_step_rad=0.02)
    steps = np.diff(np.array(path.configurations), axis=0)
    assert np.max(np.abs(steps)) <= 0.02 + 1e-12
    assert np.allclose(path.configurations[-1], 0.5)


def test_validation_flags_a_path_into_the_table(
        tools: tuple[IKSolver, CollisionChecker]) -> None:
    solver, checker = tools
    above = _solve(solver, Pose(np.array((-0.10, -0.10, 0.60)), DOWN))
    into = _solve(solver, Pose(np.array((-0.10, -0.10, 0.40)), DOWN))
    clear = validate_path(checker, joint_path(above, above).configurations, 0.01)
    assert clear.valid and clear.min_clearance_m >= 0.01
    crash = validate_path(checker, joint_path(above, into).configurations, 0.01)
    assert not crash.valid
    assert crash.min_clearance_m < 0
    assert crash.reason.startswith("collision")
    assert crash.worst_pair is not None


def test_line_tracking_is_continuous_far_from_the_posture(
        tools: tuple[IKSolver, CollisionChecker]) -> None:
    # Solutions far from the preferred posture used to drift between
    # waypoints because of the null-space term.
    solver, _ = tools
    grasp = Pose(np.array((-0.48, -0.18, 0.495)), DOWN)
    lifted = Pose(np.array((-0.48, -0.18, 0.595)), DOWN)
    starts = [r.q for r in solver.solve_all(
        grasp, solver.seeds(24, np.random.default_rng(0))) if r.success]
    far = [q for q in starts if np.linalg.norm(q - solver.posture) > 2.0]
    assert len(far) >= 5
    reasons = [cartesian_path(solver, q, lifted).reason for q in far]
    # Starts near joint limits may still fail when the line runs into a
    # limit, but none may fail by a jump between waypoints.
    assert not any("discontinuity" in reason for reason in reasons)
    assert sum(reason == "ok" for reason in reasons) >= len(far) // 2


def test_near_singular_steps_are_refined_not_rejected(
        tools: tuple[IKSolver, CollisionChecker]) -> None:
    # Elbow almost fully folded (joint 4 near its limit): a 5 mm step needs
    # about 0.12 rad, which used to be reported as a discontinuity.
    solver, _ = tools
    start = np.array((0.94, -0.11, 1.52, -2.91, 0.46, 2.88, 2.8))
    begin = solver.kin.forward(start)
    end = Pose(begin.position + (0.0, 0.0, 0.1), begin.rotation)
    path = cartesian_path(solver, start, end)
    assert path.solved, path.reason
    steps = np.abs(np.diff(np.array(path.configurations), axis=0)).max(axis=1)
    assert steps.max() <= 0.1
    assert len(path.configurations) > 21  # refinement inserted extra samples
