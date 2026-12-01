# Failure injection framework (Phase 4)

`cnc_tending.failures` injects 16 physically grounded failure scenarios
into the unchanged Phase 3 tending cycle. It records what was injected
(ground truth) separately from what the controller could notice
(symptoms), and scores every episode. No recovery is attempted: the
nominal controller stops safely, as in Phase 3. Recovery, memory and
learning are Phases 5-8.

## Architecture

| Module | Role |
| --- | --- |
| `taxonomy` | F01-F16 identifiers, names and four categories |
| `severity` | Physical parameters with units and bounds, and low, medium and high levels |
| `schema` | Triggers: at stage entry, at a simulated time, or on a physical event plus a delay |
| `symptoms` | Controller-observable symptom kinds (evidence, never a diagnosis) |
| `records` | Ground-truth `InjectionRecord` and `GroundTruthLog` |
| `registry` | Scenario definitions, default triggers, compatible parts, stages and options |
| `configuration` | JSON scenario configurations (examples in `experiments/failures/`) |
| `streams` | Failure random streams, independent of every nominal random source |
| `physics` | `PhysicsOps`: external wrenches, restorable model overrides, setup-only poses and props |
| `injector`, `scheduling`, `lifecycle`, `engine` | Injection interface, trigger scheduling and event detection, lifecycle, and the engine on the existing hooks |
| `scenarios` | The 16 implementations and the factory `plan` |
| `detection` | Symptoms from controller reports and from recorded observations; `DetectionResult` |
| `evaluation` | Evaluator: verdict, latency, false alarms, safe termination |
| `benchmark`, `cli` | Matrix runner, metrics and `cnc-failures` |

The engine attaches to the arm's existing per-step hooks and to a
stage-entry hook in `run_cycle`. There is no second simulation loop. With
`FailureInjector.disabled()`, or with an injection that never triggers, a
cycle is identical to a plain nominal run (tested field for field).

## Scenarios

| ID | Scenario | Mechanism | Trigger | Low / medium / high |
| --- | --- | --- | --- | --- |
| F01 | Part position variation | Initial part pose shifted on the tray | setup | 5 / 15 / 30 mm |
| F02 | Part orientation variation | Initial part yaw (billet, irregular) | setup | 5 / 15 / 45 deg |
| F03 | Tray displacement | Tray geom moved, part with it; planning model not updated | setup | 10 / 30 / 60 mm |
| F04 | Fixture misalignment | Vise base and both jaws moved; calibrations stale | setup | 2 / 6 / 15 mm |
| F05 | Push during grasp | Horizontal force on the free part, 0.1 s | grasp descent | 2 / 2.5 / 3 N |
| F06 | Slip in transport | Downward force on the held part, 0.5 s | transporting | 10 / 30 / 60 N |
| F07 | Reduced friction | Sliding friction of every part contact lowered | setup | 0.5 / 0.3 / 0.12 |
| F08 | Approach obstacle | Box on the machine bed under the entry path | setup | 4 / 6 / 8 cm half-size |
| F09 | Fixture debris | 20 mm flake under the seat | setup | 1 / 3 / 6 mm |
| F10 | Twist at insertion | Vertical torque on the held part, 0.2 s | insert descent | 0.1 / 0.4 / 1.5 N m |
| F11 | Weak clamp | Jaw actuator force limit lowered | setup | 85 / 50 / 15 % of 200 N |
| F12 | Push while clamping | Force along the jaws, 0.3 s | jaw closing | 1 / 2 / 150 N |
| F13 | Door obstruction | Block in the door's sliding path | setup | stops at 0.40 / 0.25 / 0.08 m |
| F14 | External disturbance | Horizontal force on the part (or hand), 0.2 s | transporting | 5 / 20 / 60 N |
| F15 | Machine not ready | Machine readiness signal raised | prepare_machine | 0.5 / 5 / 1000 s |
| F16 | Machining interruption | Machine hold signal during machining | machining + 1 s | 0.5 / 3 / 1000 s |

**Calibration.** F05, F08 and F12 were recalibrated on development seed 0
before the benchmark was declared. Their first levels did not grade: every
F05 and F12 force was past the sliding threshold, and no F08 obstacle
reached the path. Each change is documented in its commit with the
measurements.

## Physical integrity

- **Disturbances** are real external wrenches (`xfrc_applied`) of bounded
  duration, integrated by the solver.
- **Setup changes** are made before the first step: part poses, through
  `place_free_body`, refuse once time has advanced. Static props (obstacle,
  debris, door block) are parked below the floor in the workcell model and
  placed through `place_box`. Model overrides (geom position and size,
  friction, actuator force limits) are restored on finish, even after a
  crash.
- **MuJoCo collision bounds.** MuJoCo compiles a per-body collision
  hierarchy. Moving or resizing a geom refits it, without which contacts
  are silently missed (found and fixed in `a50089a`).
- **Machine faults** use the machine's own status signals (readiness,
  hold), which a real machine raises. They never touch the controller's
  state or its interlocks.
- **Nothing prohibited is used:** no teleporting during execution, no weld
  constraints, no overridden success flags, no fabricated contacts and no
  disabled interlocks. Parked props touch nothing. A nominal billet cycle
  was byte-identical to the pre-Phase 4 baseline after adding the props
  and after each machine change (checked at `f294e4c`, `f29bbbb`,
  `9445f79` and `e5969ef`).

## Information separation

- **Controller inputs.** The controller sees only its observations and its
  own measurements.
- **Injection side.** `EventDetector` reads simulator state to fire
  triggers; its output never reaches the controller.
- **Ground truth.** The injection records reach only the evaluator, after
  the episode.
- **World model.** The controller's planning model, fixture calibration and
  rated clamp force describe the workcell as designed. They are not updated
  when an injection changes the plant.
- **F11 leak fixed.** The machine's and the robot's clamp checks previously
  read the live jaw-actuator force limit, which would have revealed the
  injected degradation. They now use the rated force from the cell
  configuration (`f29bbbb`).
- **Tests.** `tests/test_failure_leakage.py` checks that no controller
  module imports the framework, that observations carry no labels, and
  that every setup-time injection leaves the controller's world model
  unchanged.

## Detection and evaluation

Symptoms come from two independent sources:

- **Controller reports:** step and stage failure messages and metrics.
- **Recorded observations:** each stage-end observation is checked against
  what a successful stage leaves behind.

`DetectionResult` merges both sources in time order. The evaluator then
gives each episode a verdict: tolerated, detected, missed or not
triggered. It also reports latency from activation to the first symptom,
false alarms (symptoms before activation), and safe termination (no
dropped part and no unintended contact).

## Usage

```sh
cnc-failures --list
cnc-failures --scenario F06 --severity high --part billet --seed 0
cnc-failures --scenario F14 --severity high --option target=hand
MUJOCO_GL=egl cnc-failures --scenario F13 --severity medium --record videos/failure_f13.mp4
cnc-failures --benchmark experiments/benchmark_failures.json --workers 4 --out results/failure_benchmark.json
```

For results, see [failure benchmark](FAILURE_BENCHMARK.md).

## Failure videos

These are real-time recordings of the billet on development seed 0,
rendered from the live simulation with OSMesa. `videos/` is git-ignored;
regenerate them with `MUJOCO_GL=osmesa cnc-failures --scenario ID
--severity LEVEL --seed 0 --record videos/failure_ID_LEVEL.mp4`.

| Video | What happens | Detected at |
| --- | --- | --- |
| `failure_F05_high.mp4` (5.9 s) | A 3 N push slides the part as the fingers descend | `acquire_workpiece` (tracking error, part pushed) |
| `failure_F06_high.mp4` (11.7 s) | A 60 N downward load makes the part slip in the grasp | `transport_to_machine` (in-hand slip) |
| `failure_F08_high.mp4` (35.5 s) | The held part meets the red box on the machine bed | `align_with_fixture` (unexpected contact) |
| `failure_F13_medium.mp4` (12.1 s) | The door stalls on a block at 0.25 m | `prepare_machine` (machine fault, door) |
| `failure_F15_medium.mp4` (10.1 s) | The machine reports low air pressure and refuses to load | `prepare_machine` (machine rejected) |

## Limitations

- **Observations** are exact simulator state, with no sensor noise or
  perception. Contacts are observable, so debris and obstacles are detected
  on touch rather than seen.
- **Benchmark scope:** billet only, three evaluation seeds per cell, one
  platform.
- **One injection per episode:** combined failures are not benchmarked.
- **Severity calibration** was done on development seed 0, and outcomes on
  evaluation seeds differ for F04 and F05 near their thresholds.
- **Detection latency** for setup-time scenarios includes the time until
  the robot meets the condition.
