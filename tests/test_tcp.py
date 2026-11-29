"""Tool-centre-point site against the Menagerie fingertip pad geometry."""

import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.reset import reset
from cnc_tending.robot.franka import ARM_JOINTS, TCP_OFFSET_M, TCP_SITE

PAD_HALF_SIZE = (0.0085, 0.004, 0.0085)  # fingertip_pad_collision_1


def _main_pads(model: mujoco.MjModel) -> list[int]:
    pads = []
    for finger in ("left_finger", "right_finger"):
        body = model.body(finger).id
        pads += [int(g) for g in np.flatnonzero(model.geom_bodyid == body)
                 if model.geom_type[g] == mujoco.mjtGeom.mjGEOM_BOX
                 and np.allclose(model.geom_size[g], PAD_HALF_SIZE)]
    return pads


def test_tcp_site_is_rigidly_attached_to_the_hand_frame() -> None:
    model = build_model()
    site = model.site(TCP_SITE)
    assert site.bodyid[0] == model.body("hand").id
    assert np.allclose(model.site_pos[site.id], (0, 0, TCP_OFFSET_M))
    assert np.allclose(model.site_quat[site.id], (1, 0, 0, 0))


@pytest.mark.parametrize("opening", [0.0, 0.02, 0.04])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_tcp_lies_between_fingertip_pads(opening: float, seed: int) -> None:
    model = build_model()
    data = mujoco.MjData(model)
    reset(model, data)
    rng = np.random.default_rng(seed)
    for name in ARM_JOINTS:
        joint = model.joint(name)
        lower, upper = model.jnt_range[joint.id]
        data.qpos[joint.qposadr[0]] = rng.uniform(lower, upper)
    for name in ("finger_joint1", "finger_joint2"):
        data.qpos[model.joint(name).qposadr[0]] = opening
    mujoco.mj_kinematics(model, data)
    pads = _main_pads(model)
    assert len(pads) == 2
    tcp = data.site_xpos[model.site(TCP_SITE).id]
    midpoint = data.geom_xpos[pads].mean(axis=0)
    assert np.linalg.norm(tcp - midpoint) < 0.001
    hand = model.body("hand").id
    rotation = data.xmat[hand].reshape(3, 3)
    for pad in pads:
        local = rotation.T @ (data.geom_xpos[pad] - data.xpos[hand])
        assert abs(local[2] - TCP_OFFSET_M) <= PAD_HALF_SIZE[2]
