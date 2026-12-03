"""Carrying stability measurements (Phase 6C item 13).

``CarryMonitor`` watches the held part from the start of the carry to the
machine until it is released on the fixture, every few simulation steps,
using the same measurements the primitives already use (the part pose in
the TCP frame, standing in for perception, and the finger contact forces
the gripper reports):

- largest in-hand translation and rotation relative to the grasp at the
  start of the carry;
- smallest and largest summed finger normal force, and the largest drop
  relative to the force at the start of the carry;
- time with fewer than two fingers in contact.

Tracking error, slip failures and drops are recorded by the existing
primitives and the ground-truth monitor; this adds the continuous
in-hand measurements those only report as a threshold crossing. It
observes only; it never acts on the robot or the part.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import mujoco
import numpy as np

if TYPE_CHECKING:
    from cnc_tending.strategy.cell import StrategyCell

SAMPLE_EVERY = 5


class CarryMonitor:
    def __init__(self, cell: StrategyCell) -> None:
        self.cell = cell
        robot = cell.robot
        self._tcp = cell.model.site("tcp").id
        self.reference = robot.part_in_tcp()
        self.reference_rotation = self._relative_rotation()
        contact = robot.gripper.contact()
        self.start_force_n = contact.left_force_n + contact.right_force_n
        self.max_translation_m = 0.0
        self.max_rotation_rad = 0.0
        self.min_force_n = self.start_force_n
        self.max_force_n = self.start_force_n
        self.lost_contact_s = 0.0
        self.samples = 0
        self._count = 0
        self.active = True

    def _relative_rotation(self) -> np.ndarray:
        data = self.cell.data
        tcp = data.site_xmat[self._tcp].reshape(3, 3)
        part = self.cell.robot.part_pose().rotation
        return np.asarray(tcp.T @ part, dtype=float)

    def __call__(self, data: mujoco.MjData) -> None:
        if not self.active:
            return
        self._count += 1
        if self._count % SAMPLE_EVERY:
            return
        robot = self.cell.robot
        self.samples += 1
        moved = float(np.linalg.norm(robot.part_in_tcp() - self.reference))
        self.max_translation_m = max(self.max_translation_m, moved)
        turn = self.reference_rotation.T @ self._relative_rotation()
        angle = math.acos(max(-1.0, min(1.0, (float(np.trace(turn)) - 1.0) / 2.0)))
        self.max_rotation_rad = max(self.max_rotation_rad, angle)
        contact = robot.gripper.contact()
        force = contact.left_force_n + contact.right_force_n
        self.min_force_n = min(self.min_force_n, force)
        self.max_force_n = max(self.max_force_n, force)
        if not contact.both:
            self.lost_contact_s += SAMPLE_EVERY * float(self.cell.model.opt.timestep)

    def summary(self) -> dict[str, float]:
        drop = (self.start_force_n - self.min_force_n) / self.start_force_n \
            if self.start_force_n > 0 else math.nan
        return {"in_hand_translation_m": self.max_translation_m,
                "in_hand_rotation_rad": self.max_rotation_rad,
                "finger_force_start_n": self.start_force_n,
                "finger_force_min_n": self.min_force_n,
                "finger_force_max_n": self.max_force_n,
                "finger_force_drop_fraction": drop,
                "lost_contact_s": self.lost_contact_s,
                "stability_samples": float(self.samples)}
