# Phased implementation plan

Each row is a separately reviewable milestone group; split into coherent commits
when implemented. Dependencies are gates, not estimates of performance.

| Phase | Deliverable and acceptance gate | Depends on |
| --- | --- | --- |
| 1. Foundation | Environment audit, architecture, asset/license review, package/tooling, headless compile/step test | None |
| 2. Workcell | Pinned Panda asset, enclosure/door/fixture, configurable trays/parts, contact and reset tests | 1 |
| 3. Tending | Shared motion primitives, stage state machine, observations, verified 13-stage nominal cycle | 2 |
| 4. Failures | Scenario registry with unique IDs, triggers, symptoms, hidden causes, severity, allowed recovery, verification; seeded injection tests | 3 |
| 5. Safety/recovery | Safety gate and physical recovery primitives; failure-to-escalation tests, attempt limits | 3, 4 |
| 6. Memory | Simulator-independent port, upstream adapter, recording/retrieval contract tests, structured/hybrid policies | 3, 5 |
| 7. Evaluation | Four-controller paired benchmark, machine-readable results, metrics and uncertainty estimates | 4, 5, 6 |
| 8. Generalization | Held-out geometries/poses/friction and memory ablations; preregistered comparisons | 7 |
| 9. Release | Documentation, visualizations, CI matrix, reproducible release manifests and publication assets | 1–8 |

## Near-term task dependencies

1. Pin MuJoCo and Menagerie versions; vendor the model with its license.
2. Compile Panda into workcell, validate reach, joint limits, actuator names,
   gripper geometry, and collision exclusions.
3. Define config and observation schemas before adding randomized conditions.
4. Create nominal task state machine and physical verification signals.
5. Add failure scenarios only once the relevant stage can be executed and
   observed, then add recovery and memory comparison.

Status: phases 1-8 are complete. Phase 3 delivered an 18-stage nominal cycle
(the 13 stages planned above were split further; see [CNC tending](CNC_TENDING.md)).
Phase 5 froze the reactive controller as baseline `reactive-v1`
([recovery](RECOVERY.md)). Phase 6 added experience memory and the
structured- and hybrid-memory controllers ([memory](MEMORY.md)). Phase 7
evaluated five frozen controllers on 300 configurations
([results](PHASE7_RESULTS.md)): memory gave no clearly measurable
advantage over tuned conventional control. Phase 8 tested the frozen
controllers under changed conditions in a reduced, exploratory design
([findings](PHASE8_FINDINGS.md)): no measurable advantage and no extra
unsafe outcome. Phase 9 (release and video presentation) is next
([readiness](PHASE9_READINESS.md)). See
[physics validation](PHYSICS.md) for the physics evidence and limits.

## Risks and decisions to resolve

- **Panda reach and CNC layout:** confirm workspace geometry with inverse
  kinematics and collision tests; current primitive scene has no arm.
- **Contact validity:** gripper friction, jaw clamping, and insertion can be
  numerically sensitive; calibrate and report sensitivity to timestep/solver.
- **Door/jaw control:** decide whether modeled actuators or discrete machine
  state own these motions, and define interlocks before nominal operations.
- **Observation realism:** choose cameras, joint/contact sensing, and noise
  assumptions; do not feed controller ground-truth failure labels.
- **Memory compatibility:** verify exact upstream 0.2.0 method signatures,
  serialization of manufacturing context, ranking extensibility, and stable
  dependency pin before writing the adapter.
- **Evaluation validity:** prevent episode leakage across memory corpus and test
  set, use paired scenario seeds, and specify statistical tests in advance.
- **Operational safety:** simulation safety checks are research software and do
  not certify a physical machine or robot.

