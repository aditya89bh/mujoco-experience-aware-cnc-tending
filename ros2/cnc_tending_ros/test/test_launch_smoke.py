"""Smoke test: the launch file starts both nodes; one cycle completes."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
ROS2 = "/opt/ros/jazzy/bin/ros2"
# A domain of its own: nodes from the in-process tests of the same pytest
# run (also named cnc_cell, also serving /tend_cycle) must not be found.
ENV = dict(os.environ, CNC_TENDING_REPO=str(REPO), ROS_DOMAIN_ID="73")


def ros2(*args: str, timeout: float = 600) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, ROS2, *args], capture_output=True,
                          text=True, timeout=timeout, cwd=REPO, env=ENV)


def test_launch_and_tend_one_cycle() -> None:
    launch = subprocess.Popen([sys.executable, ROS2, "launch", "cnc_tending_ros",
                               "cell.launch.py", f"repo:={REPO}"], env=ENV,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, start_new_session=True)
    try:
        deadline = time.time() + 60
        while time.time() < deadline:
            names = ros2("node", "list", timeout=30).stdout
            if "/cnc_cell" in names and "/cnc_memory" in names:
                break
            time.sleep(2)
        assert "/cnc_cell" in names and "/cnc_memory" in names
        goal = ("{record_key: 'parts-1|parts006|p8-billet-tall|8285|normal"
                "|obs=accurate|wear=new|cell=standard|memory-hybrid-v3'}")
        sent = ros2("action", "send_goal", "/tend_cycle",
                    "cnc_tending_interfaces/action/TendCycle", goal)
        assert "terminal_category: safe_stop" in sent.stdout, sent.stdout[-2000:]
    finally:
        os.killpg(launch.pid, signal.SIGINT)
        launch.wait(timeout=30)
