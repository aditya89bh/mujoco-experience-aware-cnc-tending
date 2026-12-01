# Failure benchmark (Phase 4)

The pre-declared matrix (`experiments/benchmark_failures.json`, committed
in `bf9d120` before any evaluation episode) runs all 16 scenarios at all
three severities on the billet with evaluation seeds 201-203, never used
in development, plus 6 nominal controls with no injector (seeds 201-206).
No recovery is attempted. Every episode is recorded and scored by the
evaluator (`failures.evaluation`):

- **tolerated:** the injection activated and the cycle still succeeded.
- **detected:** the cycle stopped with a symptom at or after activation.
- **missed:** harm without detection.
- **not triggered:** the injection never activated.

```sh
cnc-failures --benchmark experiments/benchmark_failures.json --workers 4 --out results/failure_benchmark.json
```

## Run 1 (code at `262f2a1`)

Compact per-episode records: [`data/failure_benchmark_run1.json`](data/failure_benchmark_run1.json).

| Measure | Result | Pre-declared target |
| --- | --- | --- |
| Injections activated | 144/144 | every injection activates: **met** |
| Nominal controls | 6/6 succeeded | 6/6: **met** |
| Verdicts | 60 tolerated, 84 detected, 0 missed, 0 not triggered | no missed failures: **met** |
| Detection rate of harmful episodes | 84/84 | |
| False alarms (symptoms before activation) | 0 | none: **met** |
| Unsafe terminations (dropped part or unintended contact) | 0 | none: **met** |
| Detection latency, activation to first symptom | mean 16.8 s, 0.01-47.2 s | |
| Wall time per episode, 4 workers | mean 35 s, 1.8-74 s | |

Each severity cell holds 3 seeds. T = tolerated, D = detected, M = missed.

| ID | Scenario | Low | Medium | High | Where detected | First symptom | Mean latency |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F01 | Part position | 3 T / 0 D | 3 T / 0 D | 3 T / 0 D | - | - | - |
| F02 | Part orientation | 0 T / 3 D | 0 T / 3 D | 0 T / 3 D | acquire_workpiece | finger_separation_invalid, tracking_error | 6.20 s |
| F03 | Tray displacement | 3 T / 0 D | 3 T / 0 D | 3 T / 0 D | - | - | - |
| F04 | Vise misalignment | 1 T / 2 D | 0 T / 3 D | 0 T / 3 D | clamp, seat_workpiece | in_hand_slip, pose_error | 41.19 s |
| F05 | Push at grasp | 2 T / 1 D | 0 T / 3 D | 0 T / 3 D | acquire_workpiece | part_pushed, tracking_error | 0.54 s |
| F06 | Slip in transport | 3 T / 0 D | 0 T / 3 D | 0 T / 3 D | transport_to_machine | in_hand_slip | 0.19 s |
| F07 | Low friction | 3 T / 0 D | 3 T / 0 D | 3 T / 0 D | - | - | - |
| F08 | Approach obstacle | 3 T / 0 D | 3 T / 0 D | 0 T / 3 D | align_with_fixture | unexpected_contact | 34.90 s |
| F09 | Fixture debris | 0 T / 3 D | 0 T / 3 D | 0 T / 3 D | seat_workpiece | unexpected_contact | 39.84 s |
| F10 | Twist at insertion | 3 T / 0 D | 3 T / 0 D | 0 T / 3 D | seat_workpiece | orientation_error | 1.60 s |
| F11 | Weak clamp | 0 T / 3 D | 0 T / 3 D | 0 T / 3 D | clamp | clamp_force_low, vise_state | 45.00 s |
| F12 | Push while clamping | 3 T / 0 D | 0 T / 3 D | 0 T / 3 D | clamp | pose_error | 2.03 s |
| F13 | Door obstruction | 0 T / 3 D | 0 T / 3 D | 0 T / 3 D | prepare_machine | machine_fault | 12.00 s |
| F14 | External force | 3 T / 0 D | 3 T / 0 D | 0 T / 3 D | transport_to_machine | in_hand_slip | 0.02 s |
| F15 | Machine not ready | 3 T / 0 D | 0 T / 3 D | 0 T / 3 D | prepare_machine | machine_rejected | 2.00 s |
| F16 | Machining hold | 3 T / 0 D | 0 T / 3 D | 0 T / 3 D | machining | machine_fault | 2.00 s |

### Reading the results

- **Latency includes exposure time.** Setup-time scenarios (F01-F04,
  F07-F09, F11, F13) activate at t = 0. They are detected only when the
  robot reaches what they changed, for example the vise about 40 s into
  the cycle (F04, F09, F11). Event-triggered disturbances are detected
  within 0.02-2 s. A symptom's time is the end of the step that reported
  it, which can be later than the physical event inside that step.
- **Tolerated is not good or bad.** It means the unchanged nominal
  controller absorbed the condition. F01 and F03 are absorbed because
  part pose is observed exactly. F07 is absorbed at every level
  (friction 0.12 still holds the 20 N grasp). Some disturbances are
  absorbed only at low severity: F05, F06, F10, F12, F14, F15 and F16.
- **F02 always fails.** Even 5 deg of yaw breaks the fixed 30 deg tilted
  grasp. Every case is detected at the grasp (finger width).
- **Evaluation seeds differ from development seed 0.** F04 at 2 mm was
  tolerated on seed 0 but on 1 of 3 evaluation seeds. F05 at 2 N was
  tolerated on seed 0 and on 2 of 3. F04's 6 and 15 mm offsets failed at
  insertion on seed 0 and at insertion or clamping here.

### Defect found: spurious observation symptoms in tolerated episodes

Two tolerated episodes (F04 low and F07 low, both seed 202) carry
`support_missing` observation symptoms. These run from the end of `clamp`
to the end of `open_door`, although both cycles succeeded. After clamping,
the jaws carried the part by friction and its base contact force dropped
to zero. Phase 3 found the same effect and made the machine's seating
check geometric once clamped (`3753962`). The observation monitor added
in `48b0fbc` still required base contact in clamped stages.

The pre-declared false-alarm measure counts only symptoms *before*
activation, so it does not capture these. Under its definitions the
targets above are met. Still, 2 of 60 tolerated episodes contain a
spurious symptom, which a recovery policy could act on. The fix and a
labelled post-remediation rerun follow; Run 1 stays as reported.

## Run 2 (post-remediation, code at `1205954`)

This run uses the same pre-declared matrix after `1205954`. In clamped
stages, the fix accepts the part as supported when both jaws hold it.
Compact records: [`data/failure_benchmark_run2.json`](data/failure_benchmark_run2.json).

| Measure | Run 1 | Run 2 |
| --- | --- | --- |
| Injections activated | 144/144 | 144/144 |
| Nominal controls | 6/6 | 6/6 |
| Verdicts (tolerated / detected / missed) | 60 / 84 / 0 | 60 / 84 / 0 |
| False alarms before activation | 0 | 0 |
| Tolerated episodes carrying a symptom | 2 (not measured in Run 1, counted afterwards) | 0 |
| Unsafe terminations | 0 | 0 |
| Detection latency | mean 16.8 s, 0.01-47.2 s | identical |

**Simulation is unchanged.** All 150 episodes reproduced Run 1 exactly in
outcome, failed stage, reason, cycle time, verdict and detection latency.
The fix changes only detection, so the per-scenario table above holds for
both runs.

**Symptoms changed in four episodes:**

- **Two tolerated episodes** (F04 low and F07 low, seed 202) lost their
  spurious symptoms.
- **Two detected F04 episodes** (medium and high, seed 201) each lost one
  spurious `support_missing`. Each kept the correct first symptom: a pose
  error, the machine's seating fault after clamping.

**How to read Run 2.** It evaluates the same conditions after a fix
motivated by Run 1, so it is not an independent held-out test. Both runs
are reported.
