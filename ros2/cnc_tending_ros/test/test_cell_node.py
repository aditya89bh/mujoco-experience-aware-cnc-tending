"""A cycle through the ROS 2 action is the same episode, and is published."""

import json
import threading

import rclpy
from cnc_tending_interfaces.action import TendCycle
from cnc_tending_interfaces.msg import MachineState, StageEvent
from cnc_tending_ros.cell_node import CellNode
from rclpy.action import ActionClient
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import JointState
from tf2_msgs.msg import TFMessage
from visualization_msgs.msg import MarkerArray

from cnc_tending.phase8 import reproduce, runner
from cnc_tending.phase9.replay import find

KEY = ("parts-1|parts006|p8-billet-tall|8285|normal|obs=accurate|wear=new"
       "|cell=standard|memory-hybrid-v3")


def test_tend_cycle_action_reproduces_the_episode_and_publishes() -> None:
    rclpy.init()
    cell = CellNode()
    client = Node("test_client")
    seen: dict[str, list] = {k: [] for k in
                             ("clock", "joints", "tf", "machine", "stages", "scene")}
    latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
    client.create_subscription(Clock, "/clock", seen["clock"].append, 100)
    client.create_subscription(JointState, "/joint_states", seen["joints"].append, 100)
    client.create_subscription(TFMessage, "/tf", seen["tf"].append, 100)
    client.create_subscription(MachineState, "/cell/machine_state",
                               seen["machine"].append, 100)
    client.create_subscription(StageEvent, "/cell/stage_events",
                               seen["stages"].append, 100)
    client.create_subscription(MarkerArray, "/cell/scene", seen["scene"].append,
                               latched)
    executor = MultiThreadedExecutor()
    executor.add_node(cell)
    executor.add_node(client)
    spinner = threading.Thread(target=executor.spin, daemon=True)
    spinner.start()
    try:
        action = ActionClient(client, TendCycle, "tend_cycle")
        assert action.wait_for_server(timeout_sec=10)
        feedback: list = []
        sent = action.send_goal_async(TendCycle.Goal(record_key=KEY),
                                      feedback_callback=feedback.append)
        done = threading.Event()
        sent.add_done_callback(lambda _: done.set())
        assert done.wait(30)
        handle = sent.result()
        assert handle.accepted
        finished = threading.Event()
        future = handle.get_result_async()
        future.add_done_callback(lambda _: finished.set())
        assert finished.wait(600)
        result = future.result().result
        record = json.loads(result.record_json)
        plain, _ = runner.execute(find(KEY))
        assert reproduce.differences(plain, record) == []
        assert result.success is False and result.terminal_category == "safe_stop"
        assert feedback and seen["stages"]
        assert seen["joints"] and seen["tf"] and seen["machine"] and seen["clock"]
        assert seen["scene"] and len(seen["scene"][-1].markers) > 50
        times = [c.clock.sec + c.clock.nanosec * 1e-9 for c in seen["clock"]]
        assert times == sorted(times)
        bad = action.send_goal_async(TendCycle.Goal(part="nonsense"))
        refused = threading.Event()
        bad.add_done_callback(lambda _: refused.set())
        assert refused.wait(30) and not bad.result().accepted
    finally:
        executor.shutdown()
        cell.destroy_node()
        client.destroy_node()
        rclpy.shutdown()
