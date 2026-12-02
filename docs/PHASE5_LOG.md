# Phase 5 development log

Phase 5 builds a reactive, observation-driven recovery controller in a
50-item commit map (milestones A-J), one commit per item. All 50 items
are complete. Two extra commits are marked "extra": a progress log and
one fix found by the benchmark. Every commit ran targeted tests, ruff
and mypy. The full suite ran at the pushed integration gates and at
release.

| # | Commit | Change |
| --- | --- | --- |
| **A** | | **Recovery architecture and contracts** |
| 1 | `30e80c8` | recovery action taxonomy |
| 2 | `88d60e7` | recovery context schema |
| 3 | `ed7c074` | recovery action result model |
| 4 | `1f566e3` | recovery policy interface |
| 5 | `55fde1d` | recovery lifecycle and ground-truth boundary |
| **B** | | **Safety gates and eligibility** |
| 6 | `1875f76` | physical recovery safety context |
| 7 | `2087424` | recovery action eligibility |
| 8 | `b71a6a7` | safe retreat primitive |
| 9 | `98651b1` | verified safe hold and stop |
| 10 | `4976710` | adversarial recovery safety tests |
| **C** | | **Grasp and acquisition recovery** |
| 11 | `a13ea91` | workpiece reobservation |
| 12 | `066196b` | orientation-aware grasp recalculation |
| 13 | `d21967b` | validated alternative grasp candidates |
| 14 | `eaf7784` | missed-grasp recovery |
| 15 | `fea5878` | grasp retry verification |
| 16 | `371e915` | acquisition recovery under F01, F02, F03 and F05 |
| **D** | | **Transport and slip recovery** |
| 17 | `c2db329` | structured slip assessment |
| 18 | `4599da7` | controlled stabilisation after slip |
| 19 | `7c05cdf` | physical regrasp recovery |
| 20 | `2908139` | transport replanning from the current state |
| 21 | `3d379c4` | transport recovery under F06, F07 and F14 |
| **E** | | **Fixture and seating recovery** |
| 22 | `c4760a7` | fixture reobservation and recalibration |
| 23 | `61b0ea5` | obstructed approach recovery by raised re-entry |
| 24 | `76e831b` | incomplete seating recovery by physical reseating |
| 25 | `47f9811` | symmetry-aware seat orientation before (re)seating |
| 26 | `9dddcef` | recover a part displaced during clamping |
| 27 | `22053e7` | fixture recovery regression under F04, F08, F09, F10, F12 |
| **F** | | **Machine and door recovery** |
| 28 | `7cfc5f4` | clamp performance assessment from measured jaw force |
| 29 | `197364e` | safe bounded clamp retry |
| 30 | `ab230c6` | door obstruction recovery with bounded retry |
| 31 | `84bd6fb` | machine readiness recovery by bounded waiting |
| 32 | `6677e0c` | interrupted machining assessment and valid restart |
| **G** | | **Reactive recovery policy** |
| 33 | `16dc901` | observation-based recovery classification |
| 34 | `d04bfad` | recovery candidate generation |
| 35 | `280fb21` | deterministic reactive recovery policy |
| 36 | `470769d` | recovery execution coordinator |
| 37 | `2a6c448` | task resumption from verified checkpoints |
| **H** | | **Budgets and escalation** |
| 38 | `5903a45` | explicit recovery budget model |
| 39 | `de97c5d` | repeated-failure detection within an episode |
| 40 | `f5bb10e` | explicit escalation policy with recorded reasons |
| 41 | `8360619` | verified episode termination for every outcome |
| extra | `4f0e103` | progress log through milestone H |
| **I** | | **Comparative evaluation** |
| 42 | `4021149` | selectable fixed and reactive controllers |
| 43 | `eabc87d` | corrected evaluation metrics for recovery |
| 44 | `763b2f4` | pre-declared paired recovery benchmark matrix |
| 45 | `79d89d1` | checkpointed paired benchmark runner |
| 46 | `eaf15c3` | recovery effectiveness analysis with uncertainty |
| 47 | `f73f641` | benchmark execution: Run 1 results (600 episodes) |
| **J** | | **Tooling, documentation and release** |
| 48 | `710065b` | recovery CLI with controller selection and timelines |
| extra | `db95ea9` | fix: turn the wrist for the carry while rising clear of the tray (defect found while Run 1 was running) |
| 49 | `991e842` | recovery documentation, post-remediation Run 2, demonstrations |
| 50 | release commit | README and roadmap, this log, Phase 4 log correction, frozen baseline `reactive-v1`, regression and packaging validation |

Item 48 was committed before item 47 because the benchmark took hours
to run; the CLI work proceeded meanwhile against the frozen Run 1 code
export.

## Results so far (development seed 0, billet)

| Scenario | Recovery |
| --- | --- |
| F01 part offset | absorbed nominally |
| F02 part yaw | 5, 15 and 45 deg recovered by a grasp turned to the observed yaw (all failed in Phase 4); 15 deg completes the full cycle |
| F03 tray offset | 60 mm unrecoverable (out of reach) |
| F04 vise offset | 6 and 15 mm recovered (vise measured, part reseated) |
| F05 push at grasp | 2.5 and 3 N recovered |
| F06 transport load | 30 and 60 N: part falls onto the tray, regrasped and carried |
| F08 obstacle | 8 cm recovered by raised re-entry |
| F09 debris | unrecoverable (recovery does not remove it) |
| F10 twist | 1.5 N m recovered by reseating (second attempt) |
| F11 weak clamp | persistent: one clamp retry, then escalation |
| F12 clamping push | 2 N recovered (grasp, machine release, reseat); 150 N unrecoverable |
| F13 door block | persistent: one door retry, then escalation |
| F14 force on part | 60 N throws the part off any support: escalation |
| F15 not ready | 5 s recovered by bounded waiting; persistent faults escalate |
| F16 machining hold | 3 s resumed for the missing machining time only; persistent hold escalates |

These are development results that informed the design. The evaluation
in milestone I uses separate, pre-declared seeds. Two of these
development claims did not hold over the full episode:
- **F06:** the regrasped part completes the cycle, but the drop still
  makes the episode unsafe.
- **F08:** the obstacle also blocks extraction.
Both are explained under Benchmark results.

## Benchmark results

[Recovery benchmark](RECOVERY_BENCHMARK.md): 600 paired episodes per run.
Each set has 144 injected episodes and 6 controls per controller.

| | Fixed | Reactive Run 1 (`79d89d1`) | Reactive Run 2 (`db95ea9`) |
| --- | --- | --- | --- |
| Historical set completed | 60/144 | 89/144 | 92/144 |
| Fresh seeds completed | 62/144 | 79/144 | 80/144 |
| Unsafe terminations (A / B) | 7 / 10 | 7 / 8 | 7 / 8 |
| False alarms | 0 | 0 | 0 |

- **Paired outcomes:** no pair was completed by the fixed controller and
  lost by the reactive one. In Run 2 the exact McNemar test gives
  p = 4.7e-10 (A) and p = 7.6e-6 (B).
- **Run 1 to Run 2:** exactly the four F02-high billet episodes changed,
  from safe stop to completed.
- **Fixed-controller records** were reused in Run 2 after 8 sampled
  episodes reproduced identically.


## Findings and corrections

- **Grasp width checks** (close-and-verify and the verify-grasp stage)
  projected world-aligned extents, which is wrong for a turned grasp.
  They now project the part's own dimensions on the closing direction;
  the nominal cycle is unchanged.
- **Retreat** needed a straight lift before a joint route near a part,
  and a separating lift when the held part touches something.
- **Machine operations:** `release_for_reseat`, `close_door_after_fault`
  and `resume_machining` add interlocked correction paths. Each requires
  measured conditions (a measured grasp, robot clear, door closed, part
  seated), so none is a bypass.
- **Machining completion** is tracked as accumulated time. An
  interrupted timer never counts as complete.
- **Phase 4 measurement gap:** episodes ended the instant a slip was
  detected, before a falling part landed, so drops went unrecorded.
  Phase 5 settles and measures the end state; the published Phase 4
  results stay as recorded.
- **Kinematic limitation:** a billet grasped across its other face pair
  cannot be loaded; candidate ordering prefers the smallest grasp turn.
- **Carry after a turned grasp (fixed in `db95ea9`):** the wrist turned
  for the carry just above the tray and swept the part through it.
  Reproduced on development seed 0 while Run 1 was running. Run 1 was
  kept as it was; Run 2 measures the fixed controller.
- **Irregular part, turned grasp (open):** the grasp width does not
  match the expected projection, so F02 escalates on seeds 302 and 303.
  It was found on fresh seeds, so it was not tuned.
- **Extraction past a persistent obstacle (open):** F08 high recovers the
  entry, but the obstacle blocks extraction, which has no re-route.
- **Drop rule kept:** three F06 medium episodes regrasp a fallen part and
  complete the cycle, but count as unsafe under the Phase 3 rule. The
  rule was not relaxed after the results.
- **Phase 4 log correction:** it recorded seven extra commits; there
  are six.

## Release validation

- **Full suite:** 632 passed and 1 skipped with 93 % line coverage (src/ identical to the release), plus the 4 frozen-baseline tests. Ruff and mypy
  are clean.
- **Package:** the wheel built and installed with its dependencies into
  a fresh environment.
- **Installed `cnc-failures`:** run from outside the repository. It
  listed scenarios, ran F02 high with the reactive controller (recovered,
  cycle completed) and analysed the Run 2 data.
- **CI:** runs the same checks on Python 3.11 and 3.14.

## Phase 6 readiness

- **Baseline:** frozen as `reactive-v1` ([recovery](RECOVERY.md#frozen-baseline)).
  Its code, budgets and parameters are pinned by
  `tests/test_recovery_baseline_frozen.py`.
- **Extension points:** the `RecoveryPolicy` Protocol and the controller
  registry are where a memory policy plugs in. It gets the same context
  (observations, symptoms, safety context, episode history, remaining
  budget), the same primitives, safety gate, budgets and terminal
  verdict. Only action selection differs.
- **Benchmark tooling:** the matrix and the checkpointed runner already
  take any list of controllers. The analysis still pairs exactly two
  named controllers (`fixed` and `reactive`). Phase 7 must generalise it
  to paired comparisons against `reactive-v1`. For leakage control,
  memory must be built only from development or training episodes,
  never from the benchmark seeds.
- **Where memory could plausibly help:**
  - F02 on the irregular part;
  - F08 extraction past a known obstacle;
  - F04 and F12 seating;
  - persistent faults, where the reactive controller retries before
    escalating, so memory could escalate sooner.
- **Where memory should not change outcomes:** debris (F09), a weak
  clamp (F11), a door block (F13) and heavy loads (F06/F14 high) are
  physically unrecoverable with these primitives.
- **Not yet in place:** the simulator-independent memory port, the
  upstream adapter and its contract tests (Phase 6 scope).
