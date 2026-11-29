"""Fixture commands and measurable state for later task control."""

from __future__ import annotations

from enum import StrEnum

import mujoco
import numpy as np


class ViseState(StrEnum):
    OPEN = "open"
    MOVING = "moving"
    CLAMPED = "clamped"


def command_jaw(model: mujoco.MjModel, data: mujoco.MjData, target_m: float) -> None:
    """Set a bounded jaw target. This is not a machining safety interlock."""
    joint = model.joint("jaw_slide")
    lower, upper = model.jnt_range[joint.id]
    if not lower <= target_m <= upper:
        raise ValueError("jaw target outside joint limits")
    data.ctrl[model.actuator("jaw_position").id] = target_m


def vise_state(model: mujoco.MjModel, data: mujoco.MjData) -> ViseState:
    """Classify supported part contact using both jaw normal forces."""
    forces = {"jaw": 0.0, "vise_fixed_jaw": 0.0}
    for index, contact in enumerate(data.contact):
        names = {model.geom(contact.geom1).name, model.geom(contact.geom2).name}
        for jaw in forces:
            if jaw in names and "workpiece" in names:
                wrench = np.zeros(6)
                mujoco.mj_contactForce(model, data, index, wrench)
                forces[jaw] += max(0.0, float(wrench[0]))
    if min(forces.values()) >= 0.5:
        return ViseState.CLAMPED
    joint = model.joint("jaw_slide")
    position = float(data.qpos[joint.qposadr[0]])
    if position <= 0.005:
        return ViseState.OPEN
    return ViseState.MOVING


def can_load(model: mujoco.MjModel, data: mujoco.MjData) -> bool:
    """Physical precondition for a later loading controller."""
    door = model.joint("door_slide")
    return (
        float(data.qpos[door.qposadr[0]]) >= 0.45
        and vise_state(model, data) is ViseState.OPEN
    )


def can_machine(model: mujoco.MjModel, data: mujoco.MjData) -> bool:
    """Physical precondition for a later CNC cycle state machine."""
    door = model.joint("door_slide")
    return (
        float(data.qpos[door.qposadr[0]]) <= 0.01
        and vise_state(model, data) is ViseState.CLAMPED
    )
