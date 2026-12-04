# ROS 2 bridge

The simulated CNC tending cell (MuJoCo, Franka Panda, CNC machine with door
and vise) can be driven and watched from ROS 2 Jazzy. The bridge adds
standard ROS 2 interfaces around the research code without changing it:
an episode run through ROS is the same episode, frame for frame, as one
run without ROS, and the tests check this.

```
 ROS 2 graph                                   research code (no ROS)
 ───────────                                   ──────────────────────
 /tend_cycle (action) ──► cell_node ──► cnc_tending.bridge ──► phase8.runner
 /clock, /joint_states,      │          (observe, goals,       (frozen controllers,
 /tf, /cell/* topics   ◄─────┘           state, markers)        planner, safety,
                                                                 recovery, memory)
 /select_strategy (srv) ──► memory_node ──► bridge.advice ──► frozen memory selector
```

## Packages

| Package | Kind | Contents |
|---|---|---|
| `cnc_tending` (repository root) | Python | the research code; `cnc_tending.bridge` is its ROS-free bridge core |
| `ros2/cnc_tending_interfaces` | ament_cmake | `TendCycle` action, `StageEvent` and `MachineState` messages, `SelectStrategy` service |
| `ros2/cnc_tending_ros` | ament_python | `cell_node`, `memory_node`, `tend_client`, launch file, RViz configuration |

## Interfaces

**Action `/tend_cycle`** (`cnc_tending_interfaces/action/TendCycle`): tend
one part. The goal names either a recorded Phase 8 episode (`record_key`,
re-executed exactly) or a `part` (`billet`, `cylinder`, `irregular`),
`seed` and `controller` (for example `tuned-v3`, `memory-hybrid-v3`,
`memory-disabled-v3`). `real_time_factor` paces the simulation (0: as
fast as possible). Feedback: each stage as it starts. Result: success,
failed stage and reason, simulated cycle time, drop, recovery attempts,
terminal category (`completed`, `safe_stop`, `unsafe_stop`) and the full
episode record as JSON. One cycle runs at a time; a second goal is
refused while one runs. Cancelling is refused: the cycle has no
interruption point other than its own safe stop.

**Action status contract.** ROS action `SUCCEEDED` means the requested
experiment finished and returned a record. It does not mean manufacturing
completed: clients must inspect `result.success` and `terminal_category`.
A safe or unsafe stop is a completed experiment with `success=false`.
Infrastructure exceptions abort the ROS action with `execution_error`.
Admission is reserved atomically before accepting a goal, and released after
execution or validation failure. Cancellation is rejected. Shutdown cannot
interrupt a frozen synchronous cycle safely; allow active work to finish
before stopping the process. The observer temporarily wraps module functions,
so run one cell node per process; parallel observation in one process is
unsupported. This bridge provides neither hardware control nor MoveIt 2,
ros2_control or a URDF-based robot description.

**Topics** (published while a cycle runs, stamped with simulated time):

| Topic | Type | Content |
|---|---|---|
| `/clock` | `rosgraph_msgs/Clock` | simulated time, continuing across cycles |
| `/joint_states` | `sensor_msgs/JointState` | 7 arm joints, 2 fingers, door slide, vise jaw |
| `/tf` | `tf2_msgs/TFMessage` | every MuJoCo body as a frame, child of `world` |
| `/cell/machine_state` | `cnc_tending_interfaces/MachineState` | machine controller state, fault, machined time, door and jaw positions |
| `/cell/stage_events` | `cnc_tending_interfaces/StageEvent` | each cycle stage as it starts |
| `/cell/scene` | `visualization_msgs/MarkerArray` (transient local) | the model's visible geoms as markers fixed to body frames, sent once per cycle; no URDF needed |

**Service `/select_strategy`** (`cnc_tending_interfaces/srv/SelectStrategy`):
ask the experience memory how to perform one choice point (`grip`,
`carry`, `insertion`) given the observed context and the conventional
fallback. The answer is the frozen hybrid selector's, from its own
evidence and decision rule, over a read-only store: the option, whether
it changes the fallback, the reason and the evidence per option. Carry
and insertion options come from the catalogue; grip options depend on
how the part lies, so a grip request must list the offered options.

**Parameters.** `cell_node`: `rate_hz` (publishing rate in simulated
time, default 50), `publish_scene` (default true), `workdir`.
`memory_node`: `store` (default: the frozen Phase 6C store), `workdir`.
`workdir` is the repository checkout (default `$CNC_TENDING_REPO`), where
the experiment definitions and stores live.

## Install and run (Ubuntu 24.04, ROS 2 Jazzy)

```bash
sudo apt install ros-jazzy-ros-base ros-jazzy-tf2-ros-py python3-colcon-common-extensions python3-venv
```

```bash
bash ros2/setup_env.sh
```

```bash
source ros2/activate.sh
```

```bash
ros2 launch cnc_tending_ros cell.launch.py repo:=$PWD
```

In a second terminal (after `source ros2/activate.sh`):

```bash
ros2 run cnc_tending_ros tend_client --part billet --seed 3 --controller memory-hybrid-v3
```

```bash
ros2 action send_goal --feedback /tend_cycle cnc_tending_interfaces/action/TendCycle "{part: cylinder, seed: 7, controller: tuned-v3}"
```

```bash
ros2 service call /select_strategy cnc_tending_interfaces/srv/SelectStrategy "{choice: carry, context_json: '{\"shape\": \"billet\", \"held\": true}', fallback: validated}"
```

```bash
ros2 topic echo /cell/stage_events
```

For RViz, install `ros-jazzy-rviz2` and launch with `rviz:=true`; the
configuration shows the scene markers in the `world` frame. To watch at
the speed of the simulation, send goals with `real_time_factor: 1.0`.

`setup_env.sh` creates a Python 3.12 virtual environment that also sees
the ROS packages (Jazzy's `rclpy` is built for Python 3.12), installs this
repository's package into it and builds the two ROS packages with
colcon. `activate.sh` runs ROS tools with that interpreter, which matters
where the system's default `python3` is another version.

## Guarantees and their tests

- **The bridge does not change an episode.** Observation is a step hook
  that copies simulator state and a stage hook that reports stage names;
  neither writes to the simulator. `tests/test_bridge.py` runs an
  episode with and without observation and compares every outcome field,
  decision and recovery action; `ros2/cnc_tending_ros/test/test_cell_node.py`
  does the same through the ROS action, and also checks that every topic
  was published and that `/clock` is monotonic.
- **The memory service answers as the selector would.** On the recorded
  transfer episodes, the advisor reproduced all 16 carry and insertion
  decisions with their stated reasons; `test_memory_node.py` checks the
  service against the advisor.
- **The launch file works with the standard tools.**
  `test_launch_smoke.py` launches both nodes and tends one part with
  `ros2 action send_goal`.
- CI runs these tests in the `ros:jazzy-ros-base` container
  (`.github/workflows/ros2.yml`).

## Limits

- The bridge drives the cell at the level of whole cycles. It does not
  expose joint-level control: the frozen controllers command the arm.
  A `ros2_control` hardware interface backed by MuJoCo would be the next
  step for joint-level use.
- The cell runs one cycle at a time, in one process; simulated time runs
  as fast as the computer allows unless paced.
- Capsule geoms are drawn as cylinders in RViz; planes are not drawn.
- No real hardware. The same action interface could front a real
  Panda through `franka_ros2`, with the hardware's own safety system.
