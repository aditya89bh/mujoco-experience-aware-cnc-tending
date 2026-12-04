# Source in a shell: source ros2/activate.sh [VENV_DIR] [WORKSPACE_DIR]
_repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
_venv="${1:-$_repo/.venv-ros}"
_ws="${2:-$_repo/build/ros2_ws}"
set +u   # the ROS setup scripts read unset variables
source /opt/ros/jazzy/setup.bash
source "$_ws/install/setup.bash"
source "$_venv/bin/activate"
# Run ROS tools with the bridge's Python 3.12, e.g. `ros2 topic list`.
ros2() { python /opt/ros/jazzy/bin/ros2 "$@"; }
export MUJOCO_GL="${MUJOCO_GL:-egl}"
