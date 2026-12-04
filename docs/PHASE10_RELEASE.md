# Phase 10 release notes: ROS 2 bridge

The simulated CNC tending cell can now be driven and watched from ROS 2
Jazzy. The research code is unchanged: `cnc_tending` has no ROS import,
the Phase 6-8 controllers, planner, safety interlocks, recovery and
memory are the frozen ones, and experiments run without ROS as before.
Usage and interfaces: [ROS 2 bridge](ROS2.md). Plan and as-built
differences: [Phase 10 plan](PHASE10_PLAN.md).

## What was added

- `cnc_tending.bridge` (ROS-free): read-only state snapshots, an
  observer that runs an episode with the frozen Phase 8 runner while
  sampling it, MuJoCo geoms as marker descriptions, goal resolution, and
  an advisor that asks the frozen hybrid selector for one decision.
- `ros2/cnc_tending_interfaces`: the `TendCycle` action, `StageEvent`
  and `MachineState` messages, and the `SelectStrategy` service.
- `ros2/cnc_tending_ros`: `cell_node` (action server; `/clock`,
  `/joint_states`, `/tf`, machine state, stage events, scene markers),
  `memory_node` (`/select_strategy`), `tend_client`, a launch file and an
  RViz configuration.
- `ros2/setup_env.sh` and `ros2/activate.sh`: a Python 3.12 environment
  that sees the ROS packages, with the bridge built by colcon.
- CI job `ROS 2 bridge` in the `ros:jazzy-ros-base` container.

## Validation

| Check | Test | Result |
|---|---|---|
| Observing an episode does not change it: outcome fields, decisions and recovery actions equal to an unobserved run | `tests/test_bridge.py` | passed |
| A cycle requested through the ROS action is the same episode as a plain run of it (`phase8.reproduce.differences` empty); every topic published; `/clock` monotonic; a bad goal refused | `test_cell_node.py` | passed |
| The memory service gives the same answer as calling the advisor (the frozen selector) directly | `test_memory_node.py` | passed |
| The launch file starts both nodes and `ros2 action send_goal` tends one part to its recorded outcome (safe stop) | `test_launch_smoke.py` | passed |
| On the 16 recorded transfer decisions (carry and insertion), the advisor gave the recorded option and reason | checked during development (not a CI test) | 16 of 16 |

The episode used by the ROS tests is the Phase 8 tall-billet episode with
hybrid memory (`parts006`, a safe stop after about 23 s of simulation),
chosen because it is short and exercises memory's choices and a stop.
Raw Phase 8 records are not in the repository, so the tests compare the
ROS run with a plain run of the same episode; the Phase 8 reproduction
check ([reproduce](PHASE8_REPRODUCE.md)) showed plain runs equal to their
records.

## Fixes made during validation

- `activate.sh` no longer sets `MUJOCO_GL=egl`. The bridge does not
  render, and forcing EGL broke `import mujoco` where no EGL library is
  installed (the first CI runs).
- The launch smoke test runs in a ROS domain of its own, so it cannot
  find nodes of the in-process tests run before it.

## Limits

- Whole cycles only: no joint-level control. A `ros2_control` hardware
  interface backed by MuJoCo would be the next step.
- One cycle at a time; cancel is refused (the frozen cycle has no
  interruption point but its own safe stop).
- Goals given as part, seed and controller run new configurations, not
  Phase 8 episodes; their outcomes are not part of any Phase 8 result.
- RViz was not run here (no display); the markers are tested by message
  content.
- No real hardware.
