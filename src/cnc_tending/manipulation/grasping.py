"""Reusable physical grasp, transport and release primitives.

Every primitive acts only through the arm and gripper actuators while the
simulation steps. The part is held by simulated finger contacts: there are
no weld constraints and no writes to the part's state. Observations of the
part (pose and dimensions) come from exact simulator state, which stands in
for perception in this phase.

Each primitive returns a ``StageResult`` with physical verification, so a
failure is reported with its stage and reason rather than inferred from
commands.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

import mujoco
import numpy as np

from cnc_tending.environment.builder import model_config
from cnc_tending.manipulation.execution import ArmController, ExecutionResult
from cnc_tending.manipulation.gripper import Gripper
from cnc_tending.manipulation.planning import MotionContext, MotionError, MotionPlanner
from cnc_tending.manipulation.trajectory import HELD_LIMITS, MotionLimits, Trajectory
from cnc_tending.robot.collision import (
    AllowedPairs,
    CollisionChecker,
    HeldObject,
)
from cnc_tending.robot.ik import IKSolver
from cnc_tending.robot.kinematics import FloatArray, Pose

PART = "raw_workpiece"
FINGER_PAIRS = (("left_finger", PART), ("right_finger", PART))
# Gripping a part's top places the hand within about 8 mm of it by design, so
# near-part motions treat the hand like the fingers. Part displacement is
# verified separately (align push check, release and stability checks).
NEAR_PART_PAIRS = FINGER_PAIRS + (("hand", PART),)


def width_across(shape: str, dims: Sequence[float] | FloatArray,
                 closing: FloatArray) -> float:
    """Width the parallel fingers measure across the part, closing along
    ``closing`` (a unit vector in the part's own frame): the part's
    dimensions projected on it. A cylinder (axis along its own z) is round
    about that axis, so across it the width is its diameter however far it
    has turned (Phase 6C fix: the box projection over-estimated a turned
    cylinder by up to 12 % at 8 degrees and rejected sound grasps). For a
    closing direction along a part axis both forms agree."""
    d = np.asarray(dims, dtype=float)
    if shape == "cylinder":
        radial = float(np.hypot(closing[0], closing[1]))
        return float(d[0] * radial + d[2] * abs(float(closing[2])))
    return float(np.abs(closing) @ d)


def _down(closing: FloatArray) -> FloatArray:
    """TCP z down with the fingers closing along the horizontal ``closing``."""
    y = closing / np.linalg.norm(closing)
    z = np.array((0.0, 0.0, -1.0))
    return np.column_stack((np.cross(y, z), y, z))


def tilted_down(closing: FloatArray, degrees: float) -> FloatArray:
    """``_down`` rotated about world x (the closing axis of x-closing grasps):
    the pads stay flat on the part's x faces while the wrist leans toward the
    machine door (-y). Phase 3.2 reachability found vise loading feasible for
    all parts only with the 30-degree tilt."""
    angle = np.radians(degrees)
    c, s = float(np.cos(angle)), float(np.sin(angle))
    return np.array([[1.0, 0, 0], [0, c, -s], [0, s, c]]) @ _down(closing)


@dataclass(frozen=True)
class GraspSettings:
    engagement_m: float = 0.015  # TCP depth below the part's top face
    approach_height_m: float = 0.10
    lift_height_m: float = 0.10
    min_force_fraction: float = 0.5
    width_tolerance_m: float = 0.004
    # Measured in-hand motion in the tilted machine-loading grasp is up to
    # 2.3 mm (cylinder); 5 mm leaves margin while still flagging a slipping
    # grasp. Loss of two-finger contact is checked separately at every step.
    max_slip_m: float = 0.005
    max_align_push_m: float = 0.002
    drop_height_m: float = 0.002
    release_settle_s: float = 0.5
    rest_speed_m_s: float = 0.002


@dataclass(frozen=True)
class StageResult:
    stage: str
    ok: bool
    reason: str
    start_s: float
    end_s: float
    metrics: dict[str, float] = field(default_factory=dict)


class Manipulator:
    """Arm, gripper, planner and part observation for one live simulation."""

    def __init__(self, model: mujoco.MjModel, data: mujoco.MjData,
                 limits: MotionLimits | None = None,
                 settings: GraspSettings | None = None) -> None:
        self.model, self.data = model, data
        self.config = model_config(model)
        self.settings = settings or GraspSettings()
        self.arm = ArmController(model, data)
        self.gripper = Gripper(self.arm)
        self.checker = CollisionChecker(model)
        self.planner = MotionPlanner(IKSolver(self.arm.kin), self.checker,
                                     limits or MotionLimits(), model.opt.timestep)
        self._part = model.body(PART).id
        self._tcp = model.site("tcp").id
        self.held: HeldObject | None = None
        self.grasp_rotation: FloatArray | None = None
        self.source_support = "input_tray"
        # Speed and acceleration limits for carrying a part (recovery may
        # lower them after a slip; never raised above the validated values).
        self.held_limits: MotionLimits = HELD_LIMITS

    # --- observations (exact simulator state) --------------------------------
    def part_pose(self) -> Pose:
        return Pose(self.data.xpos[self._part].copy(),
                    self.data.xmat[self._part].reshape(3, 3).copy())

    def part_extents(self) -> FloatArray:
        rotation = self.part_pose().rotation
        return np.asarray(np.abs(rotation) @ self.config.workpiece.dimensions_m,
                          dtype=float)

    def part_in_tcp(self) -> FloatArray:
        rotation = self.data.site_xmat[self._tcp].reshape(3, 3)
        return np.asarray(rotation.T @ (self.data.xpos[self._part]
                                        - self.data.site_xpos[self._tcp]), dtype=float)

    def part_speed(self) -> float:
        velocity = np.zeros(6)
        mujoco.mj_objectVelocity(self.model, self.data, mujoco.mjtObj.mjOBJ_BODY,
                                 self._part, velocity, 0)
        return float(np.linalg.norm(velocity[3:]))

    def touching(self, support: str) -> bool:
        geom_body = self.model.geom_bodyid
        target = self.model.geom(support).id
        return any(
            {int(c.geom1), int(c.geom2)} & {target}
            and self._part in (int(geom_body[c.geom1]), int(geom_body[c.geom2]))
            for c in self.data.contact[:self.data.ncon])

    # --- helpers -------------------------------------------------------------
    def _stage(self, name: str, ok: bool, reason: str, start: float,
               **metrics: float) -> StageResult:
        return StageResult(name, ok, reason, start, float(self.data.time), metrics)

    def _execute(self, name: str, build: object, allowed: AllowedPairs,
                 monitor_part: bool = False, slip: bool = False) -> StageResult:
        start = float(self.data.time)
        try:
            trajectory = build() if callable(build) else build
        except MotionError as error:
            return self._stage(name, False, f"planning: {error}", start)
        assert isinstance(trajectory, Trajectory)
        reference = self.part_in_tcp()
        observer = None
        if slip:
            lost_steps = [0]

            def observer() -> str | None:
                moved = float(np.linalg.norm(self.part_in_tcp() - reference))
                if moved > self.settings.max_slip_m:
                    return f"part slipped {moved * 1e3:.1f} mm in the grasp"
                # Sustained loss (50 ms), not single-step contact chatter.
                lost_steps[0] = 0 if self.gripper.contact().both else lost_steps[0] + 1
                if lost_steps[0] >= 25:
                    return "lost two-finger contact with the part"
                return None
        result: ExecutionResult = self.arm.execute(
            trajectory, allowed=allowed, monitor_workpiece=monitor_part,
            observer=observer)
        metrics = {"max_tracking_error_m": result.max_tcp_error_m,
                   "planned_s": trajectory.duration}
        if slip:
            metrics["slip_m"] = float(np.linalg.norm(self.part_in_tcp() - reference))
        return self._stage(name, result.succeeded, result.reason, start, **metrics)

    def _held_context(self, *supports: str) -> MotionContext:
        # The hand holding the part moves rigidly with it: like the fingers,
        # it is part of the grasp rather than an obstacle needing clearance.
        pairs = NEAR_PART_PAIRS + tuple((PART, s) for s in supports)
        return MotionContext(held=self.held,
                             finger_opening_m=self.gripper.separation_m / 2,
                             allowed=AllowedPairs.of(*pairs), limits=self.held_limits)

    def _grasp_pose(self, part: FloatArray, rotation: FloatArray) -> Pose:
        top = part[2] + self.part_extents()[2] / 2
        return Pose(np.array((part[0], part[1], top - self.settings.engagement_m)),
                    rotation)

    # --- primitives ----------------------------------------------------------
    def open_gripper(self) -> StageResult:
        start = float(self.data.time)
        self.gripper.open()
        separation = self.gripper.separation_m
        return self._stage("open_gripper", separation > 0.075,
                           "ok" if separation > 0.075 else
                           f"fingers opened only to {separation * 1e3:.1f} mm",
                           start, separation_m=separation)

    def approach(self, rotations: Sequence[FloatArray] | None = None) -> StageResult:
        """Move above the part. By default the fingers close across the part's
        narrower side, vertically; ``rotations`` gives explicit candidates."""
        start = float(self.data.time)
        self.checker.set_scene(self.data.qpos)
        extents = self.part_extents()
        axis = np.array((1.0, 0.0, 0.0)) if extents[0] <= extents[1] \
            else np.array((0.0, 1.0, 0.0))
        part = self.part_pose().position
        free = MotionContext(finger_opening_m=0.04)
        failures = []
        candidates = rotations if rotations is not None else (_down(axis),
                                                              _down(-axis))
        for rotation in candidates:
            above = self._grasp_pose(part, rotation)
            above = Pose(above.position + (0, 0, self.settings.approach_height_m),
                         rotation)
            try:
                goal = self.planner.configuration(above, self.arm.q, free)
                trajectory = self.planner.joint_move(self.arm.q, goal, free,
                                                     "approach")
            except MotionError as error:
                failures.append(str(error))
                continue
            self.grasp_rotation = rotation
            result = self._execute("approach", trajectory, AllowedPairs())
            return result
        return self._stage("approach", False, "planning: " + "; ".join(failures),
                           start)

    def align(self) -> StageResult:
        """Descend around the part; the open fingers must not push it."""
        assert self.grasp_rotation is not None
        before = self.part_pose().position
        context = MotionContext(finger_opening_m=0.04,
                                allowed=AllowedPairs.of(*NEAR_PART_PAIRS))
        self.checker.set_scene(self.data.qpos)
        goal = self._grasp_pose(before, self.grasp_rotation)
        result = self._execute(
            "align", lambda: self.planner.linear_move(self.arm.q, goal, context,
                                                      "align"),
            AllowedPairs.of(*NEAR_PART_PAIRS))
        pushed = float(np.linalg.norm(self.part_pose().position - before))
        if pushed > self.settings.max_align_push_m:
            reason = f"fingers pushed the part {pushed * 1e3:.1f} mm"
            if not result.ok:
                reason = f"{result.reason}; {reason}"
            return StageResult("align", False, reason, result.start_s,
                               result.end_s, {**result.metrics, "pushed_m": pushed})
        return StageResult(result.stage, result.ok, result.reason, result.start_s,
                           result.end_s, {**result.metrics, "pushed_m": pushed})

    def close_and_verify(self) -> StageResult:
        """Close, then verify contact, width and force on both fingers."""
        start = float(self.data.time)
        assert self.grasp_rotation is not None
        self.gripper.close()
        contact = self.gripper.contact()
        # Width the parallel fingers measure: the part's projection on the
        # closing direction, from its own dimensions in its own frame (for
        # a closing direction along a world axis this equals the world
        # extent along it).
        closing = self.part_pose().rotation.T @ self.grasp_rotation[:, 1]
        expected = width_across(self.config.workpiece.shape.value,
                                self.config.workpiece.dimensions_m, closing)
        minimum = self.settings.min_force_fraction * self.config.gripper.force_n
        metrics = {"left_force_n": contact.left_force_n,
                   "right_force_n": contact.right_force_n,
                   "separation_m": contact.separation_m, "expected_width_m": expected}
        # The small fingertip pads stand 1.5 mm proud of the main pad, with
        # their faces at the finger joint value, so the separation is the
        # contact width less the contact penetration (about 1.3 mm per side
        # at 20 N). On flat faces only these small pads touch, so the
        # summed normal force is lower than the actuator force.
        width = contact.separation_m
        if not contact.both:
            return self._stage("close_and_verify", False, "part not touched by both "
                               f"fingers (separation {width * 1e3:.1f} mm)", start,
                               **metrics)
        if abs(width - expected) > self.settings.width_tolerance_m:
            return self._stage("close_and_verify", False, f"finger width "
                               f"{width * 1e3:.1f} mm, expected {expected * 1e3:.1f}",
                               start, **metrics)
        if min(contact.left_force_n, contact.right_force_n) < minimum:
            return self._stage("close_and_verify", False, "finger force "
                               f"{min(contact.left_force_n, contact.right_force_n):.1f}"
                               f" N below {minimum:.1f} N", start, **metrics)
        rotation = self.data.site_xmat[self._tcp].reshape(3, 3)
        self.held = HeldObject(Pose(self.part_in_tcp(),
                                    rotation.T @ self.part_pose().rotation))
        return self._stage("close_and_verify", True, "ok", start, **metrics)

    def lift(self) -> StageResult:
        """Raise the part vertically; it must follow the TCP without slipping."""
        context = self._held_context(self.source_support)
        self.checker.set_scene(self.data.qpos)
        tcp = self.arm.kin.forward(self.arm.q)
        goal = Pose(tcp.position + (0, 0, self.settings.lift_height_m), tcp.rotation)
        result = self._execute(
            "lift", lambda: self.planner.linear_move(self.arm.q, goal, context, "lift"),
            context.allowed or AllowedPairs(), monitor_part=True, slip=True)
        if result.ok and self.touching(self.source_support):
            return StageResult("lift", False, "part still touching its support",
                               result.start_s, result.end_s, result.metrics)
        return result

    def transport(self, part_target: FloatArray) -> StageResult:
        """Carry the part to above ``part_target`` (part centre position)."""
        assert self.grasp_rotation is not None and self.held is not None
        context = self._held_context()
        self.checker.set_scene(self.data.qpos)
        above = self._place_tcp(part_target)
        above = Pose(above.position + (0, 0, self.settings.approach_height_m),
                     above.rotation)

        def build() -> Trajectory:
            goal = self.planner.configuration(above, self.arm.q, context)
            return self.planner.joint_move(self.arm.q, goal, context, "transport")

        return self._execute("transport", build, context.allowed or AllowedPairs(),
                             monitor_part=True, slip=True)

    def refresh_held(self) -> None:
        """Re-measure the part's pose in the hand (simulator-state observation).

        The tilted grasp lets the part shift up to about 2.5 mm in the hand
        during transfers, so placements use the measured pose instead of the
        pose recorded at grasp time.
        """
        if self.held is None:
            return
        rotation = self.data.site_xmat[self._tcp].reshape(3, 3)
        self.held = HeldObject(Pose(self.part_in_tcp(),
                                    rotation.T @ self.part_pose().rotation))

    def _place_tcp(self, part_target: FloatArray) -> Pose:
        assert self.held is not None
        rotation = self.arm.kin.forward(self.arm.q).rotation
        position = part_target - rotation @ self.held.tcp_from_object.position
        return Pose(position, rotation)

    def place(self, part_target: FloatArray, support: str) -> StageResult:
        """Lower the part until it is ``drop_height_m`` above ``part_target``."""
        self.refresh_held()
        context = self._held_context(support)
        self.checker.set_scene(self.data.qpos)
        target = np.array(part_target) + (0, 0, self.settings.drop_height_m)
        goal = self._place_tcp(target)
        return self._execute(
            "place", lambda: self.planner.linear_move(self.arm.q, goal, context,
                                                      "place"),
            context.allowed or AllowedPairs(), monitor_part=True, slip=True)

    def release(self, support: str) -> StageResult:
        """Open, let the part settle, and verify it rests on ``support``."""
        start = float(self.data.time)
        self.gripper.open()
        settle_end = self.data.time + self.settings.release_settle_s
        while self.data.time < settle_end:
            self.arm.step()
        contact = self.gripper.contact()
        speed = self.part_speed()
        metrics = {"part_speed_m_s": speed, "finger_force_n":
                   contact.left_force_n + contact.right_force_n}
        self.held = None
        if contact.left_force_n + contact.right_force_n > 0.0:
            return self._stage("release", False, "fingers still touch the part", start,
                               **metrics)
        if not self.touching(support):
            return self._stage("release", False, f"part not resting on {support}",
                               start, **metrics)
        if speed > self.settings.rest_speed_m_s:
            return self._stage("release", False, f"part still moving "
                               f"({speed * 1e3:.1f} mm/s)", start, **metrics)
        return self._stage("release", True, "ok", start, **metrics)

    def _context(self, supports: Sequence[str]) -> MotionContext:
        if self.held is not None:
            return self._held_context(*supports)
        return MotionContext(finger_opening_m=0.04,
                             allowed=AllowedPairs.of(*NEAR_PART_PAIRS))

    def move_to(self, pose: Pose, label: str,
                supports: Sequence[str] = ()) -> StageResult:
        """Joint-space move to the clear IK solution nearest the current one."""
        context = self._context(supports)
        self.checker.set_scene(self.data.qpos)

        def build() -> Trajectory:
            goal = self.planner.configuration(pose, self.arm.q, context)
            return self.planner.joint_move(self.arm.q, goal, context, label)

        return self._execute(label, build, context.allowed or AllowedPairs(),
                             monitor_part=self.held is not None,
                             slip=self.held is not None)

    def move_linear(self, pose: Pose, label: str,
                    supports: Sequence[str] = ()) -> StageResult:
        """Straight TCP line to ``pose``, carrying the part if one is held."""
        context = self._context(supports)
        self.checker.set_scene(self.data.qpos)
        return self._execute(
            label, lambda: self.planner.linear_move(self.arm.q, pose, context, label),
            context.allowed or AllowedPairs(), monitor_part=self.held is not None,
            slip=self.held is not None)

    def tcp_pose(self) -> Pose:
        return self.arm.kin.forward(self.arm.q)

    def retreat(self) -> StageResult:
        """Move the open gripper straight up, clear of the released part."""
        context = MotionContext(finger_opening_m=0.04,
                                allowed=AllowedPairs.of(*NEAR_PART_PAIRS))
        self.checker.set_scene(self.data.qpos)
        tcp = self.arm.kin.forward(self.arm.q)
        goal = Pose(tcp.position + (0, 0, self.settings.approach_height_m),
                    tcp.rotation)
        return self._execute(
            "retreat", lambda: self.planner.linear_move(self.arm.q, goal, context,
                                                        "retreat"),
            AllowedPairs.of(*NEAR_PART_PAIRS))
