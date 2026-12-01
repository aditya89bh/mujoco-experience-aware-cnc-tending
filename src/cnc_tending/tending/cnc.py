"""Physical CNC loading and unloading built from manipulation primitives.

Loading inserts the held part onto the fixture base 1 mm from the fixed
jaw, verifies the seating, opens the fingers (the base supports the part
throughout), clamps through the machine controller, verifies jaw forces and
pose, and withdraws along the path validated in the reachability study
(100 mm vertical lift, then out through the door). Releasing before
clamping means jaw and finger forces never oppose each other. The open
fingers sit on the part's x faces while the jaws act on its y faces.

Unloading reverses this: descend around the clamped part, grasp and verify,
let the machine unclamp only after it has measured the grasp itself,
extract, withdraw, and place the part on the output tray.

All observations are exact simulator state. Every action goes through
actuators and stepping; the part is never moved directly.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import mujoco
import numpy as np

from cnc_tending.fixtures.vise import (
    FixtureGeometry,
    ViseState,
    fixture_contact_forces,
    fixture_geometry,
)
from cnc_tending.machine.controller import (
    InterlockError,
    MachineController,
    MachineSettings,
)
from cnc_tending.manipulation.grasping import Manipulator, StageResult, tilted_down
from cnc_tending.manipulation.planning import MotionContext, MotionError
from cnc_tending.robot.franka import HOME_POSTURE
from cnc_tending.robot.kinematics import FloatArray, Pose
from cnc_tending.tending.pick_place import (
    DESTINATION,
    destination_target,
    verify_placement,
)

VISE_SUPPORTS = ("fixture_base", "vise_fixed_jaw", "jaw")
SEAT_GAP_M = 0.001  # pre-clamp clearance to the fixed jaw
SEAT_PRESS_M = 0.0015  # target 1.5 mm into the base: contact despite settle error
DOOR_VIA_Y = -0.42
APPROACH_HEIGHT_M = 0.10
GRASP_TILT_DEG = 30.0


@dataclass(frozen=True)
class SeatingTolerance:
    """Seating limits.

    Position: 2 mm (the task requirement). Tilt 1 degree: over the largest
    clamped width (80 mm) a 1 degree tilt lifts one edge 1.4 mm, inside the
    2 mm position limit, and full-height contact with both jaw faces needs
    the base face flat on the fixture. Yaw 2 degrees: over 80 mm a 2 degree
    yaw leaves 2.8 mm between the corners of a face and a jaw before
    clamping. The 200 N clamp squares a part within this range; larger
    errors indicate a mis-placement. Yaw is not checked for the
    axisymmetric cylinder.
    """

    position_m: float = 0.002
    height_m: float = 0.001
    tilt_rad: float = math.radians(1.0)
    yaw_rad: float = math.radians(2.0)
    stable_m: float = 0.0005


def _level(rotation: FloatArray) -> FloatArray:
    """``rotation`` with its z axis turned onto world z by the smallest rotation."""
    axis = np.cross(rotation[:, 2], (0.0, 0.0, 1.0))
    sine = float(np.linalg.norm(axis))
    if sine < 1e-9:
        return rotation
    angle = math.atan2(sine, float(rotation[2, 2]))
    quat = np.zeros(4)
    mujoco.mju_axisAngle2Quat(quat, axis / sine, angle)
    turn = np.zeros(9)
    mujoco.mju_quat2Mat(turn, quat)
    return np.asarray(turn.reshape(3, 3) @ rotation, dtype=float)


def _yaw_error(expected: FloatArray, actual: FloatArray) -> float:
    relative = expected.T @ actual
    return abs(math.atan2(relative[1, 0], relative[0, 0]))


class CncCell:
    """Robot, machine and fixture geometry for one live simulation."""

    def __init__(self, model: mujoco.MjModel, data: mujoco.MjData,
                 robot: Manipulator | None = None,
                 settings: MachineSettings | None = None,
                 tolerance: SeatingTolerance | None = None) -> None:
        self.model, self.data = model, data
        self.robot = robot or Manipulator(model, data)
        self.machine = MachineController(model, data, self.robot.arm.step,
                                         settings or MachineSettings())
        self.vise: FixtureGeometry = fixture_geometry(model)
        self.tolerance = tolerance or SeatingTolerance()
        x = np.array((1.0, 0.0, 0.0))
        self.grasp_rotations = (tilted_down(x, GRASP_TILT_DEG),
                                tilted_down(-x, GRASP_TILT_DEG))
        self.expected_rotation = self.robot.part_pose().rotation.copy()
        self.symmetric = self.robot.config.workpiece.shape.value == "cylinder"
        self._clamped_pose: FloatArray | None = None

    # --- geometry ---------------------------------------------------------------
    def part_target(self, clamped: bool) -> FloatArray:
        _, dy, dz = self.robot.part_extents()
        gap = 0.0 if clamped else SEAT_GAP_M
        return np.array((self.vise.centre_x,
                         self.vise.fixed_jaw_face_y - gap - dy / 2,
                         self.vise.base_top_z + dz / 2))

    def _grasp_tcp(self, part_centre: FloatArray, rotation: FloatArray) -> Pose:
        top = part_centre[2] + self.robot.part_extents()[2] / 2
        return Pose(np.array((part_centre[0], part_centre[1],
                              top - self.robot.settings.engagement_m)), rotation)

    def above_seat(self, rotation: FloatArray) -> Pose:
        seat = self._grasp_tcp(self.part_target(clamped=False), rotation)
        return Pose(seat.position + (0, 0, APPROACH_HEIGHT_M), rotation)

    def door_via(self, rotation: FloatArray) -> Pose:
        above = self.above_seat(rotation)
        return Pose(np.array((above.position[0], DOOR_VIA_Y, above.position[2])),
                    rotation)

    # --- verification -------------------------------------------------------------
    def _pose_errors(self, target: FloatArray) -> dict[str, float]:
        pose = self.robot.part_pose()
        tilt = math.acos(float(np.clip(pose.rotation[2, 2], -1.0, 1.0)))
        yaw = 0.0 if self.symmetric else _yaw_error(self.expected_rotation,
                                                    pose.rotation)
        return {"position_error_m": float(np.linalg.norm(pose.position[:2]
                                                         - target[:2])),
                "height_error_m": abs(float(pose.position[2] - target[2])),
                "tilt_rad": tilt, "yaw_rad": yaw}

    def _check_pose(self, name: str, target: FloatArray, start: float,
                    base_contact: bool = True, **extra: float) -> StageResult:
        """Pose checks; ``base_contact`` requires measured base contact force.

        Once clamped, the jaws carry the part's weight by friction and the
        base force can drop to zero, so seating on the base is then checked
        geometrically (bottom within 0.5 mm of the base surface).
        """
        errors = {**self._pose_errors(target), **extra}
        tol = self.tolerance
        checks = (
            (errors["position_error_m"] <= tol.position_m,
             f"part {errors['position_error_m'] * 1e3:.2f} mm from the seat"),
            (errors["height_error_m"] <= tol.height_m,
             f"part {errors['height_error_m'] * 1e3:.2f} mm off the fixture base"),
            (errors["tilt_rad"] <= tol.tilt_rad,
             f"part tilted {math.degrees(errors['tilt_rad']):.2f} deg"),
            (errors["yaw_rad"] <= tol.yaw_rad,
             f"part yawed {math.degrees(errors['yaw_rad']):.2f} deg"),
            (self.machine.part_on_fixture() if base_contact
             else errors["height_error_m"] <= 0.0005,
             "part not seated on the fixture base"),
        )
        for ok, reason in checks:
            if not ok:
                return StageResult(name, False, reason, start, float(self.data.time),
                                   errors)
        return StageResult(name, True, "ok", start, float(self.data.time), errors)

    def _machine_op(self, name: str, operation: str) -> StageResult:
        start = float(self.data.time)
        try:
            getattr(self.machine, operation)()
        except InterlockError as error:
            # A refusal can come after the machine waited (for readiness),
            # so the step ends now, not when it was requested.
            return StageResult(name, False, f"interlock: {error}", start,
                               float(self.data.time))
        if self.machine.state.value == "fault":
            return StageResult(name, False, f"machine fault: "
                               f"{self.machine.fault_reason}", start,
                               float(self.data.time))
        return StageResult(name, True, "ok", start, float(self.data.time),
                           {"door_m": self.machine.door_position()})

    def _robot_contact(self, name: str, start: float) -> StageResult | None:
        contact = self.robot.arm.unexpected_contact(
            self.robot.checker.allowed, monitor_workpiece=False)
        if contact is not None:
            return StageResult(name, False, f"robot contact during machine "
                               f"operation: {contact}", start, float(self.data.time))
        return None

    # --- loading stages ---------------------------------------------------------
    def open_for_loading(self) -> StageResult:
        return self._machine_op("open_door_for_loading", "open_door_for_loading")

    def acquire(self) -> list[StageResult]:
        """Pick the raw part from the input tray with the validated tilted grasp."""
        robot = self.robot
        results = [robot.open_gripper()]
        stages: list[Callable[[], StageResult]] = [
            lambda: robot.approach(self.grasp_rotations), robot.align,
            robot.close_and_verify, robot.lift]
        for stage in stages:
            if not results[-1].ok:
                break
            results.append(stage())
        return results

    def plan_branch(self, rotation: FloatArray, held: bool) -> FloatArray:
        """Door-side configuration on an IK branch that reaches the seat.

        Plans backwards, as the reachability study validated: a clear seat
        configuration, then straight lines seat -> above seat -> door. The
        forward motion later retraces these lines from the returned
        configuration.
        """
        robot, planner = self.robot, self.robot.planner
        robot.checker.set_scene(self.data.qpos)
        if held:
            seat = robot._place_tcp(self.part_target(clamped=False)
                                    - (0, 0, SEAT_PRESS_M))
        else:
            seat = self._grasp_tcp(robot.part_pose().position, rotation)
        seat_context = robot._context(VISE_SUPPORTS)
        free_context = robot._context(())
        attempts = planner.solver.solve_all(
            seat, planner.solver.seeds(48, np.random.default_rng(planner.rng_seed)))
        failures = []
        for attempt in attempts:
            if not attempt.success or not planner._clear(attempt.q, seat_context):
                continue
            try:
                up = planner.linear_move(attempt.q, self.above_seat(rotation),
                                         seat_context, "seat->above")
                out = planner.linear_move(up.q[-1], self.door_via(rotation),
                                          free_context, "above->door")
            except MotionError as error:
                failures.append(str(error))
                continue
            return np.asarray(out.q[-1], dtype=float)
        raise MotionError("no seat branch reaches the door: "
                          + (failures[0] if failures else "no clear seat solution"))

    def _route_to_door(self, held: bool, rotation: FloatArray) -> StageResult:
        robot = self.robot
        start = float(self.data.time)
        try:
            goal = self.plan_branch(rotation, held)
            context = robot._context(())
            robot.checker.set_scene(self.data.qpos)
            trajectory = robot.planner.joint_route(robot.arm.q, goal, context,
                                                   "to_door")
        except MotionError as error:
            return StageResult("to_door", False, f"planning: {error}", start, start)
        return robot._execute("to_door", trajectory,
                              robot._context(()).allowed or robot.checker.allowed,
                              monitor_part=held, slip=held)

    def enter_machine(self) -> list[StageResult]:
        rotation = self.robot.tcp_pose().rotation
        results = [self._route_to_door(True, rotation)]
        if results[-1].ok:
            results.append(self.robot.move_linear(self.above_seat(rotation),
                                                  "enter_machine"))
        return results

    def insert(self) -> StageResult:
        """Lower the held part onto the fixture base next to the fixed jaw."""
        robot = self.robot
        robot.refresh_held()
        assert robot.held is not None
        target = self.part_target(clamped=False) - (0, 0, SEAT_PRESS_M)
        # Orient the TCP so that the part, as it actually sits in the hand,
        # arrives level and square to the jaws (corrects in-hand rotation).
        in_hand = robot.held.tcp_from_object
        desired = self.expected_rotation
        if self.symmetric:
            # Level the cylinder's axis but keep its spin: rotation about its
            # own axis is irrelevant and would turn the fingers off the jaw-
            # clear x direction.
            desired = _level(robot.part_pose().rotation)
        rotation = desired @ in_hand.rotation.T
        tcp = Pose(target - rotation @ in_hand.position, rotation)
        # Correct position and orientation above the jaws first, then descend
        # vertically: a diagonal correction of a few millimetres clipped the
        # top of the fixed jaw with only the 1 mm seat gap.
        height = robot.tcp_pose().position[2]
        aligned = Pose(np.array((tcp.position[0], tcp.position[1], height)), rotation)
        result = robot.move_linear(aligned, "insert_align")
        if not result.ok:
            return result
        return robot.move_linear(tcp, "insert", VISE_SUPPORTS)

    def verify_contact(self) -> StageResult:
        """Before release: the held part rests on the base at the seat position.

        Tilt and height are checked after release, once the part can settle
        flat; a part held slightly rotated in the grasp cannot.
        """
        start = float(self.data.time)
        errors = self._pose_errors(self.part_target(clamped=False))
        if not self.machine.part_on_fixture():
            return StageResult("verify_contact", False, "part not touching the "
                               "fixture base", start, start, errors)
        if errors["position_error_m"] > self.tolerance.position_m:
            return StageResult("verify_contact", False, "part "
                               f"{errors['position_error_m'] * 1e3:.2f} mm from the "
                               "seat", start, start, errors)
        return StageResult("verify_contact", True, "ok", start, start, errors)

    def verify_seating(self) -> StageResult:
        """After release and settling: full seating pose on the fixture base."""
        return self._check_pose("verify_seating", self.part_target(clamped=False),
                                float(self.data.time))

    def release_on_fixture(self) -> StageResult:
        result = self.robot.release("fixture_base")
        return StageResult("release_on_fixture", result.ok, result.reason,
                           result.start_s, result.end_s, result.metrics)

    def clamp(self) -> StageResult:
        start = float(self.data.time)
        before = self.robot.part_pose().position.copy()
        for operation in ("confirm_loaded", "clamp"):
            result = self._machine_op(operation, operation)
            if not result.ok:
                return StageResult("clamp", False, result.reason, start,
                                   result.end_s)
        contact = self._robot_contact("clamp", start)
        if contact is not None:
            return contact
        forces = fixture_contact_forces(self.model, self.data)
        limit = self.machine.rated_clamp_force_n
        moved = float(np.linalg.norm(self.robot.part_pose().position - before))
        result = self._check_pose("clamp", self.part_target(clamped=True), start,
                                  base_contact=False,
                                  movable_jaw_n=forces.movable_jaw,
                                  fixed_jaw_n=forces.fixed_jaw, base_n=forces.base,
                                  clamp_motion_m=moved)
        if not result.ok:
            return result
        if min(forces.movable_jaw, forces.fixed_jaw) < 0.9 * limit:
            return StageResult("clamp", False, f"jaw forces {forces.movable_jaw:.0f}/"
                               f"{forces.fixed_jaw:.0f} N below 90 % of {limit:.0f} N",
                               start, float(self.data.time), result.metrics)
        # Legitimate clamp travel: the 1 mm gap, the allowed pre-clamp position
        # error, and about 1 mm of contact compression at 200 N. More means
        # the part was pushed, rolled or lifted rather than squared.
        if moved > SEAT_GAP_M + self.tolerance.position_m + 0.001:
            return StageResult("clamp", False, f"clamping moved the part "
                               f"{moved * 1e3:.1f} mm", start, float(self.data.time),
                               result.metrics)
        self._clamped_pose = self.robot.part_pose().position.copy()
        return result

    def withdraw(self) -> list[StageResult]:
        """Lift the open gripper, leave through the door and verify clearance."""
        rotation = self.robot.tcp_pose().rotation
        results = [self.robot.retreat()]
        if results[-1].ok:
            results.append(self.robot.move_linear(self.door_via(rotation),
                                                  "exit_machine"))
        if results[-1].ok:
            results.append(self.return_home())
        if results[-1].ok:
            results.append(self.verify_clear())
        return results

    def verify_clear(self) -> StageResult:
        start = float(self.data.time)
        intrusions = self.machine.hazard_intrusions()
        if intrusions:
            return StageResult("verify_clear", False, "robot inside the machine: "
                               + ", ".join(intrusions[:3]), start, start)
        return StageResult("verify_clear", True, "ok", start, start)

    def verify_stable(self) -> StageResult:
        """The clamped part has not moved since clamping and is still clamped."""
        start = float(self.data.time)
        assert self._clamped_pose is not None
        moved = float(np.linalg.norm(self.robot.part_pose().position
                                     - self._clamped_pose))
        ok = moved <= self.tolerance.stable_m and \
            self.machine.vise() is ViseState.CLAMPED
        reason = "ok" if ok else (f"part moved {moved * 1e3:.2f} mm after clamping"
                                  if moved > self.tolerance.stable_m
                                  else "clamp lost")
        return StageResult("verify_stable", ok, reason, start, start,
                           {"drift_m": moved})

    def return_home(self) -> StageResult:
        robot = self.robot
        robot.checker.set_scene(self.data.qpos)
        context = MotionContext(finger_opening_m=0.04)
        try:
            trajectory = robot.planner.joint_route(robot.arm.q, np.array(HOME_POSTURE),
                                                  context, "return_home")
        except MotionError as error:
            start = float(self.data.time)
            return StageResult("return_home", False, f"planning: {error}", start,
                               start)
        return robot._execute("return_home", trajectory, robot.checker.allowed)

    # --- unloading stages -------------------------------------------------------
    def open_for_unloading(self) -> StageResult:
        return self._machine_op("open_door_for_unloading", "open_door_for_unloading")

    def reach_clamped_part(self) -> list[StageResult]:
        """From home, through the door, to above the clamped part (fingers open)."""
        rotation = self.grasp_rotations[0]
        self.robot.grasp_rotation = rotation
        results = [self._route_to_door(False, rotation)]
        if results[-1].ok:
            results.append(self.robot.move_linear(self.above_seat(rotation),
                                                  "enter_machine"))
        return results

    def regrasp(self) -> list[StageResult]:
        results = [self.robot.align()]
        if results[-1].ok:
            results.append(self.robot.close_and_verify())
        return results

    def unclamp(self) -> StageResult:
        start = float(self.data.time)
        reference = self.robot.part_in_tcp()
        result = self._machine_op("unclamp", "unclamp")
        if not result.ok:
            return StageResult("unclamp", False, result.reason, start, result.end_s)
        slip = float(np.linalg.norm(self.robot.part_in_tcp() - reference))
        contact = self.robot.gripper.contact()
        metrics = {"slip_m": slip, "left_force_n": contact.left_force_n,
                   "right_force_n": contact.right_force_n}
        if not contact.both or slip > self.robot.settings.max_slip_m:
            return StageResult("unclamp", False, "part not held after unclamping "
                               f"(slip {slip * 1e3:.1f} mm)", start,
                               float(self.data.time), metrics)
        return StageResult("unclamp", True, "ok", start, float(self.data.time),
                           metrics)

    def extract(self) -> list[StageResult]:
        """Lift the part out of the open vise (it may still touch either jaw or
        the base at the start), verify it left them, then exit the door."""
        robot = self.robot
        tcp = robot.tcp_pose()
        results = [robot.move_linear(Pose(tcp.position + (0, 0, APPROACH_HEIGHT_M),
                                          tcp.rotation), "extract", VISE_SUPPORTS)]
        if results[-1].ok and any(robot.touching(s) for s in VISE_SUPPORTS):
            last = results[-1]
            results[-1] = StageResult("extract", False, "part still touching the vise",
                                      last.start_s, last.end_s, last.metrics)
        if results[-1].ok:
            results.append(robot.move_linear(
                self.door_via(robot.tcp_pose().rotation), "exit_machine"))
        return results

    # --- delivery -----------------------------------------------------------------
    def output_target(self) -> FloatArray:
        return destination_target(self.model, float(self.robot.part_extents()[2]))

    def transport_to_output(self) -> StageResult:
        """Carry the extracted part to above the output tray (routed)."""
        robot = self.robot
        start = float(self.data.time)
        context = robot._held_context()
        robot.checker.set_scene(self.data.qpos)
        robot.refresh_held()
        above = robot._place_tcp(self.output_target())
        above = Pose(above.position + (0, 0, APPROACH_HEIGHT_M), above.rotation)
        try:
            goal = robot.planner.configuration(above, robot.arm.q, context)
            trajectory = robot.planner.joint_route(robot.arm.q, goal, context,
                                                   "transport")
        except MotionError as error:
            return StageResult("transport", False, f"planning: {error}", start, start)
        return robot._execute("transport", trajectory,
                              context.allowed or robot.checker.allowed,
                              monitor_part=True, slip=True)

    def _sequence(self, stages: list[Callable[[], StageResult]]) -> list[StageResult]:
        results: list[StageResult] = []
        for stage in stages:
            results.append(stage())
            if not results[-1].ok:
                break
        return results

    def place_output(self) -> list[StageResult]:
        """Transport to the output tray, place and release."""
        robot, target = self.robot, self.output_target()
        return self._sequence([self.transport_to_output,
                               lambda: robot.place(target, DESTINATION),
                               lambda: robot.release(DESTINATION)])

    def deliver_finish(self) -> list[StageResult]:
        """Verify the placement after settling, retreat and return home."""
        robot, target = self.robot, self.output_target()
        return self._sequence([lambda: verify_placement(robot, target),
                               robot.retreat, self.return_home])

    def deliver(self) -> list[StageResult]:
        results = self.place_output()
        return results + self.deliver_finish() if all(r.ok for r in results) \
            else results

    def finish_unloading(self) -> list[StageResult]:
        results = [self._machine_op("confirm_unloaded", "confirm_unloaded")]
        if results[-1].ok:
            results.append(self._machine_op("close_door_empty", "close_door_empty"))
        return results
