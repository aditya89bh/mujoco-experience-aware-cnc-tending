"""ROS 2 node owning the simulated CNC tending cell.

Serves the ``tend_cycle`` action (``cnc_tending_interfaces/action/TendCycle``):
each goal runs one complete tending cycle with the frozen research code,
observed through ``cnc_tending.bridge``, which never writes to the
simulator. While a cycle runs the node publishes, stamped with simulated
time:

- ``/clock`` (rosgraph_msgs/Clock);
- ``/joint_states`` (arm, fingers, door and vise jaw);
- ``/tf``: every MuJoCo body as a frame, child of ``world``;
- ``/cell/machine_state`` and ``/cell/stage_events``;
- ``/cell/scene`` (visualization_msgs/MarkerArray, transient local): the
  model's visible geoms, sent once per cycle and fixed to body frames.

The node runs in the repository checkout (parameter ``workdir`` or the
environment variable ``CNC_TENDING_REPO``), where the experiment
definitions and stores live.

Simulated time continues across goals: each cycle starts where the
previous one ended, so ``/clock`` never runs backwards. One cycle runs at
a time; a cancel request is refused, because the frozen cycle has no
interruption point other than its own safe stop (a cycle takes seconds to
a few minutes of computation).
"""

from __future__ import annotations

import json
import math
import os
import threading
import time
from typing import Any

import rclpy
from cnc_tending_interfaces.action import TendCycle
from cnc_tending_interfaces.msg import MachineState, StageEvent
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import JointState
from tf2_ros import TransformBroadcaster
from visualization_msgs.msg import MarkerArray

from cnc_tending.bridge import goals, markers, observe
from cnc_tending.bridge.state import Snapshot
from cnc_tending_ros import convert


class CellNode(Node):
    def __init__(self) -> None:
        super().__init__("cnc_cell")
        # The research code reads experiments/ and docs/data/ relative to the
        # repository: run there (parameter, CNC_TENDING_REPO, or the cwd).
        workdir = str(self.declare_parameter(
            "workdir", os.environ.get("CNC_TENDING_REPO", "")).value)
        if workdir:
            os.chdir(workdir)
        self.rate_hz = float(self.declare_parameter("rate_hz", 50.0).value)
        self.publish_scene = bool(self.declare_parameter("publish_scene", True).value)
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.clock = self.create_publisher(Clock, "/clock", 10)
        self.joints = self.create_publisher(JointState, "/joint_states", 10)
        self.machine = self.create_publisher(MachineState, "/cell/machine_state", 10)
        self.stages = self.create_publisher(StageEvent, "/cell/stage_events", 10)
        self.scene = self.create_publisher(MarkerArray, "/cell/scene", latched)
        self.tf = TransformBroadcaster(self)
        self.offset_s = 0.0            # simulated time before the current cycle
        self.busy = threading.Lock()
        self.server = ActionServer(
            self, TendCycle, "tend_cycle", self.execute,
            goal_callback=self.on_goal, cancel_callback=self.on_cancel,
            callback_group=ReentrantCallbackGroup())
        self.get_logger().info("cnc_cell ready: action /tend_cycle")

    # --- action ------------------------------------------------------------
    def on_goal(self, goal: TendCycle.Goal) -> GoalResponse:
        if not self.busy.acquire(blocking=False):
            self.get_logger().warning("refused: a cycle is already running")
            return GoalResponse.REJECT
        try:
            if not math.isfinite(goal.real_time_factor) or goal.real_time_factor < 0:
                raise ValueError("real_time_factor must be finite and nonnegative")
            goals.episode_for(goal.record_key, goal.part or "billet", goal.seed,
                              goal.controller)
        except Exception as error:
            self.busy.release()
            self.get_logger().warning(f"refused: {error}")
            return GoalResponse.REJECT
        return GoalResponse.ACCEPT

    def on_cancel(self, _: Any) -> CancelResponse:
        return CancelResponse.REJECT

    def execute(self, handle: Any) -> TendCycle.Result:
        goal = handle.request
        try:
            episode = goals.episode_for(goal.record_key, goal.part or "billet",
                                        goal.seed, goal.controller)
            self.get_logger().info(f"cycle: {episode.key}")
            factor = max(0.0, float(goal.real_time_factor))
            started = {"n": 0, "wall": time.perf_counter()}
            last = {"t": 0.0}

            def on_model(model: Any) -> None:
                if self.publish_scene:
                    t = convert.stamp(self.offset_s)
                    self.scene.publish(convert.scene(markers.scene(model), t))

            def on_snapshot(snap: Snapshot) -> None:
                last["t"] = snap.time_s
                if factor > 0:            # pace simulated time to wall time
                    ahead = snap.time_s / factor - (time.perf_counter()
                                                    - started["wall"])
                    if ahead > 0:
                        time.sleep(ahead)
                self.publish_snapshot(snap)

            def on_stage(stage: str, t_s: float) -> None:
                started["n"] += 1
                event = StageEvent(stamp=convert.stamp(self.offset_s + t_s),
                                   stage=stage, index=started["n"])
                self.stages.publish(event)
                handle.publish_feedback(TendCycle.Feedback(
                    stage=stage, sim_time_s=t_s, stages_started=started["n"]))

            record = observe.run(episode, on_snapshot, on_stage, self.rate_hz,
                                 on_model)
            result = result_of(record)
            # SUCCEEDED describes completion of the requested experiment. The
            # manufacturing verdict remains in result.success/terminal_category.
            handle.succeed()
            return result
        except Exception as error:
            self.get_logger().error(f"cycle execution failed: {error}")
            handle.abort()
            return TendCycle.Result(success=False, reason=str(error),
                                    terminal_category="execution_error")
        finally:
            # Preserve monotonic published time even if execution raises after
            # producing snapshots. Do not retain admission after an exception.
            self.offset_s += last["t"] if "last" in locals() else 0.0
            self.busy.release()

    # --- publishing ----------------------------------------------------------
    def publish_snapshot(self, snap: Snapshot) -> None:
        t = convert.stamp(self.offset_s + snap.time_s)
        self.clock.publish(Clock(clock=t))
        self.joints.publish(convert.joint_state(snap, t))
        self.tf.sendTransform(convert.transforms(snap, t))
        self.machine.publish(convert.machine_state(snap, t))


def result_of(record: dict[str, Any]) -> TendCycle.Result:
    terminal = record.get("terminal") or {}
    return TendCycle.Result(
        success=bool(record.get("success")),
        failed_stage=str(record.get("failed_stage") or ""),
        reason=str(record.get("reason") or record.get("exception") or ""),
        cycle_time_s=float(record.get("cycle_time_s") or 0.0),
        dropped=bool(record.get("dropped")),
        recovery_attempts=int(record.get("recovery_attempts") or 0),
        terminal_category=str(terminal.get("category") or ""),
        record_json=json.dumps(record, default=str))


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = CellNode()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
