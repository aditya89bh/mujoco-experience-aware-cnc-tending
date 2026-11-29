"""Damped least-squares IK: accuracy, limits, posture preference, failures."""

import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.robot.ik import IKSettings, IKSolver, IKStatus
from cnc_tending.robot.kinematics import ArmKinematics, Pose


@pytest.fixture(scope="module")
def kin() -> ArmKinematics:
    return ArmKinematics(build_model())


def test_reachable_targets_converge_within_tolerance(kin: ArmKinematics) -> None:
    solver = IKSolver(kin)
    rng = np.random.default_rng(7)
    solved = 0
    for _ in range(30):
        target = kin.forward(rng.uniform(kin.lower, kin.upper))
        results = solver.solve_all(target, solver.seeds(8, rng))
        good = [r for r in results if r.success]
        if good:
            solved += 1
        for result in good:
            assert result.position_error_m < 1e-3
            assert result.orientation_error_rad < 1e-2
            assert np.all(result.q >= kin.lower) and np.all(result.q <= kin.upper)
            assert result.limit_margin_rad >= 0.0
            achieved = kin.forward(result.q)
            assert np.linalg.norm(achieved.position - target.position) < 1e-3
    assert solved >= 27  # >= 90 % with eight initial configurations


def test_unreachable_target_fails_with_reason(kin: ArmKinematics) -> None:
    solver = IKSolver(kin)
    target = Pose(np.array((3.0, 0.0, 0.5)), np.eye(3))
    result = solver.solve_from(target, solver.posture)
    assert not result.success
    assert result.status in (IKStatus.STALLED, IKStatus.MAX_ITERATIONS)
    assert result.position_error_m > 1.0
    assert result.reason.startswith(result.status.value)


def test_nullspace_term_prefers_the_posture(kin: ArmKinematics) -> None:
    rng = np.random.default_rng(11)
    with_posture = IKSolver(kin)
    without = IKSolver(kin, IKSettings(nullspace_gain=0.0))
    closer = 0
    trials = 0
    for _ in range(10):
        target = kin.forward(with_posture.posture + rng.normal(0.0, 0.3, 7))
        seed = rng.uniform(kin.lower, kin.upper)
        a = with_posture.solve_from(target, seed)
        b = without.solve_from(target, seed)
        if a.success and b.success:
            trials += 1
            closer += (np.linalg.norm(a.q - with_posture.posture)
                       < np.linalg.norm(b.q - with_posture.posture))
    assert trials >= 5
    assert closer >= 0.8 * trials


def test_solve_all_reports_every_seed(kin: ArmKinematics) -> None:
    solver = IKSolver(kin)
    target = kin.forward(solver.posture)
    results = solver.solve_all(target, solver.seeds(4, np.random.default_rng(0)))
    assert [r.seed_index for r in results] == [0, 1, 2, 3]
    assert results[0].success and results[0].iterations == 1
