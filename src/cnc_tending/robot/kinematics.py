"""Forward and inverse kinematics of the Panda TCP from MuJoCo model data.

All computations use a private scratch ``MjData``; the live simulation state
is never read or written. Positions are world-frame metres, rotations are
3x3 world-from-TCP matrices.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import mujoco
import numpy as np
from numpy.typing import NDArray

from cnc_tending.robot.franka import ARM_JOINTS, HOME_POSTURE, TCP_SITE

__all__ = ["HOME_POSTURE", "ArmKinematics", "FloatArray", "Pose", "orientation_error"]

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class Pose:
    position: FloatArray
    rotation: FloatArray

    def __post_init__(self) -> None:
        position = np.asarray(self.position, dtype=float).reshape(3)
        rotation = np.asarray(self.rotation, dtype=float).reshape(3, 3)
        if not np.allclose(rotation @ rotation.T, np.eye(3), atol=1e-6):
            raise ValueError("rotation must be orthonormal")
        object.__setattr__(self, "position", position)
        object.__setattr__(self, "rotation", rotation)


def orientation_error(target: FloatArray, current: FloatArray) -> FloatArray:
    """World-frame rotation vector taking ``current`` to ``target``."""
    quat = np.zeros(4)
    mujoco.mju_mat2Quat(quat, (target @ current.T).reshape(9))
    velocity = np.zeros(3)
    mujoco.mju_quat2Vel(velocity, quat, 1.0)
    return velocity


class ArmKinematics:
    """TCP forward kinematics and Jacobian on a scratch copy of the state."""

    def __init__(self, model: mujoco.MjModel) -> None:
        self.model = model
        self._data = mujoco.MjData(model)
        joints = [model.joint(name) for name in ARM_JOINTS]
        self.qpos_indices = np.array([j.qposadr[0] for j in joints])
        self.dof_indices = np.array([j.dofadr[0] for j in joints])
        self.lower = np.array([model.jnt_range[j.id, 0] for j in joints])
        self.upper = np.array([model.jnt_range[j.id, 1] for j in joints])
        self._site = model.site(TCP_SITE).id

    def _update(self, q: Sequence[float] | FloatArray) -> None:
        self._data.qpos[self.qpos_indices] = q
        mujoco.mj_kinematics(self.model, self._data)
        mujoco.mj_comPos(self.model, self._data)

    def forward(self, q: Sequence[float] | FloatArray) -> Pose:
        self._update(q)
        return Pose(self._data.site_xpos[self._site].copy(),
                    self._data.site_xmat[self._site].reshape(3, 3).copy())

    def jacobian(self, q: Sequence[float] | FloatArray) -> FloatArray:
        """6x7 geometric Jacobian [linear; angular] of the TCP in world frame."""
        self._update(q)
        jacp = np.zeros((3, self.model.nv))
        jacr = np.zeros((3, self.model.nv))
        mujoco.mj_jacSite(self.model, self._data, jacp, jacr, self._site)
        return np.vstack((jacp[:, self.dof_indices], jacr[:, self.dof_indices]))
