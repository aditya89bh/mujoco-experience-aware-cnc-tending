"""Gripper actuation and physical contact measurement.

The gripper is driven only through its actuator (ctrl 0 closes, 255 opens)
while the simulation steps. Grasp state is measured from contacts between
the finger bodies and the workpiece body, never inferred from the command.
"""

from __future__ import annotations

from dataclasses import dataclass

import mujoco
import numpy as np

from cnc_tending.manipulation.execution import ArmController

OPEN_CTRL = 255.0
CLOSED_CTRL = 0.0
FINGERS = ("left_finger", "right_finger")


@dataclass(frozen=True)
class FingerContact:
    left_force_n: float
    right_force_n: float
    separation_m: float  # sum of the two finger joint positions

    @property
    def both(self) -> bool:
        return self.left_force_n > 0.0 and self.right_force_n > 0.0


class Gripper:
    def __init__(self, arm: ArmController) -> None:
        self.arm = arm
        model = arm.model
        self._actuator = model.actuator("actuator8").id
        self._joints = [model.joint(f"finger_joint{i}").qposadr[0] for i in (1, 2)]
        self._dofs = [model.joint(f"finger_joint{i}").dofadr[0] for i in (1, 2)]
        self._fingers = [model.body(name).id for name in FINGERS]
        self._part = arm.workpiece_body

    @property
    def separation_m(self) -> float:
        return float(sum(self.arm.data.qpos[j] for j in self._joints))

    def contact(self) -> FingerContact:
        model, data = self.arm.model, self.arm.data
        forces = [0.0, 0.0]
        wrench = np.zeros(6)
        for index in range(data.ncon):
            c = data.contact[index]
            bodies = (int(model.geom_bodyid[c.geom1]), int(model.geom_bodyid[c.geom2]))
            if self._part not in bodies:
                continue
            for side, finger in enumerate(self._fingers):
                if finger in bodies:
                    mujoco.mj_contactForce(model, data, index, wrench)
                    forces[side] += max(0.0, float(wrench[0]))
        return FingerContact(forces[0], forces[1], self.separation_m)

    def _actuate(self, ctrl: float, timeout_s: float) -> float:
        """Command the fingers and step until they stop moving or time runs out.

        Returns the simulated time spent. The arm keeps its current hold target.
        """
        model, data = self.arm.model, self.arm.data
        data.ctrl[self._actuator] = ctrl
        start = float(data.time)
        quiet = 0
        while data.time - start < timeout_s:
            mujoco.mj_step(model, data)
            speed = max(abs(float(data.qvel[d])) for d in self._dofs)
            quiet = quiet + 1 if speed < 1e-3 else 0
            if quiet >= 25 and data.time - start > 0.05:
                break
        return float(data.time) - start

    def open(self, timeout_s: float = 1.5) -> float:
        return self._actuate(OPEN_CTRL, timeout_s)

    def close(self, timeout_s: float = 1.5) -> float:
        return self._actuate(CLOSED_CTRL, timeout_s)
