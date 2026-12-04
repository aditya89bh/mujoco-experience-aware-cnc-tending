"""The memory service gives the frozen selector's answer."""

import json
import threading
from pathlib import Path

import rclpy
from cnc_tending_interfaces.srv import SelectStrategy
from cnc_tending_ros.memory_node import MemoryNode
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node

from cnc_tending.bridge.advice import Advisor
from cnc_tending.phase8 import controllers as registry

CONTEXT = {"shape": "billet", "extent_x_m": 0.08, "extent_y_m": 0.06,
           "extent_z_m": 0.04, "held": True, "lift_slip_m": 0.0005,
           "finger_force_n": 20.0}


def call(client: Node, cli: object, request: SelectStrategy.Request) -> object:
    future = cli.call_async(request)
    done = threading.Event()
    future.add_done_callback(lambda _: done.set())
    assert done.wait(60)
    return future.result()


def test_select_strategy_matches_the_selector() -> None:
    rclpy.init()
    node, client = MemoryNode(), Node("test_memory_client")
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    executor.add_node(client)
    threading.Thread(target=executor.spin, daemon=True).start()
    try:
        cli = client.create_client(SelectStrategy, "select_strategy")
        assert cli.wait_for_service(timeout_sec=10)
        expected = Advisor(Path(registry.get("memory-hybrid-v3").store)).advise(
            "insertion", CONTEXT, "nominal")
        got = call(client, cli, SelectStrategy.Request(
            choice="insertion", context_json=json.dumps(CONTEXT), fallback="nominal"))
        assert got.ok and (got.option, got.reason) == (expected.option, expected.reason)
        assert set(json.loads(got.evidence_json)) == set(expected.evidence)
        grip = call(client, cli, SelectStrategy.Request(
            choice="grip", context_json=json.dumps(CONTEXT), fallback="centred"))
        assert not grip.ok and "observed pose" in grip.reason
    finally:
        executor.shutdown()
        node.destroy_node()
        client.destroy_node()
        rclpy.shutdown()
