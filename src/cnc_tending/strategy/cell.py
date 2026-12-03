"""A CNC cell that performs handling steps with chosen parameters.

``StrategyCell`` is the Phase 3 ``CncCell`` with its three fixed
handling parameters made choosable:

- **grip**: the grasp pose (offset along the face, engagement depth),
  wrist tilt and closing direction used to take the part from the tray.
  It governs that acquisition only; grasp retries and the unloading
  regrasp use the validated grip;
- **carry**: the speed and acceleration limits for every held motion
  (recovery may still lower them after a slip, never raise them);
- **insertion**: the approach direction (above-seat height, door waypoint
  depth and lateral shift), the insertion angle (final descent tilted
  towards the open jaw side), the waypoints (alignment height over the
  jaws, a staged descent that settles and re-measures) and the final
  descent speed. They apply while loading; unloading keeps the validated
  geometry. Every route is planned by the existing planner from the
  current state, never replayed.

At each choice point (start of acquisition for the grip; start of the
carry to the machine for carrying limits and insertion, when the grip and
the in-hand behaviour during the lift have been measured) the cell
generates the options
(``strategy.options``), validates them from the current state
(``strategy.validation``) and asks its ``selector`` to pick one valid
option. With the default ``NominalSelector`` the cell behaves exactly as
``CncCell``. Every choice is recorded (``decisions``) with the options
offered, the options rejected with reasons, and the option executed.
"""

from __future__ import annotations

import math
from typing import Any, Protocol

import mujoco
import numpy as np

from cnc_tending.machine.controller import MachineSettings
from cnc_tending.manipulation.grasping import Manipulator, StageResult, tilted_down
from cnc_tending.manipulation.planning import MotionError
from cnc_tending.manipulation.trajectory import HELD_LIMITS, MotionLimits
from cnc_tending.recovery.grasp import _wrap, turned, yaw_period
from cnc_tending.robot.kinematics import FloatArray, Pose
from cnc_tending.strategy.monitor import CarryMonitor
from cnc_tending.strategy.options import (
    OPTIONS_VERSION,
    PartView,
    grip_rejections,
    options,
)
from cnc_tending.strategy.parameters import (
    NOMINAL,
    PARAMETERS_VERSION,
    ActionOption,
    CarryParameters,
    GripParameters,
    InsertionParameters,
)
from cnc_tending.tending.cnc import VISE_SUPPORTS, CncCell

STRATEGY_VERSION = "strategy-cell/3"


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
        self.closures = 0         # grasp closures this episode (incl. retries)

    def close_and_verify(self) -> StageResult:
        self.closures += 1
        return super().close_and_verify()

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
    if grip.yaw_deg:
        plus, minus = turned(plus, math.radians(grip.yaw_deg)), turned(
            minus, math.radians(grip.yaw_deg))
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
        self.lift_slip_m = float("nan")
        self.capped_by_recovery = False
        self.monitor: CarryMonitor | None = None
        self.carry_stability: dict[str, float] = {}
        self._loading = False
        self.insertion_moves: list[dict[str, Any]] = []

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
            current = self.robot.held_limits
            if current.max_tcp_speed_m_s < HELD_LIMITS.max_tcp_speed_m_s:
                # Recovery already slowed carrying after a slip: a choice
                # never raises the limits recovery lowered.
                self.capped_by_recovery = True
                return self._record_choice(option)
            self.robot.held_limits = MotionLimits(
                max_tcp_speed_m_s=p.speed_m_s,
                max_tcp_acceleration_m_s2=p.acceleration_m_s2)
        else:
            self.insertion = p
        self._record_choice(option)

    def _record_choice(self, option: ActionOption) -> None:
        self.chosen[option.choice] = option

    def choose(self, choice: str) -> ActionOption:
        """Generate, validate and select one option for ``choice`` (once per
        episode; the episode then keeps it, and recovery acts on top)."""
        if choice in self.chosen:
            return self.chosen[choice]
        from cnc_tending.strategy.validation import validate

        view = self.part_view()
        offered = options(choice, view)
        checked = [(o, validate(self, o)) for o in offered]
        valid = [o for o, reasons in checked if not reasons]
        rejected = {o.name: reasons for o, reasons in checked if reasons}
        if choice == "grip":
            rejected.update({n: [r] for n, r in grip_rejections(view).items()})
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
            "context": self.context(),
            "selector": self.selector.name, "offered": [o.name for o in offered],
            "valid": [o.name for o in valid], "rejected": rejected,
            "chosen": picked.to_dict(), "versions": versions(),
            "capped_by_recovery": choice == "carry" and self.capped_by_recovery})
        return picked

    # --- choice points ---------------------------------------------------------------
    def acquire(self) -> list[StageResult]:
        self.choose("grip")
        try:
            results = super().acquire()
        finally:
            # The chosen grip governs this acquisition only. Grasp retries
            # and the unloading regrasp use the validated grip: the chosen
            # position was checked for the part as it lay on the tray.
            self.manipulator.grip = GripParameters()
            self.grasp_rotations = grip_rotations(GripParameters())
        for result in results:
            if result.stage == "lift":
                self.lift_slip_m = float(result.metrics.get("slip_m", float("nan")))
        grip = [d for d in self.decisions if d["choice"] == "grip"]
        if grip and "executed_context" not in grip[-1] and self.robot.held is not None:
            # The grasp as actually executed (measured, not commanded).
            grip[-1]["executed_context"] = self.context()
        return results

    def _route_to_door(self, held: bool, rotation: FloatArray) -> StageResult:
        if held:
            self.choose("carry")
            self.choose("insertion")
            self._loading = True
            self._start_monitor()
        return super()._route_to_door(held, rotation)

    def _start_monitor(self) -> None:
        if self.monitor is None and self.robot.held is not None:
            self.monitor = CarryMonitor(self)
            self.robot.arm.step_hooks.append(self.monitor)

    def stop_monitor(self) -> dict[str, float]:
        """End the carry measurements (at release on the fixture, or at the
        end of the episode) and return them."""
        if self.monitor is not None and self.monitor.active:
            self.monitor.active = False
            if self.monitor in self.robot.arm.step_hooks:
                self.robot.arm.step_hooks.remove(self.monitor)
            self.carry_stability = self.monitor.summary()
            for decision in self.decisions:
                if decision["choice"] == "carry":
                    decision["stability"] = dict(self.carry_stability)
        return dict(self.carry_stability)

    def release_on_fixture(self) -> StageResult:
        self.stop_monitor()
        return super().release_on_fixture()

    def part_view(self) -> PartView:
        pose = self.robot.part_pose()
        dims = self.robot.config.workpiece.dimensions_m
        extents = self.robot.part_extents()
        shape = self.robot.config.workpiece.shape.value
        period = yaw_period(shape)
        offset = 0.0
        if period is not None:
            measured = math.atan2(pose.rotation[1, 0], pose.rotation[0, 0])
            designed = math.atan2(self.expected_rotation[1, 0],
                                  self.expected_rotation[0, 0])
            offset = math.degrees(_wrap(measured - designed, period))
        return PartView(shape, (float(dims[0]), float(dims[1]), float(dims[2])),
                        (float(pose.position[0]), float(pose.position[1])),
                        pose.rotation,
                        (float(extents[0]), float(extents[1]), float(extents[2])),
                        yaw_offset_deg=offset)

    # --- controller-visible context ------------------------------------------------
    def context(self) -> dict[str, Any]:
        """What any controller may observe at a choice point: the part's
        shape and measured extents and pose, the fixture's measured offset,
        and, once held, the measured grasp (in-hand offset, tilt, finger
        forces and the slip measured during the lift). Never the injected
        or configured mass, friction or centre of mass."""
        robot = self.robot
        pose = robot.part_pose()
        extents = robot.part_extents()
        yaw = float(np.arctan2(pose.rotation[1, 0], pose.rotation[0, 0]))
        out: dict[str, Any] = {
            "shape": robot.config.workpiece.shape.value,
            "extent_x_m": float(extents[0]), "extent_y_m": float(extents[1]),
            "extent_z_m": float(extents[2]), "part_yaw_rad": yaw,
            "part_tilt_rad": float(np.arccos(np.clip(pose.rotation[2, 2], -1.0,
                                                     1.0))),
            "part_x_m": float(pose.position[0]), "part_y_m": float(pose.position[1]),
            "fixture_x_m": float(self.vise.centre_x),
            "fixture_jaw_y_m": float(self.vise.fixed_jaw_face_y),
            "held": robot.held is not None}
        if robot.held is not None:
            in_hand = robot.part_in_tcp()
            contact = robot.gripper.contact()
            relative = robot.held.tcp_from_object.rotation
            out.update({
                "in_hand_x_m": float(in_hand[0]), "in_hand_y_m": float(in_hand[1]),
                "in_hand_z_m": float(in_hand[2]),
                "in_hand_tilt_rad": float(np.arccos(np.clip(
                    abs(float(relative[2, 2])), -1.0, 1.0))),
                "finger_force_n": float(contact.left_force_n + contact.right_force_n),
                "lift_slip_m": self.lift_slip_m,
                "grasp_closures": self.manipulator.closures})
        return out

    # --- insertion geometry (loading only) ---------------------------------------
    def _active_insertion(self) -> InsertionParameters:
        return self.insertion if self._loading else InsertionParameters()

    def above_seat(self, rotation: FloatArray) -> Pose:
        seat = self._grasp_tcp(self.part_target(clamped=False), rotation)
        height = self._active_insertion().approach_height_m
        return Pose(seat.position + (0, 0, height), rotation)

    def door_via(self, rotation: FloatArray) -> Pose:
        above = self.above_seat(rotation)
        p = self._active_insertion()
        return Pose(np.array((above.position[0] + p.entry_lateral_m, p.door_via_y_m,
                              above.position[2])), rotation)

    def insertion_waypoints(self, height: float) -> tuple[Pose, Pose]:
        """Alignment pose and seated TCP pose for the active insertion,
        starting from a TCP at ``height``.

        The alignment pose is at the alignment height (``height`` itself
        when none is chosen); with a descent angle it is moved towards the
        open (movable-jaw, -y) side so the last move arrives on that slant.
        The fixed jaw is on +y; the part stays level throughout."""
        p = self._active_insertion()
        tcp = self.seat_tcp()
        if p.align_height_m > 0:
            height = min(height, float(tcp.position[2]) + p.align_height_m)
        rise = height - float(tcp.position[2])
        side = rise * math.tan(math.radians(p.descent_angle_deg))
        aligned = Pose(np.array((tcp.position[0], tcp.position[1] - side, height)),
                       tcp.rotation)
        return aligned, tcp

    def plan_branch(self, rotation: FloatArray, held: bool) -> FloatArray:
        """As ``CncCell.plan_branch``; with a chosen alignment waypoint or
        descent angle the backward plan runs seat -> alignment pose -> above
        seat -> door, the lines the forward motion will retrace."""
        p = self._active_insertion()
        if not (held and self.robot.held is not None
                and (p.align_height_m > 0 or p.descent_angle_deg > 0)):
            return super().plan_branch(rotation, held)
        robot, planner = self.robot, self.robot.planner
        robot.checker.set_scene(self.data.qpos)
        above = self.above_seat(rotation)
        aligned, seat = self.insertion_waypoints(float(above.position[2]))
        seat_context = robot._context(VISE_SUPPORTS)
        free_context = robot._context(())
        attempts = planner.solver.solve_all(
            seat, planner.solver.seeds(48, np.random.default_rng(planner.rng_seed)))
        failures = []
        for attempt in attempts:
            if not attempt.success or not planner._clear(attempt.q, seat_context):
                continue
            try:
                q = planner.linear_move(attempt.q, aligned, seat_context,
                                        "seat->aligned").q[-1]
                q = planner.linear_move(q, above, seat_context, "aligned->above").q[-1]
                q = planner.linear_move(q, self.door_via(rotation), free_context,
                                        "above->door").q[-1]
            except MotionError as error:
                failures.append(str(error))
                continue
            return np.asarray(q, dtype=float)
        raise MotionError("no seat branch reaches the door: "
                          + (failures[0] if failures else "no clear seat solution"))

    def _dwell(self, seconds: float) -> None:
        """Hold the arm still (measured position, at rest) for ``seconds``."""
        arm = self.robot.arm
        arm.hold()
        for _ in range(int(round(seconds / self.model.opt.timestep))):
            arm.step()

    def _align_then_lower(self, aligned: Pose, height: float) -> StageResult:
        """Correct position and orientation at the current height, then
        lower straight to the alignment pose (as ``CncCell.insert`` does
        before its vertical descent: a diagonal correction on the way down
        passed the fixed jaw with under a millimetre to spare; probe run
        ins-probe, Phase 6C item 18)."""
        robot = self.robot
        level = Pose(np.array((aligned.position[0], aligned.position[1], height)),
                     aligned.rotation)
        result = self._log(robot.move_linear(level, "insert_align"))
        if not result.ok or aligned.position[2] >= height - 1e-6:
            return result
        # Below the entry height the part is between the jaws: the same
        # contact allowance as the final descent (and as the backward plan).
        return self._log(robot.move_linear(aligned, "insert_lower", VISE_SUPPORTS))

    def _log(self, result: StageResult) -> StageResult:
        """Keep every insertion move (the stage reports only the last)."""
        self.insertion_moves.append({"move": result.stage, "ok": result.ok,
                                     "reason": result.reason,
                                     "start_s": result.start_s,
                                     "end_s": result.end_s})
        return result

    def insert(self) -> StageResult:
        self.insertion_moves = []
        result = self._insert()
        decisions = [d for d in self.decisions if d["choice"] == "insertion"]
        if decisions:
            decisions[-1]["moves"] = list(self.insertion_moves)
        return result

    def _insert(self) -> StageResult:
        p = self._active_insertion()
        if p == InsertionParameters():
            return super().insert()
        robot = self.robot
        robot.refresh_held()
        assert robot.held is not None
        height = float(robot.tcp_pose().position[2])
        aligned, tcp = self.insertion_waypoints(height)
        result = self._align_then_lower(aligned, height)
        if not result.ok:
            return result
        if p.settle_s > 0:
            # Staged: let the part settle in the hand, measure it again and
            # re-plan the last move from the new measurement.
            self._dwell(p.settle_s)
            robot.refresh_held()
            aligned, tcp = self.insertion_waypoints(float(robot.tcp_pose().position[2]))
            result = self._log(robot.move_linear(aligned, "insert_realign",
                                                 VISE_SUPPORTS))
            if not result.ok:
                return result
        carrying = robot.held_limits
        robot.held_limits = MotionLimits(
            max_tcp_speed_m_s=min(carrying.max_tcp_speed_m_s, p.descent_speed_m_s),
            max_tcp_acceleration_m_s2=carrying.max_tcp_acceleration_m_s2)
        try:
            return self._log(robot.move_linear(tcp, "insert", VISE_SUPPORTS))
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
    from cnc_tending.strategy.validation import VALIDATION_VERSION

    return {"cell": STRATEGY_VERSION, "options": OPTIONS_VERSION,
            "parameters": PARAMETERS_VERSION, "validation": VALIDATION_VERSION}


def new_strategy_cell(model: mujoco.MjModel, data: mujoco.MjData,
                      machining_s: float = 5.0,
                      selector: Selector | None = None) -> StrategyCell:
    return StrategyCell(model, data,
                        settings=MachineSettings(machining_duration_s=machining_s),
                        selector=selector)
