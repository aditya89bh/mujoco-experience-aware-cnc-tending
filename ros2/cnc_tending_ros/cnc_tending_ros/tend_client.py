"""Example client: tend one part through the ``tend_cycle`` action.

    ros2 run cnc_tending_ros tend_client --part cylinder --seed 7 \
        --controller memory-hybrid-v3
    ros2 run cnc_tending_ros tend_client --record-key 'parts-1|parts006|...'

Prints each stage as the cell reports it, then the result.
"""

from __future__ import annotations

import argparse
import json

import rclpy
from cnc_tending_interfaces.action import TendCycle
from rclpy.action import ActionClient
from rclpy.node import Node


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record-key", default="")
    parser.add_argument("--part", default="billet")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--controller", default="tuned-v3")
    parser.add_argument("--real-time-factor", type=float, default=0.0)
    parser.add_argument("--record-out", help="write the full episode record (JSON)")
    args = parser.parse_args(argv)

    rclpy.init()
    node = Node("tend_client")
    client = ActionClient(node, TendCycle, "tend_cycle")
    if not client.wait_for_server(timeout_sec=30):
        node.get_logger().error("no /tend_cycle server: is cell_node running?")
        return 1
    goal = TendCycle.Goal(record_key=args.record_key, part=args.part, seed=args.seed,
                          controller=args.controller,
                          real_time_factor=args.real_time_factor)

    def feedback(msg: object) -> None:
        f = msg.feedback  # type: ignore[attr-defined]
        print(f"{f.sim_time_s:8.2f} s  stage {f.stages_started:2d}: {f.stage}")

    sent = client.send_goal_async(goal, feedback_callback=feedback)
    rclpy.spin_until_future_complete(node, sent)
    handle = sent.result()
    if not handle.accepted:
        print("goal refused (see the cell node's log)")
        return 1
    future = handle.get_result_async()
    rclpy.spin_until_future_complete(node, future)
    result = future.result().result
    verdict = "completed" if result.success else (
        f"{result.terminal_category} at {result.failed_stage}: {result.reason}")
    print(f"{verdict}; cycle {result.cycle_time_s:.1f} s simulated, "
          f"{result.recovery_attempts} recovery attempts, dropped={result.dropped}")
    if args.record_out:
        with open(args.record_out, "w") as out:
            json.dump(json.loads(result.record_json), out, indent=1)
    node.destroy_node()
    rclpy.shutdown()
    return 0 if result.success else 2


if __name__ == "__main__":
    raise SystemExit(main())
