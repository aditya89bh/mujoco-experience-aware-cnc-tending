"""ROS 2 node answering ``select_strategy`` from the experience memory.

Serves ``cnc_tending_interfaces/srv/SelectStrategy`` with
``cnc_tending.bridge.advice.Advisor``: the frozen hybrid memory selector
over a read-only experience store (parameter ``store``, by default the
store of ``memory-hybrid-v3``). The store file is never written.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import rclpy
from cnc_tending_interfaces.srv import SelectStrategy
from rclpy.node import Node

from cnc_tending.bridge.advice import Advisor
from cnc_tending.phase8 import controllers as registry


class MemoryNode(Node):
    def __init__(self) -> None:
        super().__init__("cnc_memory")
        workdir = str(self.declare_parameter(
            "workdir", os.environ.get("CNC_TENDING_REPO", "")).value)
        if workdir:
            os.chdir(workdir)
        default = str(registry.get("memory-hybrid-v3").store)
        path = Path(str(self.declare_parameter("store", default).value))
        self.advisor = Advisor(path)
        self.create_service(SelectStrategy, "select_strategy", self.answer)
        self.get_logger().info(
            f"cnc_memory ready: service /select_strategy, "
            f"{len(self.advisor.selector.experiences)} experiences from {path}")

    def answer(self, request: Any, response: Any) -> Any:
        try:
            context = json.loads(request.context_json or "{}")
            context = context.get("context", context)   # a whole decision is fine
            offered = json.loads(request.offered_json) if request.offered_json else None
            advice = self.advisor.advise(request.choice, context, request.fallback,
                                         offered)
        except (ValueError, KeyError, TypeError) as error:
            response.ok, response.reason = False, str(error)
            return response
        response.ok = True
        response.option, response.changed = advice.option, advice.changed
        response.reason = advice.reason
        response.evidence_json = json.dumps(advice.evidence, default=str)
        return response


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = MemoryNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
