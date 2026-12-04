#!/usr/bin/env bash
# Set up the ROS 2 bridge on Ubuntu 24.04 with ROS 2 Jazzy installed
# (apt: ros-jazzy-ros-base python3-colcon-common-extensions).
#
#   bash ros2/setup_env.sh [VENV_DIR] [WORKSPACE_DIR]
#   source ros2/activate.sh [VENV_DIR] [WORKSPACE_DIR]
#
# Jazzy's rclpy is built for Python 3.12, so the bridge runs in a Python
# 3.12 virtual environment that also sees the ROS packages
# (--system-site-packages) and holds this repository's package. ROS
# command-line tools are run with that interpreter, which also works where
# the system's default python3 is another version.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${1:-$REPO/.venv-ros}"
WS="${2:-$REPO/build/ros2_ws}"
set +u; source /opt/ros/jazzy/setup.bash; set -u
python3.12 -m venv --system-site-packages "$VENV"
"$VENV/bin/pip" install -q -e "$REPO[dev]"
mkdir -p "$WS/src"
for pkg in "$REPO"/ros2/*/; do
  ln -sfn "$pkg" "$WS/src/$(basename "$pkg")"
done
(cd "$WS" && "$VENV/bin/python" -m colcon build --symlink-install)
"$VENV/bin/python" - <<'PY'
import mujoco, rclpy, cnc_tending  # noqa: F401
print("ROS 2 bridge environment ready")
PY
