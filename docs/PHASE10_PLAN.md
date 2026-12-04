# Phase 10 plan: a ROS 2 bridge to the MuJoCo tending cell

**Goal.** Make the simulated CNC tending cell usable from ROS 2, the
standard robotics middleware, without changing the system that Phases 6-8
evaluated. A ROS 2 user should be able to launch the cell, ask it to tend
a part, watch it in RViz, read joint states and frames, and query the
experience memory, using standard ROS 2 interfaces.

**What it is not.** Not a port: the controllers, planner, safety
interlocks, recovery and memory stay the frozen Python code. Not MoveIt 2
or ros2_control (listed as options at the end). No real hardware.

## Principles

1. **The research core does not depend on ROS.** `cnc_tending` keeps no
   ROS import; experiments keep running without ROS. The bridge is a
   separate ROS 2 package that imports `cnc_tending`.
2. **The bridge only observes and commands at the episode level.** ROS
   publishing happens in a step hook that reads the simulator state and
   never writes it, so an episode run through ROS is the same episode.
   This is tested: a cycle requested through the ROS action returns a
   record identical (in every compared field) to the stored Phase 8
   record of the same key (`phase8.reproduce.differences`).
3. **Simulated time is the ROS time.** The cell node publishes `/clock`
   from the simulator; every message is stamped with simulated time, so
   tools like RViz and rosbag see a consistent timeline whether the
   simulation runs faster or slower than real time.
4. **Typed interfaces for what users need, the full record for
   everything else.** Results, feedback and memory answers have typed
   fields; the complete Phase 8 record is also returned as JSON.

## Packages (under `ros2/`)

- `cnc_tending_interfaces` (ament_cmake): messages and actions.
  - `action/TendCycle`: goal (part, seed, controller, optional Phase 8
    record key, real-time factor); feedback (stage, simulated time,
    progress); result (success, failed stage, reason, cycle time,
    dropped, recovery attempts, terminal category, record JSON).
  - `msg/StageEvent`: stage name, ok, reason, start and end time.
  - `msg/MachineState`: door, clamp, spindle, cycle state.
  - `srv/SelectStrategy`: a choice point (grip, carry, insertion) and
    its context; the memory's option, whether it changed the fallback,
    its reason and evidence summary.
- `cnc_tending_ros` (ament_python): nodes, launch files, RViz config.
  - `cell_node`: owns one simulation; serves `TendCycle`; publishes
    `/clock`, `/joint_states`, `/tf` (world, robot base, hand, workpiece,
    vise, door), `/cell/stage_events`, `/cell/machine_state` and, for
    RViz, `/cell/scene` (`visualization_msgs/MarkerArray` generated from
    the MuJoCo model's geoms and meshes, so no separate URDF is needed).
  - `memory_node`: serves `SelectStrategy` from a read-only experience
    store (the frozen hybrid selector).
  - `launch/cell.launch.py`: both nodes, optional RViz.

## Commits (about 12-15)

1. This plan.
2. ROS 2 environment notes: Jazzy on Ubuntu 24.04, Python 3.12,
   installing `cnc_tending` into the ROS environment; a check script.
3. `cnc_tending_interfaces`: action, messages, service; colcon build.
4. Simulation state extraction, ROS-free and unit-tested in the core
   (`cnc_tending/bridge.py`): joint names and positions, named body
   poses, machine state, stage events; a step hook that samples them at
   a fixed simulated-time rate.
5. MuJoCo-to-marker conversion (ROS-free core plus a thin ROS adapter):
   every visible geom as a box, cylinder, sphere or mesh marker.
6. `cell_node`: `/clock`, `/joint_states`, `/tf`, machine state and stage
   events while a cycle runs.
7. `TendCycle` action server with feedback and result. *As built:*
   cancel is refused. Stopping at a stage boundary would need a new
   interruption point inside the frozen cycle, which the bridge must not
   add; the cycle's only stop is its own safe stop. A second goal is
   refused while a cycle runs.
8. Equivalence test: cycles through ROS reproduce stored Phase 8 records
   (one per experiment type).
9. `memory_node` and `SelectStrategy`, with a test against the
   selector's direct answer.
10. Launch file and RViz configuration; a smoke test that launches both
    nodes and completes one cycle.
11. A command-line client example (`ros2 action send_goal ...`) and a
    Python client example.
12. CI job in the `ros:jazzy` container: build, unit and integration
    tests.
13. Documentation: `docs/ROS2.md` (architecture, topics, how to run,
    limits), README section.
14. Validation and release notes.

## As built

- Goals either name a Phase 8 record key (re-executed exactly) or give a
  part, seed and controller (default `tuned-v3`); the latter run as a
  new configuration with the part's standard variation for that seed,
  not as a Phase 8 episode.
- The state extraction lives in `cnc_tending.bridge` (`state`, `observe`,
  `markers`, `goals`, `advice`), with no ROS import.
- `StageEvent` carries the stage name, its index and its start time;
  stage outcomes are in the action result and record. `MachineState`
  carries the machine controller state, fault, machined time and the
  door and jaw positions.
- Every named MuJoCo body is published as a `/tf` frame.

## Risks

- **Python versions.** ROS 2 Jazzy's `rclpy` is built for Python 3.12;
  the core supports 3.11+ and is tested on 3.11 and 3.14 in CI. The
  bridge is tested on 3.12 in the ROS container.
- **Speed.** Publishing every simulation step would slow episodes; the
  hook samples at a fixed simulated rate (default 50 Hz), which does not
  affect physics.
- **RViz without a display.** In this environment RViz cannot be shown;
  the marker output is tested by message content, and RViz is for users
  with a desktop.

## Options after Phase 10 (not planned)

- A `ros2_control` hardware interface backed by MuJoCo, so standard
  controllers (joint trajectory controller) drive the simulated Panda.
- MoveIt 2 as an alternative planner, evaluated against the frozen
  planner with the Phase 7 protocol, as a separate comparison.
- `franka_ros2` on a real Panda: the same action interface, with the
  hardware's own safety system.
