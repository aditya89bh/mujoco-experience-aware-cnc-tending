"""Autonomous pick-and-place: input tray to output tray.

An explicit state machine sequences the physical primitives. Each state
has a simulated-time budget; a failed or over-budget state stops the
episode, the arm holds its position, and the outcome is recorded.

Observations are exact simulator state (part pose, size, tray geometry).
This is not perception or sensor-driven autonomy.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum

import mujoco
import numpy as np

from cnc_tending.environment.builder import model_config
from cnc_tending.environment.io import config_to_dict
from cnc_tending.manipulation.grasping import Manipulator, StageResult
from cnc_tending.manipulation.planning import MotionContext, MotionError
from cnc_tending.robot.franka import HOME_POSTURE

SOURCE = "input_tray"
DESTINATION = "output_tray"
PLACEMENT_TOLERANCE_M = 0.010
UPRIGHT_TOLERANCE_RAD = np.radians(5.0)
STABILITY_WINDOW_S = 0.5
STABLE_DRIFT_M = 0.001


class State(StrEnum):
    IDENTIFY = "identify"
    OPEN_GRIPPER = "open_gripper"
    APPROACH = "approach"
    ALIGN = "align"
    GRASP = "grasp"
    LIFT = "lift"
    TRANSPORT = "transport"
    PLACE = "place"
    RELEASE = "release"
    VERIFY_PLACEMENT = "verify_placement"
    RETREAT = "retreat"
    RETURN_HOME = "return_home"


# Simulated-time budget per state (seconds).
BUDGET_S = {
    State.IDENTIFY: 0.5, State.OPEN_GRIPPER: 2.0, State.APPROACH: 20.0,
    State.ALIGN: 10.0, State.GRASP: 2.0, State.LIFT: 10.0, State.TRANSPORT: 20.0,
    State.PLACE: 10.0, State.RELEASE: 3.0, State.VERIFY_PLACEMENT: 1.0,
    State.RETREAT: 10.0, State.RETURN_HOME: 20.0,
}


@dataclass
class StageRecord:
    state: str
    ok: bool
    reason: str
    start_s: float
    end_s: float
    metrics: dict[str, float]


@dataclass
class Episode:
    part: str
    seed: int
    success: bool = False
    failed_state: str = ""
    reason: str = ""
    cycle_time_s: float = 0.0
    placement_error_m: float = float("nan")
    target_m: list[float] = field(default_factory=list)
    final_position_m: list[float] = field(default_factory=list)
    stages: list[StageRecord] = field(default_factory=list)
    config: dict[str, object] = field(default_factory=dict)


def destination_target(model: mujoco.MjModel, part_height_m: float) -> np.ndarray:
    """Part-centre target: resting at the centre of the output tray."""
    data = mujoco.MjData(model)
    mujoco.mj_kinematics(model, data)
    tray = model.geom(DESTINATION).id
    top = data.geom_xpos[tray, 2] + model.geom_size[tray, 2]
    return np.array((data.geom_xpos[tray, 0], data.geom_xpos[tray, 1],
                     top + part_height_m / 2))


def verify_placement(robot: Manipulator, target: np.ndarray) -> StageResult:
    """Settle, then check placement on the output tray (position, height,
    tilt, drift and tray contact)."""
    start = float(robot.data.time)
    before = robot.part_pose()
    while robot.data.time - start < STABILITY_WINDOW_S:
        robot.arm.step()
    after = robot.part_pose()
    error = float(np.linalg.norm(after.position[:2] - target[:2]))
    height = abs(float(after.position[2] - target[2]))
    tilt = float(np.arccos(np.clip(after.rotation[2, 2], -1.0, 1.0)))
    drift = float(np.linalg.norm(after.position - before.position))
    metrics = {"placement_error_m": error, "height_error_m": height,
               "tilt_rad": tilt, "drift_m": drift}
    checks = (
        (error <= PLACEMENT_TOLERANCE_M,
         f"placed {error * 1e3:.1f} mm from target"),
        (height <= 0.003, f"part {height * 1e3:.1f} mm off the tray surface"),
        (tilt <= UPRIGHT_TOLERANCE_RAD, f"part tilted {np.degrees(tilt):.1f} deg"),
        (drift <= STABLE_DRIFT_M, f"part drifted {drift * 1e3:.1f} mm"),
        (robot.touching(DESTINATION), "part not resting on the output tray"),
    )
    for ok, reason in checks:
        if not ok:
            return StageResult("verify_placement", False, reason, start,
                               float(robot.data.time), metrics)
    return StageResult("verify_placement", True, "ok", start,
                       float(robot.data.time), metrics)


class PickAndPlace:
    def __init__(self, model: mujoco.MjModel, data: mujoco.MjData,
                 robot: Manipulator | None = None) -> None:
        self.model, self.data = model, data
        self.robot = robot or Manipulator(model, data)
        self._source = model.geom(SOURCE).id

    def _identify(self) -> StageResult:
        start = float(self.data.time)
        # A freshly spawned part may still be settling onto the tray.
        self.robot.arm.hold()
        while not (self.robot.touching(SOURCE) and self.robot.part_speed() < 1e-3):
            if self.data.time - start >= BUDGET_S[State.IDENTIFY]:
                return StageResult("identify", False,
                                   "no part resting on the input tray", start,
                                   float(self.data.time))
            self.robot.arm.step()
        pose = self.robot.part_pose()
        return StageResult("identify", True, "ok", start, float(self.data.time),
                           {"x_m": float(pose.position[0]),
                            "y_m": float(pose.position[1])})

    def _verify_placement(self, target: np.ndarray) -> StageResult:
        return verify_placement(self.robot, target)

    def _return_home(self) -> StageResult:
        robot = self.robot
        robot.checker.set_scene(self.data.qpos)
        context = MotionContext(finger_opening_m=0.04)
        try:
            trajectory = robot.planner.joint_route(robot.arm.q, np.array(HOME_POSTURE),
                                                  context, "return home")
        except MotionError as error:
            start = float(self.data.time)
            return StageResult("return_home", False, f"planning: {error}", start, start)
        return robot._execute("return_home", trajectory,
                              robot.checker.allowed)

    def run(self, part: str = "", seed: int = 0) -> Episode:
        robot = self.robot
        config = model_config(self.model)
        episode = Episode(part or config.workpiece.shape.value, seed,
                          config=config_to_dict(config))
        start = float(self.data.time)
        target = destination_target(self.model, float(robot.part_extents()[2]))
        episode.target_m = target.round(5).tolist()
        steps: list[tuple[State, Callable[[], StageResult]]] = [
            (State.IDENTIFY, self._identify),
            (State.OPEN_GRIPPER, robot.open_gripper),
            (State.APPROACH, robot.approach),
            (State.ALIGN, robot.align),
            (State.GRASP, robot.close_and_verify),
            (State.LIFT, robot.lift),
            (State.TRANSPORT, lambda: robot.transport(target)),
            (State.PLACE, lambda: robot.place(target, DESTINATION)),
            (State.RELEASE, lambda: robot.release(DESTINATION)),
            (State.VERIFY_PLACEMENT, lambda: self._verify_placement(target)),
            (State.RETREAT, robot.retreat),
            (State.RETURN_HOME, self._return_home),
        ]
        for state, action in steps:
            result = action()
            duration = result.end_s - result.start_s
            ok, reason = result.ok, result.reason
            if ok and duration > BUDGET_S[state]:
                ok, reason = False, (f"exceeded {BUDGET_S[state]:.1f} s budget "
                                     f"({duration:.2f} s)")
            episode.stages.append(StageRecord(state.value, ok, reason, result.start_s,
                                              result.end_s, dict(result.metrics)))
            if state is State.VERIFY_PLACEMENT:
                episode.placement_error_m = result.metrics.get(
                    "placement_error_m", float("nan"))
            if not ok:
                robot.arm.hold()
                episode.failed_state, episode.reason = state.value, reason
                break
        else:
            episode.success = True
            episode.reason = "ok"
        episode.cycle_time_s = float(self.data.time) - start
        episode.final_position_m = robot.part_pose().position.round(5).tolist()
        return episode
