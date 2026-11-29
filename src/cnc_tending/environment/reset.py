"""Seeded deterministic initial state for a compiled workcell."""

from __future__ import annotations

import mujoco
import numpy as np

from cnc_tending.environment.builder import model_config
from cnc_tending.environment.configuration import WorkcellConfig
from cnc_tending.environment.io import model_affecting
from cnc_tending.robot.franka import HOME_POSTURE

ARM_HOME = HOME_POSTURE


def reset(model: mujoco.MjModel, data: mujoco.MjData,
          config: WorkcellConfig | None = None) -> None:
    """Reset positions, velocities and controls without hidden RNG state.

    Without ``config`` the configuration embedded in the model is used. A
    supplied configuration may change only reset-time fields (seed and spawn
    jitter); anything compiled into the model must match, otherwise the reset
    would describe a different scene than the one being simulated.
    """
    built = model_config(model)
    if config is None:
        config = built
    elif model_affecting(config) != model_affecting(built):
        raise ValueError("reset configuration differs from the model's build "
                         "configuration; rebuild the model instead")
    mujoco.mj_resetData(model, data)
    for index, value in enumerate(ARM_HOME, 1):
        joint = model.joint(f"joint{index}")
        data.qpos[joint.qposadr[0]] = value
        data.ctrl[model.actuator(f"actuator{index}").id] = value
    for name in ("finger_joint1", "finger_joint2"):
        joint = model.joint(name)
        data.qpos[joint.qposadr[0]] = 0.04
    data.ctrl[model.actuator("actuator8").id] = 255.0
    free = model.joint("workpiece_free")
    rng = np.random.default_rng(config.seed)
    jitter = rng.uniform(-config.spawn_jitter_m, config.spawn_jitter_m, size=2)
    position = config.workpiece.initial_position_m
    adr = free.qposadr[0]
    data.qpos[adr:adr + 3] = (
        position[0] + jitter[0], position[1] + jitter[1], position[2]
    )
    data.qpos[adr + 3:adr + 7] = config.workpiece.initial_quaternion
    mujoco.mj_forward(model, data)
