"""Deterministic CNC machine controller with physically verified interlocks.

The controller owns the door and vise actuators and a machining timer.
Its ``MachineState`` is the machine's logical state, kept separate from the
physical door and jaw positions, which are measured on every check rather
than inferred from commands. Every operation is a transition with explicit
preconditions. An illegal or unsafe request raises ``InterlockError`` and
leaves the state unchanged. A physical failure during an operation (an
obstruction, a timeout, or a clamp or door lost during machining) moves the
machine to ``FAULT``, which only ``acknowledge_fault`` with the door closed
or open and the robot clear can leave.

Machining is a state and timer only; there is no cutting physics.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum

import mujoco
import numpy as np

from cnc_tending.fixtures.vise import (
    ViseState,
    command_jaw,
    fixture_contact_forces,
    fixture_geometry,
    rated_clamp_force_n,
    vise_state,
    workpiece_geoms,
)


class MachineState(StrEnum):
    IDLE = "idle"  # door closed, vise open, no part under machine control
    READY_FOR_LOADING = "ready_for_loading"  # door open, vise open, fixture empty
    LOADED = "loaded"  # part seated on the fixture base, not yet clamped
    CLAMPED = "clamped"  # vise clamps the part, door open
    DOOR_CLOSED = "door_closed"  # clamped part, door closed, robot clear
    MACHINING = "machining"
    MACHINING_COMPLETE = "machining_complete"  # door still closed
    READY_FOR_UNLOADING = "ready_for_unloading"  # door open, part clamped
    UNCLAMPED = "unclamped"  # vise open, part held by the robot
    FAULT = "fault"


class InterlockError(RuntimeError):
    """A request was rejected; the machine state is unchanged."""


@dataclass(frozen=True)
class MachineSettings:
    machining_duration_s: float = 5.0
    door_timeout_s: float = 4.0
    vise_timeout_s: float = 6.0
    door_open_m: float = 0.475
    door_closed_m: float = 0.003
    hazard_margin_m: float = 0.03
    min_grasp_force_n: float = 5.0
    max_seating_error_m: float = 0.002
    max_tilt_rad: float = 0.08726646259971647  # 5 degrees
    ready_timeout_s: float = 2.0
    max_hold_s: float = 2.0

    def __post_init__(self) -> None:
        if not 0.0 < self.machining_duration_s <= 600.0:
            raise ValueError("machining duration must be in (0, 600] s")
        if self.max_seating_error_m <= 0 or self.max_tilt_rad <= 0:
            raise ValueError("seating tolerances must be positive")
        if self.ready_timeout_s < 0 or self.max_hold_s < 0:
            raise ValueError("readiness and hold limits must be non-negative")


@dataclass(frozen=True)
class Transition:
    time_s: float
    source: str
    target: str
    event: str


# Legal transitions: event -> (allowed source states, target state).
TRANSITIONS: dict[str, tuple[frozenset[MachineState], MachineState]] = {
    "open_door_for_loading": (frozenset({MachineState.IDLE}),
                              MachineState.READY_FOR_LOADING),
    "confirm_loaded": (frozenset({MachineState.READY_FOR_LOADING}),
                       MachineState.LOADED),
    "clamp": (frozenset({MachineState.LOADED}), MachineState.CLAMPED),
    "close_door": (frozenset({MachineState.CLAMPED}), MachineState.DOOR_CLOSED),
    "start_machining": (frozenset({MachineState.DOOR_CLOSED}), MachineState.MACHINING),
    "complete_machining": (frozenset({MachineState.MACHINING}),
                           MachineState.MACHINING_COMPLETE),
    "open_door_for_unloading": (frozenset({MachineState.MACHINING_COMPLETE}),
                                MachineState.READY_FOR_UNLOADING),
    "unclamp": (frozenset({MachineState.READY_FOR_UNLOADING}),
                MachineState.UNCLAMPED),
    "confirm_unloaded": (frozenset({MachineState.UNCLAMPED}),
                         MachineState.READY_FOR_LOADING),
    "close_door_empty": (frozenset({MachineState.READY_FOR_LOADING}),
                         MachineState.IDLE),
    # Correction before machining: open the vise on a part the robot holds,
    # e.g. after a clamp fault, to reseat it.
    "release_for_reseat": (frozenset({MachineState.LOADED, MachineState.CLAMPED,
                                      MachineState.FAULT}),
                           MachineState.READY_FOR_LOADING),
}


def _descendants(model: mujoco.MjModel, root: int) -> frozenset[int]:
    found = set()
    for body in range(model.nbody):
        walk = body
        while walk != 0:
            if walk == root:
                found.add(body)
                break
            walk = int(model.body_parentid[walk])
    return frozenset(found)


@dataclass
class MachineController:
    model: mujoco.MjModel
    data: mujoco.MjData
    step: Callable[[], None]
    settings: MachineSettings = field(default_factory=MachineSettings)
    state: MachineState = MachineState.IDLE
    fault_reason: str = ""
    history: list[Transition] = field(default_factory=list)
    # The machine's own status signals (for example low air pressure or a
    # coolant alarm). An empty string means the signal is clear.
    not_ready_reason: str = ""
    hold_reason: str = ""
    # Machining time accumulated for the part now clamped: a stopped or
    # interrupted cycle has not machined the part until this reaches the
    # programmed duration.
    machined_s: float = 0.0

    def __post_init__(self) -> None:
        model = self.model
        self._door = model.joint("door_slide").qposadr[0]
        self._door_dof = model.joint("door_slide").dofadr[0]
        self._door_actuator = model.actuator("door_position").id
        self._door_geom = model.geom("door_panel").id
        self._jaw_dof = model.joint("jaw_slide").dofadr[0]
        self._robot = _descendants(model, model.body("link0").id)
        self._fingers = (model.body("left_finger").id, model.body("right_finger").id)
        self._part_geoms = workpiece_geoms(model)
        self._part_body = model.body("raw_workpiece").id
        self._fixture = fixture_geometry(model)
        self._hazard = self._hazard_box()
        # The vise's rated clamp force, from the cell's configuration: the
        # machine judges clamping against its specification, not against
        # whatever its actuator can currently deliver.
        self.rated_clamp_force_n = rated_clamp_force_n(model)
        if not self.door_closed() or self.vise() is not ViseState.OPEN:
            raise ValueError("machine must start with the door closed and vise open")

    # --- physical observations -----------------------------------------------
    def door_position(self) -> float:
        return float(self.data.qpos[self._door])

    def door_open(self) -> bool:
        return self.door_position() >= self.settings.door_open_m

    def door_closed(self) -> bool:
        return self.door_position() <= self.settings.door_closed_m

    def vise(self) -> ViseState:
        return vise_state(self.model, self.data, self.rated_clamp_force_n)

    def part_on_fixture(self) -> bool:
        return fixture_contact_forces(self.model, self.data).base > 0.0

    def _part_bounds(self) -> tuple[np.ndarray, np.ndarray]:
        """World AABB of the part's collision geometry."""
        model, data = self.model, self.data
        low = np.full(3, np.inf)
        high = np.full(3, -np.inf)
        for geom in self._part_geoms:
            size = model.geom_size[geom]
            rotation = data.geom_xmat[geom].reshape(3, 3)
            kind = model.geom_type[geom]
            if kind == mujoco.mjtGeom.mjGEOM_BOX:
                extent = np.abs(rotation) @ size
            elif kind == mujoco.mjtGeom.mjGEOM_CYLINDER:
                axis = rotation[:, 2]
                extent = np.abs(axis) * size[1] + size[0] * np.sqrt(
                    np.maximum(0.0, 1.0 - axis * axis))
            else:
                extent = np.full(3, model.geom_rbound[geom])
            centre = data.geom_xpos[geom]
            low = np.minimum(low, centre - extent)
            high = np.maximum(high, centre + extent)
        return low, high

    def seating(self) -> tuple[float, float]:
        """Position error and upright tilt from actual part collision geometry."""
        data = self.data
        low, high = self._part_bounds()
        actual = data.xpos[self._part_body]
        fixture = self._fixture
        target = actual + np.array((
            fixture.centre_x - (low[0] + high[0]) / 2,
            fixture.fixed_jaw_face_y - high[1],
            fixture.base_top_z - low[2],
        ))
        part_rotation = data.xmat[self._part_body].reshape(3, 3)
        tilt = float(np.arccos(np.clip(part_rotation[2, 2], -1.0, 1.0)))
        return float(np.linalg.norm(actual - target)), tilt

    def seating_problem(self) -> str | None:
        """Why the part is not correctly seated, or None if it is.

        Before clamping the part must press on the fixture base (measured
        contact force). Once clamped, the jaws can carry its whole weight by
        friction and the base force can be exactly zero (observed for the
        cylinder at 200 N and at 100 N), so the base is then checked
        geometrically: the part's underside within 0.5 mm of the base surface.
        """
        error, tilt = self.seating()
        if self.vise() is ViseState.CLAMPED:
            gap = float(self._part_bounds()[0][2]) - self._fixture.base_top_z
            if gap > 0.0005:
                return f"part {gap * 1e3:.2f} mm above the fixture base"
        elif not self.part_on_fixture():
            return "part not resting on the fixture base"
        if error > self.settings.max_seating_error_m:
            return f"seating error {error * 1e3:.2f} mm"
        if tilt > self.settings.max_tilt_rad:
            return f"part tilted {np.degrees(tilt):.1f} deg"
        return None

    def correctly_seated(self) -> bool:
        return self.seating_problem() is None

    def grasp_verified(self) -> bool:
        """Both fingers press the part (measured, not commanded)."""
        forces = [0.0, 0.0]
        wrench = np.zeros(6)
        for index in range(self.data.ncon):
            c = self.data.contact[index]
            bodies = {int(self.model.geom_bodyid[c.geom1]),
                      int(self.model.geom_bodyid[c.geom2])}
            if not ({int(c.geom1), int(c.geom2)} & self._part_geoms):
                continue
            for side, finger in enumerate(self._fingers):
                if finger in bodies:
                    mujoco.mj_contactForce(self.model, self.data, index, wrench)
                    forces[side] += max(0.0, float(wrench[0]))
        return min(forces) >= self.settings.min_grasp_force_n

    def _hazard_box(self) -> tuple[np.ndarray, np.ndarray]:
        """World AABB of the machine interior plus the door's swept slab."""
        scratch = mujoco.MjData(self.model)
        mujoco.mj_kinematics(self.model, scratch)

        def extent(name: str) -> tuple[np.ndarray, np.ndarray]:
            geom = self.model.geom(name).id
            centre, size = scratch.geom_xpos[geom], self.model.geom_size[geom]
            return centre - size, centre + size

        left, right = extent("machine_left"), extent("machine_right")
        roof, back = extent("machine_roof"), extent("machine_base")
        door = extent("door_panel")
        lower = np.array((left[0][0], door[0][1], back[1][2]))
        upper = np.array((right[1][0], back[1][1], roof[1][2]))
        margin = self.settings.hazard_margin_m
        return lower - margin, upper + margin

    def hazard_intrusions(self) -> list[str]:
        """Robot geoms, and the part unless clamped, inside the hazard region."""
        lower, upper = self._hazard
        clamped = self.vise() is ViseState.CLAMPED
        found = []
        for geom in range(self.model.ngeom):
            body = int(self.model.geom_bodyid[geom])
            is_part = geom in self._part_geoms
            if not (body in self._robot or (is_part and not clamped)):
                continue
            if not (self.model.geom_contype[geom] or self.model.geom_conaffinity[geom]):
                continue
            centre = self.data.geom_xpos[geom]
            radius = float(self.model.geom_rbound[geom])
            if np.all(centre + radius >= lower) and np.all(centre - radius <= upper):
                found.append(self.model.geom(geom).name or self.model.body(body).name)
        return found

    # --- transition machinery -------------------------------------------------
    def _require(self, event: str, *conditions: tuple[bool, str]) -> MachineState:
        sources, target = TRANSITIONS[event]
        if self.state not in sources:
            raise InterlockError(f"{event} not allowed in state {self.state.value}")
        for ok, reason in conditions:
            if not ok:
                raise InterlockError(f"{event} rejected: {reason}")
        return target

    def _enter(self, target: MachineState, event: str) -> None:
        self.history.append(Transition(float(self.data.time), self.state.value,
                                       target.value, event))
        self.state = target

    def _fault(self, reason: str) -> None:
        self.fault_reason = reason
        self._enter(MachineState.FAULT, f"fault: {reason}")

    def _robot_clear(self) -> tuple[bool, str]:
        intrusions = self.hazard_intrusions()
        return (not intrusions,
                f"robot or loose part in the machine: {', '.join(intrusions[:3])}")

    # --- status signals -----------------------------------------------------------
    def signal_not_ready(self, reason: str) -> None:
        """The machine reports it cannot accept a load (e.g. low air pressure)."""
        self.not_ready_reason = reason or "not ready"

    def signal_ready(self) -> None:
        self.not_ready_reason = ""

    def signal_hold(self, reason: str) -> None:
        """The machine pauses its cycle (e.g. a coolant alarm)."""
        self.hold_reason = reason or "hold"

    def release_hold(self) -> None:
        self.hold_reason = ""

    def _await_ready(self) -> str | None:
        """Wait up to the readiness timeout for a not-ready signal to clear;
        the reason if it did not."""
        start = float(self.data.time)
        while self.not_ready_reason and \
                self.data.time - start < self.settings.ready_timeout_s:
            self.step()
        return f"machine not ready: {self.not_ready_reason}" \
            if self.not_ready_reason else None

    # --- physical actions -------------------------------------------------------
    def _move_door(self, target: float) -> str | None:
        """Drive the door; stop where it is on obstruction or timeout."""
        self.data.ctrl[self._door_actuator] = target
        start = float(self.data.time)
        while self.data.time - start < self.settings.door_timeout_s:
            self.step()
            obstruction = self._door_contact()
            if obstruction is not None:
                self.data.ctrl[self._door_actuator] = self.door_position()
                return f"door obstructed by {obstruction}"
            speed = abs(float(self.data.qvel[self._door_dof]))
            if abs(self.door_position() - target) < 0.002 and speed < 0.01:
                return None
        self.data.ctrl[self._door_actuator] = self.door_position()
        return (f"door did not reach {target:.3f} m within "
                f"{self.settings.door_timeout_s} s")

    def _door_contact(self) -> str | None:
        for c in self.data.contact[:self.data.ncon]:
            pair = (int(c.geom1), int(c.geom2))
            if self._door_geom not in pair:
                continue
            other = pair[1] if pair[0] == self._door_geom else pair[0]
            body = int(self.model.geom_bodyid[other])
            if body in self._robot or other in self._part_geoms:
                return str(self.model.geom(other).name or self.model.body(body).name)
        return None

    def _move_jaw(self, target: float, expected: ViseState) -> str | None:
        command_jaw(self.model, self.data, target)
        start = float(self.data.time)
        while self.data.time - start < self.settings.vise_timeout_s:
            self.step()
            speed = abs(float(self.data.qvel[self._jaw_dof]))
            if self.vise() is expected and speed < 1e-3:
                return None
        return (f"vise did not reach {expected.value} within "
                f"{self.settings.vise_timeout_s} s (now {self.vise().value})")

    # --- operations -------------------------------------------------------------
    def open_door_for_loading(self) -> None:
        target = self._require("open_door_for_loading",
                               (self.vise() is ViseState.OPEN, "vise is not open"),
                               (not self.part_on_fixture(), "fixture is not empty"))
        if (not_ready := self._await_ready()) is not None:
            raise InterlockError(f"open_door_for_loading rejected: {not_ready}")
        self._door_then(target, "open_door_for_loading", open_door=True)

    def confirm_loaded(self) -> None:
        target = self._require(
            "confirm_loaded",
            (self.door_open(), "door is not open"),
            (self.vise() is ViseState.OPEN, "vise is not open"),
            (self.part_on_fixture(), "no part resting on the fixture base"),
            (self.correctly_seated(), "part is not seated within position and "
             "orientation tolerance on the fixture base"))
        self._enter(target, "confirm_loaded")

    def clamp(self) -> None:
        target = self._require("clamp", (self.correctly_seated(),
                                         "part is not correctly seated"))
        failure = self._move_jaw(float(self.model.jnt_range[
            self.model.joint("jaw_slide").id, 1]), ViseState.CLAMPED)
        if failure:
            self._fault(failure)
        elif (problem := self.seating_problem()) is not None:
            self._fault(f"part out of seating tolerance after clamping: {problem}")
        else:
            self._enter(target, "clamp")

    def close_door(self) -> None:
        self._require("close_door",
                      (self.vise() is ViseState.CLAMPED, "part not clamped"),
                      (self.correctly_seated(), "part is not correctly seated"),
                      self._robot_clear())
        self._door_then(MachineState.DOOR_CLOSED, "close_door", open_door=False)

    def start_machining(self) -> None:
        target = self._require("start_machining",
                               (self.door_closed(), "door is not closed"),
                               (self.vise() is ViseState.CLAMPED, "part not clamped"),
                               (self.correctly_seated(),
                                "part is not correctly seated"),
                               self._robot_clear())
        self._enter(target, "start_machining")

    def run_machining(self) -> None:
        """Hold the machining state for the configured time, monitoring safety.

        While the machine's hold signal is raised the timer pauses; a hold
        longer than ``max_hold_s`` faults the machine.
        """
        if self.state is not MachineState.MACHINING:
            raise InterlockError(f"machining not running (state {self.state.value})")
        start = float(self.data.time)
        accumulated = self.machined_s  # 0 unless resuming an interrupted cycle
        held = 0.0  # time on hold does not count as machining
        held_since: float | None = None

        def machined() -> float:
            return accumulated + (float(self.data.time) - start - held)

        def fault(reason: str) -> None:
            self.machined_s = machined()
            self._fault(reason)

        while machined() < self.settings.machining_duration_s:
            before = float(self.data.time)
            self.step()
            if self.hold_reason:
                held += float(self.data.time) - before
                held_since = before if held_since is None else held_since
                if self.data.time - held_since > self.settings.max_hold_s:
                    fault(f"machining held longer than "
                          f"{self.settings.max_hold_s} s: {self.hold_reason}")
                    return
            else:
                held_since = None
            if not self.door_closed():
                fault("door left the closed position during machining")
                return
            if self.vise() is not ViseState.CLAMPED:
                fault("clamp lost during machining")
                return
            if (problem := self.seating_problem()) is not None:
                fault(f"part lost fixture seating during machining: {problem}")
                return
        self.machined_s = machined()
        self._enter(TRANSITIONS["complete_machining"][1], "complete_machining")

    def resume_machining(self) -> None:
        """Resume a cycle interrupted only by an over-long hold.

        Allowed from that fault alone (never after the door opened or the
        clamp or seating was lost), with the hold signal clear, the door
        closed, the part clamped and seated, and the robot clear. The cycle
        continues for the machining time still missing; ``machined_s``
        records what was done, so an interrupted cycle never counts as
        complete."""
        resumable = (self.state is MachineState.FAULT
                     and self.fault_reason.startswith("machining held longer"))
        if not resumable:
            raise InterlockError("resume_machining: no interrupted machining cycle")
        clear, reason = self._robot_clear()
        for ok, why in ((not self.hold_reason, "machine still on hold"),
                        (self.door_closed(), "door is not closed"),
                        (self.vise() is ViseState.CLAMPED, "part not clamped"),
                        (self.correctly_seated(), "part is not correctly seated"),
                        (clear, reason)):
            if not ok:
                raise InterlockError(f"resume_machining rejected: {why}")
        self.fault_reason = ""
        self._enter(MachineState.MACHINING, "resume_machining")

    def stop_machining(self, reason: str = "stop requested") -> None:
        """Safe stop: machining halts and the machine enters FAULT."""
        if self.state is not MachineState.MACHINING:
            raise InterlockError(f"machining not running (state {self.state.value})")
        self._fault(f"machining stopped: {reason}")

    def open_door_for_unloading(self) -> None:
        self._require("open_door_for_unloading",
                      (self.vise() is ViseState.CLAMPED, "part not clamped"))
        self._door_then(MachineState.READY_FOR_UNLOADING, "open_door_for_unloading",
                        open_door=True)

    def unclamp(self) -> None:
        target = self._require("unclamp",
                               (self.door_open(), "door is not open"),
                               (self.grasp_verified(),
                                "robot grasp on the part is not verified"))
        failure = self._move_jaw(0.0, ViseState.OPEN)
        if failure:
            self._fault(failure)
        else:
            self._enter(target, "unclamp")

    def close_door_after_fault(self) -> None:
        """Return from a door fault: close the door (stopping on any
        obstruction, as always) and, once it is measured closed, acknowledge
        the fault. Needs the robot clear of the machine and no part loose
        in it; the usual acknowledgement conditions (door closed, vise open,
        robot clear) are then checked by ``acknowledge_fault``."""
        if self.state is not MachineState.FAULT:
            raise InterlockError("close_door_after_fault: machine is not in fault")
        clear, reason = self._robot_clear()
        if not clear:
            raise InterlockError(f"close_door_after_fault rejected: {reason}")
        failure = self._move_door(0.0)
        if failure:
            self.fault_reason = failure
            return
        if self.door_closed():
            self.acknowledge_fault()

    def release_for_reseat(self) -> None:
        """Open the vise before machining so the robot can reseat the part.

        Allowed from LOADED, CLAMPED or a FAULT before machining, only with
        the door open and the robot's grasp on the part measured by the
        machine (as for unclamping). A fault is cleared once the vise has
        opened, with the part still on the fixture base under robot control.
        """
        target = self._require("release_for_reseat",
                               (self.door_open(), "door is not open"),
                               (self.grasp_verified(),
                                "robot grasp on the part is not verified"),
                               (not any(t.event == "start_machining"
                                        for t in self.history),
                                "machining has already started"))
        failure = self._move_jaw(0.0, ViseState.OPEN)
        if failure:
            self._fault(failure)
            return
        self.fault_reason = ""
        self._enter(target, "release_for_reseat")

    def confirm_unloaded(self) -> None:
        target = self._require("confirm_unloaded",
                               (not self.part_on_fixture(), "part still on fixture"),
                               (self.vise() is ViseState.OPEN, "vise is not open"),
                               self._robot_clear())
        self._enter(target, "confirm_unloaded")

    def close_door_empty(self) -> None:
        self._require("close_door_empty",
                      (not self.part_on_fixture(), "fixture is not empty"),
                      self._robot_clear())
        self._door_then(MachineState.IDLE, "close_door_empty", open_door=False)

    def acknowledge_fault(self) -> None:
        """Leave FAULT for IDLE once the machine is physically safe again."""
        if self.state is not MachineState.FAULT:
            raise InterlockError("no fault to acknowledge")
        clear, reason = self._robot_clear()
        if not clear or not self.door_closed() or self.vise() is not ViseState.OPEN:
            raise InterlockError("fault cannot be cleared: door must be closed, vise "
                                 "open and robot clear")
        self.fault_reason = ""
        self._enter(MachineState.IDLE, "acknowledge_fault")

    def _door_then(self, target: MachineState, event: str, open_door: bool) -> None:
        goal = float(self.model.jnt_range[self.model.joint("door_slide").id, 1]) \
            if open_door else 0.0
        failure = self._move_door(goal)
        if failure:
            self._fault(failure)
            return
        reached = self.door_open() if open_door else self.door_closed()
        if not reached:
            self._fault(f"door position {self.door_position():.3f} m after {event}")
            return
        self._enter(target, event)
