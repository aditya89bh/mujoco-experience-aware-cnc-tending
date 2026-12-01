"""Fixture commands and measurable state for later task control."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import mujoco
import numpy as np

from cnc_tending.environment.builder import model_config

WORKPIECE_BODY = "raw_workpiece"
MOVABLE_JAW_GEOM = "jaw"
FIXED_JAW_GEOM = "vise_fixed_jaw"
FIXTURE_BASE_GEOM = "fixture_base"
OPEN_LIMIT_M = 0.005
CLOSED_TOLERANCE_M = 0.002
CLAMP_FORCE_FRACTION = 0.5


class ViseState(StrEnum):
    OPEN = "open"
    MOVING = "moving"
    CLAMPED = "clamped"
    CLOSED_EMPTY = "closed_empty"


@dataclass(frozen=True)
class FixtureContactForces:
    """Summed normal forces (N) between the workpiece body and fixture parts."""

    movable_jaw: float
    fixed_jaw: float
    base: float


def workpiece_geoms(model: mujoco.MjModel) -> frozenset[int]:
    """All collision geoms attached to the workpiece body, whatever their names."""
    body = model.body(WORKPIECE_BODY).id
    return frozenset(int(i) for i in np.flatnonzero(model.geom_bodyid == body))


def fixture_contact_forces(
    model: mujoco.MjModel, data: mujoco.MjData
) -> FixtureContactForces:
    """Measure contact normal forces; this is not the commanded actuator force."""
    part = workpiece_geoms(model)
    targets = {
        model.geom(MOVABLE_JAW_GEOM).id: "movable_jaw",
        model.geom(FIXED_JAW_GEOM).id: "fixed_jaw",
        model.geom(FIXTURE_BASE_GEOM).id: "base",
    }
    forces = dict.fromkeys(targets.values(), 0.0)
    wrench = np.zeros(6)
    for index in range(data.ncon):
        contact = data.contact[index]
        pair = (int(contact.geom1), int(contact.geom2))
        for own, other in (pair, pair[::-1]):
            if own in part and other in targets:
                mujoco.mj_contactForce(model, data, index, wrench)
                forces[targets[other]] += max(0.0, float(wrench[0]))
    return FixtureContactForces(**forces)


def rated_clamp_force_n(model: mujoco.MjModel) -> float:
    """The vise's rated clamp force: the configured value the model was built
    with (the actuator limit for a model not built from a configuration)."""
    try:
        return float(model_config(model).fixture.clamp_force_n)
    except ValueError:
        return float(model.actuator_forcerange[model.actuator("jaw_position").id, 1])


def clamp_threshold_n(model: mujoco.MjModel, rated_force_n: float | None = None
                      ) -> float:
    """Minimum measured force per jaw for CLAMPED: half the rated clamp force.

    ``rated_force_n`` is the clamp force the vise is specified for. Without
    it the actuator's force limit stands in, which is the same value unless
    the actuator has degraded.
    """
    if rated_force_n is None:
        rated_force_n = float(
            model.actuator_forcerange[model.actuator("jaw_position").id, 1])
    return CLAMP_FORCE_FRACTION * rated_force_n


def command_jaw(model: mujoco.MjModel, data: mujoco.MjData, target_m: float) -> None:
    """Set a bounded jaw target. This is not a machining safety interlock."""
    joint = model.joint("jaw_slide")
    lower, upper = model.jnt_range[joint.id]
    if not lower <= target_m <= upper:
        raise ValueError("jaw target outside joint limits")
    data.ctrl[model.actuator("jaw_position").id] = target_m


def vise_state(model: mujoco.MjModel, data: mujoco.MjData,
               rated_force_n: float | None = None) -> ViseState:
    """Classify the vise from measured jaw contacts and jaw position.

    CLAMPED: both jaws press the workpiece with at least half the rated
    clamp force, measured from contacts rather than from the actuator.
    CLOSED_EMPTY: the jaw is at its closed stop and touches no workpiece geom.
    OPEN: the jaw is within the open band and the part is not clamped.
    MOVING: any other intermediate condition, including partial contact.
    """
    forces = fixture_contact_forces(model, data)
    if min(forces.movable_jaw, forces.fixed_jaw) >= clamp_threshold_n(
            model, rated_force_n):
        return ViseState.CLAMPED
    joint = model.joint("jaw_slide")
    position = float(data.qpos[joint.qposadr[0]])
    upper = float(model.jnt_range[joint.id, 1])
    if (position >= upper - CLOSED_TOLERANCE_M
            and forces.movable_jaw == 0.0 and forces.fixed_jaw == 0.0):
        return ViseState.CLOSED_EMPTY
    if position <= OPEN_LIMIT_M:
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


@dataclass(frozen=True)
class FixtureGeometry:
    """World-frame vise features measured from the compiled model (metres)."""

    centre_x: float
    fixed_jaw_face_y: float
    open_jaw_face_y: float
    base_top_z: float
    jaw_top_z: float


def fixture_geometry(model: mujoco.MjModel) -> FixtureGeometry:
    """Measure the vise at its open position, so callers need no layout constants."""
    data = mujoco.MjData(model)
    mujoco.mj_kinematics(model, data)

    def box(name: str) -> tuple[np.ndarray, np.ndarray]:
        geom = model.geom(name).id
        return data.geom_xpos[geom], model.geom_size[geom]

    base, base_size = box(FIXTURE_BASE_GEOM)
    fixed, fixed_size = box(FIXED_JAW_GEOM)
    movable, movable_size = box(MOVABLE_JAW_GEOM)
    return FixtureGeometry(
        centre_x=float(base[0]),
        fixed_jaw_face_y=float(fixed[1] - fixed_size[1]),
        open_jaw_face_y=float(movable[1] + movable_size[1]),
        base_top_z=float(base[2] + base_size[2]),
        jaw_top_z=float(fixed[2] + fixed_size[2]),
    )
