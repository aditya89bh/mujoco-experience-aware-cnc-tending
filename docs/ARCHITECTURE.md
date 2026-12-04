# Technical architecture

## Current system overview

```mermaid
flowchart LR
  C[Configuration and reserved seed] --> P[MuJoCo plant]
  P --> O[Controller-visible observations]
  O --> T[Tending and recovery state machines]
  T --> S[Conventional or memory selector]
  M[Read-only compatible evidence] --> S
  S --> V[Eligibility, budgets and collision validation]
  V --> A[Shared actuator-driven primitives]
  A --> P
  P --> E[Ground-truth evaluator]
  E --> R[Episode records and paired analysis]
  B[ROS2 action and observer bridge] --> T
  P --> B
```

Execution code is frozen for the research comparisons. ROS2 wrappers, analysis
and release documentation evolve separately. The bridge temporarily wraps
runner functions and supports one execution per process. Memory selects offered
parameters; it cannot override physical verification or safety guards.

Current evidence: [research report](RESEARCH_REPORT.md),
[result inventory](release/RESULTS.md), [audit](release/AUDIT.md).
The source map is environment/robot/manipulation/machine/tending for nominal
execution, failures for injection and evaluation, recovery for bounded actions,
strategy and memory/v3 for selection, evaluation and phase8 for experiments.
The versioned memory/v2 and recovery/v2 packages retain prior research behavior.

## Research contract

The independent variable is controller memory policy. Fixed, reactive,
structured-memory, and hybrid-memory controllers must share the same plant,
observation model, motion primitives, recovery action vocabulary, and safety
gate. Only information retrieval and action selection may differ. Training
episodes must be disjoint from evaluation episodes and results must carry seed,
scene configuration, controller version, and memory corpus identifier.

## Components and boundaries

```text
Experiment configuration + seed
        -> MuJoCo scene / plant -> sensor and state estimator -> task state machine
                 |                            |                       |
                 | ground truth               | robot observations    v
                 v                            v                 controller policy
           evaluator only                 experience adapter          |
                                                                     v
                                                      safety gate -> motion primitives
                                                                     |
                                                                     v
                                                              execution verifier
```

## Historical foundation (Phase 2 and Phase 3.0)

The following subsection records that phase, not the current implementation.

`environment.configuration` defines validated immutable workpiece, fixture,
gripper, solver, and workcell settings. `environment.io` loads explicit JSON examples;
unknown keys are rejected. `environment.builder` composes the unchanged Panda
MJCF with the primitive workcell in memory and remaps asset paths to bundled
mesh bytes, adds the `tcp` site and the force-limited vise and gripper servos,
and embeds the configuration in the model (`model_config`). `environment.reset`
restores a named arm home pose, open fingers,
zero velocity, and seed-derived workpiece position, and rejects a configuration
that differs from the compiled one in anything but seed or spawn jitter. The CLI runs this model
headlessly and reports scene metadata. `robot.franka` reports joint states;
`fixtures.vise` provides bounded jaw commands, measured fixture contact forces,
the `OPEN`/`MOVING`/`CLAMPED`/`CLOSED_EMPTY` state, and interlock predicates. There is no task controller.

See [coordinate frames](FRAMES.md). The workcell frame is world XYZ in metres,
with Z up. The table top is at
Z=0.41 m. Default Panda link0 is at (-0.25, -0.42, 0.41) m; the fixture centre
is near (0.30, 0.06, 0.51) m; the input tray is near (-0.48, -0.18, 0.44) m.
Door actuation is positional. The jaw is a force-limited servo; `CLAMPED`
requires a measured normal force of at least half the configured clamp force
at both jaws; it is a simulation observation, not a certified
workholding guarantee. `can_load` and `can_machine` are predicates for future
machine logic, not an operational state machine.

- **Plant:** MuJoCo owns bodies, joints, contacts, actuator dynamics, and the
  machine's simulated state. The Phase 2 scene builder varies part shape,
  friction, fixture pose, solver and timestep from validated configuration;
  timed disturbances remain future work.
- **Observation boundary:** a sensor/state-estimator layer converts MuJoCo data
  into measurements with declared noise and visibility. Controller inputs exclude
  injected failure IDs, ground-truth causes, and hidden object properties.
- **Task machine:** explicit stage enum, transition guards, entry/exit results,
  timestamps, and observations for each workflow stage. The implemented cycle
has 18 physical stages plus episode recording ([CNC tending](CNC_TENDING.md)). Machining is
  a state/timer transition; no cutting physics is asserted.
- **Motion and safety:** a common primitive interface for grasp, transport,
  insertion, and retract. Candidate actions pass joint, workspace, collision,
  fixture, and retry-limit checks before execution. Failed checks are logged.
- **Recovery:** detection/classification, proposal, safety validation, execute,
  verify, then escalate. Memory retrieval suggests actions but cannot invoke
  actuators directly or override guards.
- **Evaluation:** separate ground-truth event stream scores outcomes and failure
  causes. Reports include denominators, confidence intervals, per-scenario
  breakdowns, and paired seed comparisons. No performance claim precedes data.

## Original experience-memory integration plan

The proposal below is historical; the as-built sections describe deviations.

The existing [robot-experience-memory](https://github.com/aditya89bh/robot-experience-memory)
repository is MIT-licensed, Python 3.11+, version 0.2.0 in its project metadata,
and depends on Pydantic 2. It already supplies `StateSnapshot`, `ActionRecord`,
`OutcomeRecord`, `Metadata`, `ExperienceRecorder`, `InMemoryStore`, `JSONLStore`,
`SQLiteStore`, `RetrievalEngine`, `RetrievalQuery`, and `RecoveryEngine`. Thus this
project should not recreate stores, generic recording, retrieval ranking, or
suggestion logic.

Define a small local `ExperiencePort` protocol for `record(observed transition)`
and `retrieve(observed failure context)` so the simulator can run with a no-op or
in-memory test implementation. The production adapter converts named Panda joint
positions and *observed* pose/sensors into `StateSnapshot`; a task primitive and
parameters into `ActionRecord`; verified result/error/metrics into
`OutcomeRecord`; and robot/workcell IDs plus tags into `Metadata`. Keep geometry,
fixture settings, confidence, and recovery trace in documented metadata or
parameters only after checking the upstream model's serialization and query
semantics. Persist source episode IDs and schema version for traceability.

The upstream `RecoveryEngine` offers retry/fallback/escalation suggestions. The
local recovery subsystem still owns physical action definitions, safety, and
verification. Assess whether structured/hybrid retrieval is supported by the
upstream scoring API before implementing new similarity; reuse its
`RetrievalWeights` and scoring hooks where suitable. Pin a tested upstream commit
or release and add contract tests before enabling memory controllers.

### As built in Phase 6

The plan above was checked against the package itself
([assessment](MEMORY_PACKAGE_ASSESSMENT.md)):
- **Reused:** its models, append-only stores (SQLite by default) and tag
  similarity.
- **Not used:** its `RetrievalEngine` and `RecoveryEngine`. They compare
  only categorical fields, so physical similarity, compatibility,
  ranking and the policies are implemented in `cnc_tending.memory`.

The local port is `memory.contracts.MemoryPort`. The adapter is
`memory.adapter.ExternalMemoryAdapter`, and the package is pinned to its
`v0.2.0` commit. Memory policies implement the Phase 5 `RecoveryPolicy`
interface and only reorder the reactive proposals.

See [memory](MEMORY.md).

### Versioned revisions in Phase 6B

Phase 6B leaves the frozen v1 sources untouched and adds parallel,
separately frozen packages:

- `recovery.v2`: the shared v2 re-entry grid, extraction re-planning,
  the irregular-part grasp-retry check, `RecoveryCoordinatorV2` and
  `ReactivePolicyV2` (registered as `reactive-v2`). Frozen by
  `tests/test_recovery_v2_frozen.py`.
- `memory.v2`: provenance and partitions, exploration scheduling and
  budgets, independence accounting, features/2, representation/2,
  geometry/2, the calibration harness, aggregation/2, ranking/2,
  parameter recommendations, and `structured-memory-v2` /
  `hybrid-memory-v2` (with the v2r stale-evidence option). Frozen,
  together with the calibrated retrieval configuration, by
  `tests/test_memory_v2_frozen.py`.
- `analysis.population_v2`, `analysis.calibration_v2`,
  `analysis.pilot_v2` and the `cnc-phase6b` command run the declared
  Phase 6B experiments.

The v2 memory controllers sit on `reactive-v2`, not `reactive-v1`, so
memory is always compared with a reactive controller that has the same
capabilities.

## Package layout evolution

Keep code under `src/cnc_tending/` for import and wheel consistency. Add focused
subpackages as functionality arrives: `environment`, `robot`, `manipulation`,
`machine`, `failures`, `controllers`, `recovery`, `experience`, and `evaluation`.
Current `robot` modules: `franka` (joint and TCP constants), `kinematics`
(TCP FK and Jacobian), `ik` (damped least squares), `collision` (clearance
checker on a private model copy) and `paths` (Cartesian and joint path
validation). `analysis.reachability` is an offline study that controllers do
not import.
Do not create empty modules solely to mirror the long-term directory diagram.
Put experiments in versioned config files and generated results outside source.

## Reproducibility and acceptance

Use explicit config schema and a single seed sequence for scene sampling,
sensor noise, and disturbances; record derived seeds. Each controller receives
the same scenario sequence and initial conditions. Verify deterministic resets
on pinned MuJoCo/platform versions before claiming repeatability across hosts.
Commit experiment manifests and analysis scripts, not fabricated results.

