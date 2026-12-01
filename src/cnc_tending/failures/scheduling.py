"""Deterministic activation scheduling for failure triggers.

``EventDetector`` recognises physical events from simulator state. It runs
on the injection side and may read ground truth; the controller never sees
its output. ``TriggerSchedule`` turns a trigger into a due time when its
stage starts, its event is first observed or its absolute time is reached,
and reports when that time has come. Only the event a trigger needs is
evaluated.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import mujoco
import numpy as np

from cnc_tending.failures.schema import Event, Trigger, TriggerKind
from cnc_tending.tending.cycle import Stage

if TYPE_CHECKING:
    from cnc_tending.tending.cnc import CncCell

SUPPORTS = ("input_tray", "output_tray", "fixture_base", "vise_fixed_jaw", "jaw")


class EventDetector:
    def __init__(self, cell: CncCell) -> None:
        self.cell = cell
        model = cell.model
        self._tcp = model.site("tcp").id
        self._door_dof = model.joint("door_slide").dofadr[0]
        self._jaw_dof = model.joint("jaw_slide").dofadr[0]

    def _held(self) -> bool:
        contact = self.cell.robot.gripper.contact()
        return contact.both and not any(self.cell.robot.touching(s) for s in SUPPORTS)

    def _tcp_horizontal_speed(self) -> float:
        velocity = np.zeros(6)  # world-aligned: angular, then linear
        mujoco.mj_objectVelocity(self.cell.model, self.cell.data,
                                 mujoco.mjtObj.mjOBJ_SITE, self._tcp, velocity, 0)
        return float(np.linalg.norm(velocity[3:5]))

    def occurred(self, event: Event) -> bool:
        cell, data = self.cell, self.cell.data
        robot = cell.robot
        if event is Event.EPISODE_START:
            return True
        if event is Event.GRASP_DESCENT:
            if not robot.touching("input_tray") or robot.gripper.separation_m < 0.07:
                return False
            part = robot.part_pose().position
            tcp = data.site_xpos[self._tcp]
            top = part[2] + robot.part_extents()[2] / 2
            return bool(np.linalg.norm(tcp[:2] - part[:2]) < 0.02
                        and 0.0 < tcp[2] - top < 0.04)
        if event is Event.PART_LIFTED:
            return self._held()
        if event is Event.TRANSPORTING:
            # Carried sideways: the vertical lift off the tray is not transport.
            return self._held() and self._tcp_horizontal_speed() > 0.05
        if event is Event.INSERT_DESCENT:
            if not self._held():
                return False
            part = robot.part_pose().position
            vise = cell.vise
            bottom = part[2] - robot.part_extents()[2] / 2
            near = abs(part[0] - vise.centre_x) < 0.03 and \
                abs(part[1] - cell.part_target(clamped=False)[1]) < 0.03
            return bool(near and 0.0 < bottom - vise.base_top_z < 0.06)
        if event is Event.JAW_CLOSING:
            return float(data.qvel[self._jaw_dof]) > 1e-3
        if event is Event.DOOR_MOVING:
            return abs(float(data.qvel[self._door_dof])) > 0.01
        if event is Event.MACHINING_RUNNING:
            return cell.machine.state.value == "machining"
        raise ValueError(f"unhandled event {event}")


class TriggerSchedule:
    """When a trigger becomes due; it fires at most once."""

    def __init__(self, trigger: Trigger) -> None:
        self.trigger = trigger
        self.due_s: float | None = trigger.time_s \
            if trigger.kind is TriggerKind.SIM_TIME else None
        self.fired = False

    def notify_stage(self, stage: Stage, time_s: float) -> None:
        if (self.trigger.kind is TriggerKind.STAGE_ENTRY and self.due_s is None
                and stage is self.trigger.stage):
            self.due_s = time_s + self.trigger.delay_s

    def notify_event(self, occurred: bool, time_s: float) -> None:
        if self.trigger.kind is TriggerKind.EVENT and self.due_s is None and occurred:
            self.due_s = time_s + self.trigger.delay_s

    def poll(self, time_s: float) -> bool:
        """True exactly once, at the first poll at or after the due time."""
        if self.fired or self.due_s is None or time_s + 1e-9 < self.due_s:
            return False
        self.fired = True
        return True
