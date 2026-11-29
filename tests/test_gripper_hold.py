"""Static hold of a part placed between the fingers (no grasp policy).

The part is placed kinematically at the TCP with its top 15 mm between the
pads, supported against gravity while the fingers close, then released and
loaded. This validates the squeeze model, not grasp planning or execution.
"""

from dataclasses import replace
from pathlib import Path

import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.configuration import GripperConfig, WorkcellConfig
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.robot.franka import TCP_SITE

PAD_ENGAGEMENT_M = 0.015
EXTRA_LOAD_N = 10.0


def _finger_force(model: mujoco.MjModel, data: mujoco.MjData) -> float:
    part = model.body("raw_workpiece").id
    finger = model.body("left_finger").id
    wrench = np.zeros(6)
    total = 0.0
    for index in range(data.ncon):
        contact = data.contact[index]
        bodies = {model.geom_bodyid[contact.geom1], model.geom_bodyid[contact.geom2]}
        if bodies == {part, finger}:
            mujoco.mj_contactForce(model, data, index, wrench)
            total += float(wrench[0])
    return total


def hold(config: WorkcellConfig) -> tuple[float, float]:
    """Return (slip in TCP frame, left-finger normal force) after 4 s of load."""
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    tcp = model.site(TCP_SITE).id
    body = model.body("raw_workpiece").id
    adr = model.joint("workpiece_free").qposadr[0]
    rotation = data.site_xmat[tcp].reshape(3, 3)
    depth = config.workpiece.dimensions_m[2] / 2 - PAD_ENGAGEMENT_M
    data.qpos[adr:adr + 3] = data.site_xpos[tcp] + rotation[:, 2] * depth
    data.qpos[adr + 3:adr + 7] = data.xquat[model.body("hand").id]
    data.ctrl[model.actuator("actuator8").id] = 0.0
    data.xfrc_applied[body, 2] = model.body_subtreemass[body] * 9.81
    steps = int(round(1.0 / config.timestep_s))
    for _ in range(steps):
        mujoco.mj_step(model, data)
    data.xfrc_applied[body] = (0, 0, -EXTRA_LOAD_N, 0, 0, 0)

    def relative() -> np.ndarray:
        frame = data.site_xmat[tcp].reshape(3, 3)
        return frame.T @ (data.xpos[body] - data.site_xpos[tcp])

    start = relative()
    for _ in range(4 * steps):
        mujoco.mj_step(model, data)
    return float(np.linalg.norm(relative() - start)), _finger_force(model, data)


@pytest.mark.parametrize("timestep", [0.001, 0.002])
@pytest.mark.parametrize("force", [15.0, 20.0, 25.0])
@pytest.mark.parametrize("name", ["billet", "cylinder", "irregular"])
def test_part_held_without_slip_under_extra_load(name: str, force: float,
                                                 timestep: float) -> None:
    config = replace(load_config(Path("experiments") / f"{name}.json"),
                     spawn_jitter_m=0.0, timestep_s=timestep,
                     gripper=GripperConfig(force_n=force))
    slip, finger_force = hold(config)
    assert slip < 0.001
    assert finger_force == pytest.approx(force, rel=0.05)


def test_gripper_settings_are_validated() -> None:
    for bad in ({"force_n": 14.0}, {"force_n": 26.0},
                {"closing_speed_m_s": 0.001}):
        with pytest.raises(ValueError):
            GripperConfig(**bad)
