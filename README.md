# Experience-aware CNC tending in MuJoCo

Research foundation for Franka Panda CNC tending with persistent experience memory.
The current executable is a **simulated Franka Panda CNC tending cell** with
failure injection, a reactive recovery controller and two experience-memory
recovery controllers, evaluated in Phase 7. The cell contains the Menagerie Panda arm
and parallel gripper, a table, input and output trays, a CNC enclosure, sliding
door, vise with moving jaw, and one configurable free workpiece.

[![The simulated tending cell carrying a part into the CNC machine](docs/media/1-tending-cycle.jpg)](docs/media/1-tending-cycle.mp4)

*One recorded tending cycle; click for the video. More in
[Demo videos](#demo-videos).*

## Research goal

**Question:** Can persistent experience memory improve reliability, recovery,
and adaptation in robotic CNC machine tending under variable manufacturing
conditions? The planned comparison holds motion primitives and safety checks
constant across fixed, reactive, structured-memory, and hybrid-memory
controllers. Phase 7 answered it for this simulated cell: recovery is a
large benefit, and memory improves on its own fallback, but against tuned
conventional control memory gave **no clearly measurable advantage**
([Phase 7 results](docs/PHASE7_RESULTS.md)). Phase 8 changed the
conditions one at a time (measurement error, new parts, store size,
two failures, wear, a second cell) and found the same: no measurable
advantage and no extra unsafe outcome, in a small exploratory design
([Phase 8 findings](docs/PHASE8_FINDINGS.md)).

The long-term workflow is to identify and grasp stock, transport and seat it in
the fixture, clamp and verify it, simulate a machining cycle, unload the part,
and record the outcome. Cutting physics is outside the initial scope.

## Run

Use Python 3.11 or later. The tested environment pins MuJoCo 4.0.1 and selects
NumPy 2.4.6 on Python 3.11 or 2.5.5 on Python 3.12+. Python 3.11 and 3.14
run in CI.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/cnc-workcell --steps 500
.venv/bin/cnc-workcell --config experiments/cylinder.json --steps 500
.venv/bin/cnc-reachability --layouts --out results/reachability
.venv/bin/cnc-pick-place --part billet --seed 0
.venv/bin/cnc-tend --part billet --seed 0
.venv/bin/cnc-tend --benchmark experiments/benchmark_nominal.json --workers 4 --out results/benchmark_nominal.json
.venv/bin/cnc-pick-place --evaluate 20 --out results/pick_place.json
.venv/bin/cnc-failures --list
.venv/bin/cnc-failures --scenario F06 --severity high --part billet --seed 0
.venv/bin/cnc-failures --benchmark experiments/benchmark_failures.json --workers 4 --out results/failure_benchmark.json
.venv/bin/cnc-failures --scenario F02 --severity high --seed 0 --controller reactive
.venv/bin/cnc-failures --recovery-benchmark experiments/benchmark_recovery.json --workers 4 --out results/recovery_benchmark.jsonl
.venv/bin/cnc-failures --analyse results/recovery_benchmark.jsonl
.venv/bin/cnc-memory --populate experiments/memory_population.json --workers 4 --out results/memory/population-1.jsonl --store results/memory/population-1.sqlite
.venv/bin/cnc-memory --inspect results/memory/population-1.sqlite
.venv/bin/cnc-memory --snapshot results/memory/population-1.sqlite results/memory/population-1-frozen.sqlite
.venv/bin/cnc-failures --scenario F08 --severity high --controller structured-memory --memory-store results/memory/population-1-frozen.sqlite
MUJOCO_GL=egl .venv/bin/cnc-pick-place --part billet --record videos/pick_place_billet.mp4
MUJOCO_GL=egl .venv/bin/cnc-tend --part billet --seed 0 --record videos/showcase/tending_cycle.mp4 --showcase
.venv/bin/python -m pytest
.venv/bin/ruff check .
.venv/bin/mypy src
```

The CLI prints JSON with simulation time, model counts, seed, engine version, and
workpiece position. Three example configurations are in `experiments/`.
`cnc-workcell` only steps the scene; `cnc-tend` runs the full tending
cycle and `cnc-failures` injects failures, optionally with recovery. The
automated suite covers the physics and model, manipulation, the tending cycle,
every failure scenario, recovery safety and the benchmark tooling.

### Showcase rendering

`--showcase` (on `cnc-tend` and `cnc-failures`, with `--record`) renders an
original model in the style of a compact vertical machining centre (VMC):
- a pedestal with a stainless band;
- a glazed sliding door with handle and safety labels, behind a fixed
  glass section;
- the spindle head and vise inside;
- a cable carrier and motor housing on the roof;
- a control cabinet with screen, keypad and emergency stop, under a stack
  light;
- a workshop setting, filmed in 1280x720.

The dress is visual only (`environment/showcase.py`). It adds no contact,
collision geometry or mass. `tests/test_showcase.py` checks two things:
- a recovery episode is bit-identical with and without the dress;
- the arm and the carried part never pass through it.

Experiments never use it.

## Design

Read [technical architecture](docs/ARCHITECTURE.md) and
[implementation plan](docs/PLAN.md). The initial
[environment audit](docs/ENVIRONMENT.md) records the validated host and checks.
The architecture separates MuJoCo plant state, robot-visible observations, task
control, safety validation, experience translation, and ground-truth evaluation.
The scene builder composes the unchanged Panda model and its required meshes
with `src/cnc_tending/models/workcell.xml` in memory. Workpieces, fixture offset,
robot base, timestep, solver, and seeded spawn variation are configurable.
[Asset provenance](docs/THIRD_PARTY_ASSETS.md) and
[physics validation](docs/PHYSICS.md) record sources and limitations.

The repository intentionally does not copy the external experience-memory
package. An adapter and its integration tests are planned for Phase 6.
[Recovery](docs/RECOVERY.md) describes the reactive recovery architecture.

## Roadmap

1. Foundation and headless workcell prototype (complete).
2. Pinned Franka Panda model and configurable workcell (complete).
3. Nominal tending cycle and motion primitives (complete).
4. Systematic failure injection, detection and evaluation (complete).
5. Safety architecture and reactive failure recovery: the frozen non-memory
   baseline (complete).
6. Experience-memory port, upstream adapter, and structured and hybrid
   memory policies (complete).
   - 6B. Experience quality, action diversity and retrieval calibration
     (complete; see the Phase 7 readiness verdict in the
     [Phase 6B log](docs/PHASE6B_LOG.md)).
   - 6C. Memory for choosing how to grip, carry and insert, tested
     against conventional and tuned engineering baselines (complete; see
     the [Phase 6C log](docs/PHASE6C_LOG.md)).
7. Five-controller paired evaluation (complete; see the
   [Phase 7 results](docs/PHASE7_RESULTS.md), [tables](docs/PHASE7_TABLES.md)
   and [log](docs/PHASE7_LOG.md)).
8. Generalization studies and memory ablations (complete, reduced to a
   minimal exploratory design; see the
   [Phase 8 findings](docs/PHASE8_FINDINGS.md),
   [results](docs/PHASE8_RESULTS.md), [protocols](docs/PHASE8_PROTOCOLS.md)
   and [log](docs/PHASE8_LOG.md)).
9. Research release and video presentation (demo clips complete; see
   the [demo videos](docs/PHASE9_VIDEOS.md) and
   [Phase 9 readiness](docs/PHASE9_READINESS.md)).
10. ROS 2 bridge: the cell driven and watched from ROS 2 Jazzy
    (complete; see the [ROS 2 bridge](docs/ROS2.md),
    [release notes](docs/PHASE10_RELEASE.md) and
    [plan](docs/PHASE10_PLAN.md)).

See the [phase plan](docs/PLAN.md) for dependencies and acceptance gates.

## Status

Phase 2 supplies model compilation, actuator and joint-limit tests, gripper
opening/closing, three workpiece geometries, contact-based vise state, seeded
reset, and basic physics sensitivity checks. Its single sampled "fixture pose"
was a horizontal hand position without a held part; Phase 3.1 shows it does not
establish vise reachability.

Phase 3.0 replaced the ~1 N vise and ~1.75 N gripper with validated
force-limited servos, enabled elliptic friction cones with the noslip solver,
fixed vise contact classification, added a `tcp` site, and made reset
configuration-consistent (see [physics validation](docs/PHYSICS.md)).

Phase 3.1 adds TCP forward kinematics (matching Franka's DH model to 1 µm),
damped least-squares IK, a collision and clearance checker with held-part
support, path validation, and a reachability study (`cnc-reachability`). In the
Phase 2 layout the machine roof blocked the wrist at the vise.

Phase 3.2 raised the roof 200 mm and moved the vise 100 mm toward the door;
all three parts now have validated vise load and unload paths
([reachability report](docs/REACHABILITY.md)). Phase 3.3 adds limited
minimum-jerk trajectories and actuator-driven execution with tracking, contact
and timeout monitoring. Phases 3.4–3.5 add physically verified grasp and
release primitives and an autonomous input-to-output-tray pick-and-place:
60/60 nominal episodes succeeded, with placement error ≤ 0.84 mm and a cycle
of about 21 s ([manipulation](docs/MANIPULATION.md)). Part pose comes from
exact simulator state, not perception.

Phases 3.6–3.10 complete autonomous CNC tending.

- **Machine controller:** physically verified interlocks.
- **Cycle:** the Franka loads the part into the vise, the machine clamps it,
  the robot withdraws, the door closes, simulated machining runs, the door
  opens, the robot regrasps, the vise unclamps, and the part is placed on the
  output tray.
- **Pre-registered benchmark:** 54/60 on the first run. All failures were
  traced to one interlock defect; after the fix it is 60/60, with a cycle of
  about 123 s ([CNC tending](docs/CNC_TENDING.md)).
- **Machining** is a timer, with no cutting physics.

Phase 4 adds a failure injection framework (`cnc_tending.failures`).

- **Scenarios:** 16 physically grounded failure scenarios at three
  calibrated severities, injected into the unchanged cycle through its
  existing hooks.
- **Record keeping:** ground truth is kept apart from what the controller
  can observe, and an evaluator scores each episode.
- **Benchmark:** a pre-declared matrix of 144 injected episodes and 6
  nominal controls. In Run 1 every injection activated. 60 episodes were
  tolerated, 84 detected and none missed, with no false alarms and no
  unsafe termination. Run 1 also exposed a spurious-symptom defect in 2
  tolerated episodes. After the fix, Run 2 reproduced every outcome
  exactly with no spurious symptoms (see
  [failure injection](docs/FAILURE_INJECTION.md) and
  [failure benchmark](docs/FAILURE_BENCHMARK.md)).

Phase 5 adds reactive failure recovery (`cnc_tending.recovery`).

- **Controller:** classifies the failure from observations only, then
  proposes bounded physical recovery actions (grasp retry, stabilise and
  regrasp, raised re-entry, reseat, clamp and door retries, waiting,
  machining resume).
- **Safety:** every action passes an independent safety gate, budgets and
  repetition limits. The controller escalates to a verified safe stop with
  a recorded reason, and every episode ends with a measured terminal
  verdict.
- **Benchmark:** a pre-declared paired benchmark of 600 episodes. In the
  post-remediation run, the reactive controller completes manufacturing in
  92/144 historical and 80/144 fresh-seed episodes, against 60 and 62 for
  the fixed controller. It never loses a pair the fixed controller wins
  (exact McNemar p < 1e-5) and does not increase unsafe terminations
  (7 vs 7, 8 vs 10).
- **Run 1:** recorded before one carry fix; it gave 89 and 79 and is
  preserved.
- **Baseline:** the controller is frozen as baseline `reactive-v1` for the
  memory phases.

See [recovery](docs/RECOVERY.md), the
[recovery benchmark](docs/RECOVERY_BENCHMARK.md) and the
[Phase 5 log](docs/PHASE5_LOG.md).

Phase 6 adds persistent experience memory (`cnc_tending.memory`).

- **Memory package:** built on
  [robot-experience-memory](https://github.com/aditya89bh/robot-experience-memory)
  0.2.0, pinned to its tag commit. The package provides storage and tag
  similarity; this repository adds the CNC experience schema, physical
  features, retrieval, policies, safety integration and experiments.
- **Recording:** every recovery attempt can be recorded, together with
  the state before and after it, its verified outcome and its
  provenance. Recording does not change what the robot does.
- **Two controllers:**
  - `structured-memory` uses physical similarity, hard compatibility
    rules, outcome-aware ranking, negative evidence and explicit
    abstention.
  - `hybrid-memory` adds lexical and tag similarity behind a physical
    floor.
  - Both only reorder the reactive controller's proposals. They share
    its action space, safety supervisor, budgets and success criteria,
    and fall back to it whenever evidence is insufficient.
- **Data partitions:** seeds are split into development, population,
  validation and a reserved Phase 7 evaluation range.
- **Population corpus:** 288 episodes, 363 experiences.
- **Validation experiment:** a predeclared 170-episode engineering
  experiment.
  - Memory abstained in 93-95 % of decisions.
  - It changed one decision in 40 paired conditions, ending a hopeless
    grasp retry one attempt sooner.
  - Completions and unsafe stops matched the reactive controller.
  - This is a preliminary, mostly null result, explained by a thin
    corpus and strict cross-seed similarity. It is not a comparison.

See [memory](docs/MEMORY.md), [memory experiments](docs/MEMORY_EXPERIMENTS.md),
[shared capabilities](docs/SHARED_CAPABILITIES.md) and the
[Phase 6 log](docs/PHASE6_LOG.md).

Phase 6B gives memory a fair chance to improve recovery. It changes
no Phase 6 result, controller, store or partition; everything revised is
versioned separately (`memory/v2`, `recovery/v2`, both frozen by tests).

- **Data:** paired alternative-action exploration on new seed
  partitions produced store `population-2` (143 independent
  configurations, up from 80; every situation now has at least two
  independent configurations for some action, and 9 situations, up from
  4, have two or more actions each seen in two or more configurations). See [Phase 6B data](docs/PHASE6B_DATA.md).
- **Retrieval:** stage-relevant, relative and symmetry-aware similarity
  with scales and thresholds selected on a tuning split and scored once
  on a held-out split (Brier 0.062 for the v1-style retrieval, 0.038
  selected). See [calibration](docs/PHASE6B_CALIBRATION.md).
- **Shared engineering:** two capability gaps found while analysing
  memory failures were repaired for every v2 controller (extraction
  re-planning for F08, a grasp-retry check for irregular parts) and
  frozen as `reactive-v2`. See [engineering](docs/PHASE6B_ENGINEERING.md).
- **Pilot:** 160 pre-declared paired episodes (20 configurations, 8
  arms). Completion rose from 8/20 (`reactive-v1`) to 14/20
  (`reactive-v2`), helping 6 configurations and harming none. Memory
  improved no outcome: v1 memory changed nothing, v2 memory harmed 1-2
  episodes by escalating on stale evidence. After a labelled remediation
  `structured-memory-v2r` matches `reactive-v2` on all 20 and
  `hybrid-memory-v2r` keeps one harm. An oracle analysis of the
  calibration branches explains why: at the genuine choices, the
  reactive order was never worse than any alternative. See the
  [pilot](docs/PHASE6B_PILOT.md).

Every Phase 6B run and analysis can be reproduced with `cnc-phase6b`
(see the [Phase 6B log](docs/PHASE6B_LOG.md#reproduction)).

Phase 6C asks whether memory helps choose *how* to act, not only how to
recover. Grip, carry and insertion each gained alternative physical
options (grip offsets, tilt and yaw-aligned grasps; carry speeds and
accelerations; approach directions, descent angles, waypoints and staged
insertion). Every option is generated and validated by the same strategy
cell for every controller. Results are versioned separately (`strategy`,
`memory/v3`; reactive-v3 frozen by test).

- **Headroom:** paired comparisons (384 development episodes) found the
  conventional pick not among the best options in 3, 7 and 7 of 12
  configurations for grip, carry and insertion, mostly on time. See
  [headroom](docs/PHASE6C_HEADROOM.md),
  [grip](docs/PHASE6C_GRIP.md), [transport](docs/PHASE6C_TRANSPORT.md)
  and [insertion](docs/PHASE6C_INSERTION.md).
- **Engineering:** conventional rules from current measurements make
  cycles about 16 s faster than the fixed cycle. A fixed always-staged
  insertion rule, taken from the development data (`tuned-v3`), also
  removes most re-seating. See [engineering](docs/PHASE6C_ENGINEERING.md).
- **Pilot:** 150 pre-declared episodes (30 fresh configurations, 5
  controllers), with memory read from a 450-experience population store.
  - Against its own fallback (reactive-v3), memory's 26 changed decisions
    improved 15 outcomes, only reduced retries in 9 and worsened none.
  - Against `tuned-v3`, hybrid memory was better in 2 of 30
    configurations (15-16 s, a carry choice no fixed rule makes) and
    structured memory was worse in 9 (time or retries).
  - Completion was 19 / 30 for the tuned and both memory controllers and
    18 / 30 for reactive-v3. No episode was unsafe.

  See the [pilot](docs/PHASE6C_PILOT.md).

Every Phase 6C run and analysis can be reproduced with `cnc-phase6c`
(see the [Phase 6C log](docs/PHASE6C_LOG.md#reproduction)).

Phase 7 compared five frozen controllers on 300 fresh configurations
(156 of normal variation, 144 of injected failures; 1,500 episodes),
under a protocol fixed before any result was read
([protocol](docs/PHASE7_PROTOCOL.md)). The controllers were `fixed`,
`tuned-v3`, `memory-disabled-v3`, `memory-structured-v3` and
`memory-hybrid-v3`, and the store was read-only.

- **Recovery:** every recovery-enabled controller completed 59-62 % of
  configurations against 27 % for `fixed`, with 27-29 % less time per
  completed part and no extra unsafe outcome.
- **Memory against its fallback:** `memory-hybrid-v3` was better than
  `memory-disabled-v3` on 87 configurations and worse on 4, almost
  entirely by choosing staged insertion. Hybrid retrieval beat structured
  retrieval (42 better, 2 worse).
- **Memory against tuned control (primary):** better on 9, the same on
  271 and worse on 20 (sign test p = 0.061). Completion and time were
  practically equivalent, and recovery attempts were a detectable but
  small loss (262 against 235). Safety was unchanged (7 against 7 unsafe
  episodes, every one a drop caused by the injected failure). By the
  protocol's rule, memory is not justified over the tuned controller,
  whose single fixed rule (always insert in stages) achieves what memory
  learned.

These results hold for one deterministic simulated cell with exact-state
observation; see the [limitations](docs/PHASE7_RESULTS.md#5-limitations).
Every Phase 7 run and analysis can be reproduced with `cnc-phase7` (see
[reproduction](docs/PHASE7_REPRODUCE.md)); the raw records are committed
with checksums.

Phase 8 tested the frozen controllers under changed conditions, one at a
time, in a minimal design declared before any final run (408 evaluation
episodes, 8-15 units per comparison, so every result is exploratory):
imperfect measurements, five unfamiliar part designs, a 2.5-times larger
and a more diverse store, two failures in one cycle, gripper and
equipment wear over 8 cycles (with memory updated from the job's own
cycles), and a second workcell.

- **No comparison was significant.** Hybrid memory against tuned control
  differed on 10 of 71 units (8 better, 2 worse).
- **Safety:** 4 unsafe episodes for each of memory and tuned control; the
  dropped-workpiece rule and the recovery budget held throughout.
- **The fixed insertion rule reversed:** under fixture drift and in the
  second cell, always-staged insertion failed to seat the part in 4
  units where memory, keeping its default for lack of evidence,
  completed. Memory's misplaced evidence preceded 3 failures.
- **Not supported** by the pre-declared criteria: compensation for
  measurement error, generalisation to new designs, better handling of
  interacting failures, adaptation to wear, transfer to the second cell.

See the [findings](docs/PHASE8_FINDINGS.md) and
[reproduction](docs/PHASE8_REPRODUCE.md) (`cnc-phase8`).

## Demo videos

Four short clips of recorded Phase 8 episodes, re-run and filmed
([how they were chosen and what they show](docs/PHASE9_VIDEOS.md)).
Click a picture to open its video.

| | |
|---|---|
| [![One tending cycle](docs/media/1-tending-cycle.jpg)](docs/media/1-tending-cycle.mp4) | [![A failed grasp and recovery](docs/media/2-failure-and-recovery.jpg)](docs/media/2-failure-and-recovery.mp4) |
| **1. One tending cycle**: pick, load, clamp, machine, unload | **2. A failed grasp, then recovery**: the first grasp leaves the part on the tray; it is grasped again and loaded |
| [![Worn equipment: tuned control vs hybrid memory](docs/media/3-worn-equipment.jpg)](docs/media/3-worn-equipment.mp4) | [![Memory applied to an unseen part](docs/media/4-memory-mistake.jpg)](docs/media/4-memory-mistake.mp4) |
| **3. Worn equipment**: tuned control stops, hybrid memory completes | **4. Memory's risk**: on an unseen taller billet, memory's choice ends in a safe stop |

## ROS 2

The cell can be driven from ROS 2 Jazzy without changing the research
code ([ROS 2 bridge](docs/ROS2.md)): a `/tend_cycle` action tends one
part (by recorded episode, or by part, seed and controller) with stage
feedback; `/clock`, `/joint_states`, `/tf`, machine state, stage events
and RViz scene markers are published in simulated time; and a
`/select_strategy` service asks the experience memory for its choice and
reasons. Tests check that an episode run through ROS reproduces the same
episode.

```bash
ros2 launch cnc_tending_ros cell.launch.py repo:=$PWD
```

```bash
ros2 run cnc_tending_ros tend_client --part cylinder --seed 7 --controller memory-hybrid-v3
```

## License

Repository-authored code and primitive scene: [MIT](LICENSE). The bundled
Menagerie Panda model and meshes retain their [Apache-2.0 license](src/cnc_tending/models/franka/LICENSE)
and [upstream attribution](docs/THIRD_PARTY_ASSETS.md).

