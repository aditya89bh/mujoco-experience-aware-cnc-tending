"""Typed access to Panda joint and actuator properties."""

from __future__ import annotations

from dataclasses import dataclass

import mujoco

TCP_SITE = "tcp"
# Franka Hand nominal flange-to-TCP distance along the hand z axis. In the
# Menagerie geometry this lies 0.5 mm from the fingertip pad centres.
TCP_OFFSET_M = 0.1034
ARM_JOINTS = tuple(f"joint{index}" for index in range(1, 8))


@dataclass(frozen=True)
class JointState:
    name: str
    position: float
    lower_limit: float
    upper_limit: float


def arm_state(model: mujoco.MjModel, data: mujoco.MjData) -> tuple[JointState, ...]:
    """Report the seven named arm joints and their model limits."""
    states = []
    for name in ARM_JOINTS:
        joint = model.joint(name)
        lower, upper = model.jnt_range[joint.id]
        states.append(JointState(name, float(data.qpos[joint.qposadr[0]]),
                                 float(lower), float(upper)))
    return tuple(states)
