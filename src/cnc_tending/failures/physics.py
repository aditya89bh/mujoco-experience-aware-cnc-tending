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

    def override(self, field: str, entity: str, value: Sequence[float] | float
                 ) -> None: ...

    def restore(self) -> None: ...


class MuJoCoPhysics:
    # Model arrays a scenario may override, and the name lookup for each.
    FIELDS = {"geom_friction": "geom", "geom_pos": "geom", "geom_size": "geom",
              "body_pos": "body", "actuator_forcerange": "actuator"}

    def __init__(self, model: mujoco.MjModel, data: mujoco.MjData) -> None:
        self.model = model
        self.data = data
        self._saved: list[tuple[str, int, np.ndarray]] = []
        self._wrenched: set[int] = set()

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
        self._wrenched.add(self.body_id(body))

    def clear_wrench(self, body: str) -> None:
        self.data.xfrc_applied[self.body_id(body)] = 0.0
        self._wrenched.discard(self.body_id(body))

    def override(self, field: str, entity: str, value: Sequence[float] | float
                 ) -> None:
        """Change one model parameter (for example a geom's friction), keeping
        the original for ``restore``."""
        if field not in self.FIELDS:
            raise ValueError(f"field {field!r} may not be overridden")
        kind = self.FIELDS[field]
        index = int(getattr(self.model, kind)(entity).id)
        array = getattr(self.model, field)
        self._saved.append((field, index, array[index].copy()))
        array[index] = value

    def restore(self) -> None:
        """Undo every override (newest first) and clear every applied wrench.
        Safe to call more than once and after an interrupted episode."""
        while self._saved:
            field, index, original = self._saved.pop()
            getattr(self.model, field)[index] = original
        for body in self._wrenched:
            self.data.xfrc_applied[body] = 0.0
        self._wrenched.clear()
