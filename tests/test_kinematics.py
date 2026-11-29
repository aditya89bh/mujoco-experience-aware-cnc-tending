"""Forward kinematics against Franka's published DH model and finite differences."""

import math

import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.reset import reset
from cnc_tending.robot.franka import TCP_OFFSET_M
from cnc_tending.robot.kinematics import ArmKinematics, Pose, orientation_error

# Franka Emika modified (Craig) DH parameters: a, d, alpha per joint.
DH = ((0.0, 0.333, 0.0), (0.0, 0.0, -math.pi / 2), (0.0, 0.316, math.pi / 2),
      (0.0825, 0.0, math.pi / 2), (-0.0825, 0.384, -math.pi / 2),
      (0.0, 0.0, math.pi / 2), (0.088, 0.0, math.pi / 2))
FLANGE_D = 0.107
HAND_YAW = -math.pi / 4


def _rot_x(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1]])


def _rot_z(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])


def _trans(x: float, y: float, z: float) -> np.ndarray:
    t = np.eye(4)
    t[:3, 3] = (x, y, z)
    return t


def dh_tcp(q: np.ndarray, base: np.ndarray) -> np.ndarray:
    t = _trans(*base)
    for (a, d, alpha), theta in zip(DH, q, strict=True):
        t = t @ _rot_x(alpha) @ _trans(a, 0, 0) @ _rot_z(theta) @ _trans(0, 0, d)
    return t @ _trans(0, 0, FLANGE_D) @ _rot_z(HAND_YAW) @ _trans(0, 0, TCP_OFFSET_M)


@pytest.fixture(scope="module")
def kinematics() -> ArmKinematics:
    return ArmKinematics(build_model())


def _random_q(kin: ArmKinematics, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).uniform(kin.lower, kin.upper)


@pytest.mark.parametrize("seed", range(10))
def test_fk_matches_franka_dh_model(kinematics: ArmKinematics, seed: int) -> None:
    q = _random_q(kinematics, seed)
    pose = kinematics.forward(q)
    expected = dh_tcp(q, np.array((-0.25, -0.42, 0.41)))
    assert np.linalg.norm(pose.position - expected[:3, 3]) < 1e-6
    assert np.linalg.norm(orientation_error(expected[:3, :3], pose.rotation)) < 1e-6


@pytest.mark.parametrize("seed", range(5))
def test_jacobian_matches_finite_differences(kinematics: ArmKinematics,
                                             seed: int) -> None:
    q = _random_q(kinematics, seed)
    jacobian = kinematics.jacobian(q)
    base = kinematics.forward(q)
    step = 1e-6
    for column in range(7):
        dq = q.copy()
        dq[column] += step
        moved = kinematics.forward(dq)
        linear = (moved.position - base.position) / step
        angular = orientation_error(moved.rotation, base.rotation) / step
        assert np.allclose(jacobian[:3, column], linear, atol=1e-5)
        assert np.allclose(jacobian[3:, column], angular, atol=1e-5)


def test_fk_uses_scratch_state_and_matches_live_site() -> None:
    model = build_model()
    data = mujoco.MjData(model)
    reset(model, data)
    before = data.qpos.copy()
    kin = ArmKinematics(model)
    q = _random_q(kin, 3)
    pose = kin.forward(q)
    assert np.array_equal(data.qpos, before)
    data.qpos[kin.qpos_indices] = q
    mujoco.mj_forward(model, data)
    site = model.site("tcp").id
    assert np.allclose(pose.position, data.site_xpos[site])
    assert np.allclose(pose.rotation, data.site_xmat[site].reshape(3, 3))


def test_pose_rejects_non_rotation() -> None:
    with pytest.raises(ValueError):
        Pose(np.zeros(3), np.diag((1.0, 1.0, 2.0)))
