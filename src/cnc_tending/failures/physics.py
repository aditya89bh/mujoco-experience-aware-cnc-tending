"""Simulator operations used by failure injections.

``PhysicsOps`` is the narrow, simulator-independent interface scenarios use
(time, body forces). ``MuJoCoPhysics`` implements it for MuJoCo with
``xfrc_applied``, a real external wrench integrated by the solver, never a
state overwrite.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

import mujoco
import numpy as np


class PhysicsOps(Protocol):
    @property
    def time_s(self) -> float: ...

    def apply_wrench(self, body: str, force: Sequence[float],
                     torque: Sequence[float] = (0.0, 0.0, 0.0)) -> None: ...

    def clear_wrench(self, body: str) -> None: ...


class MuJoCoPhysics:
    def __init__(self, model: mujoco.MjModel, data: mujoco.MjData) -> None:
        self.model = model
        self.data = data

    @property
    def time_s(self) -> float:
        return float(self.data.time)

    def body_id(self, body: str) -> int:
        return int(self.model.body(body).id)

    def apply_wrench(self, body: str, force: Sequence[float],
                     torque: Sequence[float] = (0.0, 0.0, 0.0)) -> None:
        """External force (N) and torque (N m) at the body's centre of mass,
        world frame, held until cleared."""
        wrench = np.concatenate((np.asarray(force, float), np.asarray(torque, float)))
        if wrench.shape != (6,) or not np.all(np.isfinite(wrench)):
            raise ValueError("force and torque must be finite 3-vectors")
        self.data.xfrc_applied[self.body_id(body)] = wrench

    def clear_wrench(self, body: str) -> None:
        self.data.xfrc_applied[self.body_id(body)] = 0.0
