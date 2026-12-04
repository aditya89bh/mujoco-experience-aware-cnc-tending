"""Read-only snapshots of a live tending cell, for middleware such as ROS 2.

Nothing here imports ROS. A snapshot copies what a robotics middleware
publishes (joint positions and velocities, poses of named bodies, the
machine's state) from the simulator, and never writes to it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import mujoco
import numpy as np

ARM_JOINTS = tuple(f"joint{i}" for i in range(1, 8))
FINGER_JOINTS = ("finger_joint1", "finger_joint2")
MACHINE_JOINTS = ("door_slide", "jaw_slide")
JOINTS = ARM_JOINTS + FINGER_JOINTS + MACHINE_JOINTS
# Every named body but the world is published as a frame of its own name,
# a child of WORLD; scene markers are attached to these frames.
WORLD = "world"


@dataclass(frozen=True)
class Pose:
    position: tuple[float, float, float]
    quaternion: tuple[float, float, float, float]      # w, x, y, z (MuJoCo order)


@dataclass(frozen=True)
class Snapshot:
    time_s: float
    joint_names: tuple[str, ...]
    positions: tuple[float, ...]
    velocities: tuple[float, ...]
    frames: dict[str, Pose]
    machine: dict[str, Any] = field(default_factory=dict)


def _pose(data: mujoco.MjData, body: int) -> Pose:
    p = data.xpos[body]
    q = data.xquat[body]
    return Pose((float(p[0]), float(p[1]), float(p[2])),
                (float(q[0]), float(q[1]), float(q[2]), float(q[3])))


class SnapshotReader:
    """Resolves names once per model; ``read`` copies the current state."""

    def __init__(self, model: mujoco.MjModel) -> None:
        self.joint_names = tuple(n for n in JOINTS if _has(model, "joint", n))
        joints = [model.joint(n) for n in self.joint_names]
        self._qpos = np.array([j.qposadr[0] for j in joints], dtype=int)
        self._qvel = np.array([j.dofadr[0] for j in joints], dtype=int)
        self._bodies = {model.body(b).name: b for b in range(1, model.nbody)
                        if model.body(b).name}

    def read(self, data: mujoco.MjData, machine: Any = None) -> Snapshot:
        state: dict[str, Any] = {}
        if machine is not None:
            state = {"state": machine.state.value, "fault": machine.fault_reason,
                     "machined_s": float(machine.machined_s)}
        return Snapshot(
            float(data.time), self.joint_names,
            tuple(float(x) for x in data.qpos[self._qpos]),
            tuple(float(x) for x in data.qvel[self._qvel]),
            {name: _pose(data, b) for name, b in self._bodies.items()}, state)


def _has(model: mujoco.MjModel, kind: str, name: str) -> bool:
    try:
        getattr(model, kind)(name)
    except KeyError:
        return False
    return True
