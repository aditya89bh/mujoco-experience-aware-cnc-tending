"""A CNC cell that performs handling steps with chosen parameters.

``StrategyCell`` is the Phase 3 ``CncCell`` with its three fixed
handling parameters made choosable:

- **grip**: the grasp pose (offset along the face, engagement depth),
  wrist tilt and closing direction used to take the part from the tray
  (and by any grasp retry, which uses the cell's grasp rotations);
- **carry**: the speed and acceleration limits for every held motion
  (recovery may still lower them after a slip, never raise them);
- **insertion**: the above-seat and door waypoints of the loading route,
  the alignment height over the jaws and the final descent speed. They
  apply while loading; unloading keeps the validated geometry.

At each choice point (start of acquisition for grip and carry; start of
the carry to the machine for insertion) the cell generates the options
(``strategy.options``), validates them from the current state
(``strategy.validation``) and asks its ``selector`` to pick one valid
option. With the default ``NominalSelector`` the cell behaves exactly as
``CncCell``. Every choice is recorded (``decisions``) with the options
offered, the options rejected with reasons, and the option executed.
"""

from __future__ import annotations

from typing import Any, Protocol

import mujoco
import numpy as np

from cnc_tending.machine.controller import MachineSettings
from cnc_tending.manipulation.grasping import Manipulator, StageResult, tilted_down
from cnc_tending.manipulation.trajectory import MotionLimits
from cnc_tending.robot.kinematics import FloatArray, Pose
from cnc_tending.strategy.options import OPTIONS_VERSION, options
from cnc_tending.strategy.parameters import (
    NOMINAL,
    PARAMETERS_VERSION,
    ActionOption,
    CarryParameters,
    GripParameters,
    InsertionParameters,
)
from cnc_tending.tending.cnc import VISE_SUPPORTS, CncCell

STRATEGY_VERSION = "strategy-cell/1"


class Selector(Protocol):
    name: str

    def choose(self, choice: str, offered: list[ActionOption],
               cell: StrategyCell) -> ActionOption: ...


class NominalSelector:
    """Always the validated nominal option (the v1/v2 behaviour)."""

    name = "nominal"

    def choose(self, choice: str, offered: list[ActionOption],
               cell: StrategyCell) -> ActionOption:
        return offered[0]


def offset_axis(closing: FloatArray) -> FloatArray:
    """World horizontal axis perpendicular to the closing direction, with a
    fixed sign convention (+y for x-closing grasps, +x otherwise), so an
    offset means the same place on the part for either closing direction."""
    if abs(float(closing[0])) >= abs(float(closing[1])):
        return np.array((0.0, 1.0, 0.0))
    return np.array((1.0, 0.0, 0.0))


class StrategyManipulator(Manipulator):
    """Manipulator whose grasp pose follows the chosen grip parameters."""

    def __init__(self, model: mujoco.MjModel, data: mujoco.MjData) -> None:
        super().__init__(model, data)
        self.grip: GripParameters = GripParameters()

    def _grasp_pose(self, part: FloatArray, rotation: FloatArray) -> Pose:
        top = part[2] + self.part_extents()[2] / 2
        centre = np.asarray(part, dtype=float) + self.grip.offset_m * offset_axis(
            rotation[:, 1])
        return Pose(np.array((centre[0], centre[1], top - self.grip.depth_m)),
                    rotation)


def grip_rotations(grip: GripParameters) -> tuple[FloatArray, FloatArray]:
    """Both mirrored closing directions, the preferred one first (as the
    nominal cell keeps them: the approach takes the first that plans)."""
    x = np.array((1.0, 0.0, 0.0))
    plus, minus = tilted_down(x, grip.tilt_deg), tilted_down(-x, grip.tilt_deg)
    return (minus, plus) if grip.closing < 0 else (plus, minus)


class StrategyCell(CncCell):
    def __init__(self, model: mujoco.MjModel, data: mujoco.MjData,
                 settings: MachineSettings | None = None,
                 selector: Selector | None = None) -> None:
        super().__init__(model, data, robot=StrategyManipulator(model, data),
                         settings=settings)
        self.selector: Selector = selector or NominalSelector()
        self.chosen: dict[str, ActionOption] = {}
        self.decisions: list[dict[str, Any]] = []
        self.insertion: InsertionParameters = InsertionParameters()
        self.carry: CarryParameters = CarryParameters()
        self._loading = False

    @property
    def manipulator(self) -> StrategyManipulator:
        assert isinstance(self.robot, StrategyManipulator)
        return self.robot

    # --- applying parameters ----------------------------------------------------
    def apply(self, option: ActionOption) -> None:
        p = option.parameters
        if isinstance(p, GripParameters):
            self.manipulator.grip = p
            self.grasp_rotations = grip_rotations(p)
        elif isinstance(p, CarryParameters):
            self.carry = p
            self.robot.held_limits = MotionLimits(
                max_tcp_speed_m_s=p.speed_m_s,
                max_tcp_acceleration_m_s2=p.acceleration_m_s2)
        else:
            self.insertion = p
        self.chosen[option.choice] = option

    def choose(self, choice: str) -> ActionOption:
        """Generate, validate and select one option for ``choice`` (once per
        episode; the episode then keeps it, and recovery acts on top)."""
        if choice in self.chosen:
            return self.chosen[choice]
        from cnc_tending.strategy.validation import validate

        offered = options(choice, self.robot.part_extents().tolist())
        checked = [(o, validate(self, o)) for o in offered]
        valid = [o for o, reasons in checked if not reasons]
        rejected = {o.name: reasons for o, reasons in checked if reasons}
        if not valid:
            # Nothing validates from here: keep the nominal option and let the
            # stage fail physically, as the fixed controller would.
            picked = offered[0] if offered else ActionOption("nominal", NOMINAL[choice])
        else:
            picked = self.selector.choose(choice, valid, self)
            if picked not in valid:
                raise ValueError(f"selector {self.selector.name} picked an option "
                                 f"that was not offered: {picked.name}")
        self.apply(picked)
        self.decisions.append({
            "choice": choice, "time_s": float(self.data.time),
            "selector": self.selector.name, "offered": [o.name for o in offered],
            "valid": [o.name for o in valid], "rejected": rejected,
            "chosen": picked.to_dict(), "versions": versions()})
        return picked

    # --- choice points ---------------------------------------------------------------
    def acquire(self) -> list[StageResult]:
        self.choose("grip")
        self.choose("carry")
        return super().acquire()

    def _route_to_door(self, held: bool, rotation: FloatArray) -> StageResult:
        if held:
            self.choose("insertion")
            self._loading = True
        return super()._route_to_door(held, rotation)

    # --- insertion geometry (loading only) ---------------------------------------
    def _active_insertion(self) -> InsertionParameters:
        return self.insertion if self._loading else InsertionParameters()

    def above_seat(self, rotation: FloatArray) -> Pose:
        seat = self._grasp_tcp(self.part_target(clamped=False), rotation)
        height = self._active_insertion().approach_height_m
        return Pose(seat.position + (0, 0, height), rotation)

    def door_via(self, rotation: FloatArray) -> Pose:
        above = self.above_seat(rotation)
        y = self._active_insertion().door_via_y_m
        return Pose(np.array((above.position[0], y, above.position[2])), rotation)

    def insert(self) -> StageResult:
        p = self._active_insertion()
        if p == InsertionParameters():
            return super().insert()
        robot = self.robot
        robot.refresh_held()
        assert robot.held is not None
        tcp = self.seat_tcp()
        height = robot.tcp_pose().position[2]
        if p.align_height_m > 0:
            height = min(height, float(tcp.position[2]) + p.align_height_m)
        aligned = Pose(np.array((tcp.position[0], tcp.position[1], height)),
                       tcp.rotation)
        result = robot.move_linear(aligned, "insert_align")
        if not result.ok:
            return result
        carrying = robot.held_limits
        robot.held_limits = MotionLimits(
            max_tcp_speed_m_s=min(carrying.max_tcp_speed_m_s, p.descent_speed_m_s),
            max_tcp_acceleration_m_s2=carrying.max_tcp_acceleration_m_s2)
        try:
            return robot.move_linear(tcp, "insert", VISE_SUPPORTS)
        finally:
            robot.held_limits = carrying

    def seat_tcp(self) -> Pose:
        """TCP pose that puts the held part level and square on the seat
        (the same target as ``CncCell.insert``)."""
        from cnc_tending.tending.cnc import SEAT_PRESS_M, _level

        robot = self.robot
        assert robot.held is not None
        target = self.part_target(clamped=False) - (0, 0, SEAT_PRESS_M)
        in_hand = robot.held.tcp_from_object
        desired = self.expected_rotation
        if self.symmetric:
            desired = _level(robot.part_pose().rotation)
        rotation = desired @ in_hand.rotation.T
        return Pose(target - rotation @ in_hand.position, rotation)

    def clamp(self) -> StageResult:
        result = super().clamp()
        if result.ok:
            self._loading = False
        return result


def versions() -> dict[str, str]:
    return {"cell": STRATEGY_VERSION, "options": OPTIONS_VERSION,
            "parameters": PARAMETERS_VERSION}


def new_strategy_cell(model: mujoco.MjModel, data: mujoco.MjData,
                      machining_s: float = 5.0,
                      selector: Selector | None = None) -> StrategyCell:
    return StrategyCell(model, data,
                        settings=MachineSettings(machining_duration_s=machining_s),
                        selector=selector)
