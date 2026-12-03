# Phase 6B shared engineering (Milestone E)

The capabilities in this milestone belong to the recovery layer, not to
memory. They are exposed to every v2 controller (reactive-v2,
structured-memory-v2, hybrid-memory-v2) through the same candidate
generation and primitives. Version 1 controllers are unchanged.

## 24. The F08 extraction gap

Source: [`data/phase6b_extraction_gap.json`](data/phase6b_extraction_gap.json),
built by `cnc_tending.analysis.extraction_gap`.

**Every high-severity F08 episode ever run failed at the same place:**

| Run | High-severity F08 episodes | Failed at `extract` |
| --- | --- | --- |
| Phase 6 population-1 | 6 | 6 |
| Phase 6 validation-1 | 9 | 9 |
| Phase 6B population-2 (all four forced options) | 24 | 24 |

Low and medium severities all completed.

What happens:

1. The fault obstacle blocks the nominal approach to the vise. The
   blocked re-entry recovery (a raised re-entry, or a replanned
   transport) works. Every forced option of population-2 reached the
   seat, and the part was clamped and machined.
2. **The obstacle stays where it is.** The extraction leaves the
   machine along the nominal path at nominal height. The `exit_machine`
   move then hits the obstacle with the held part (`unexpected contact
   fault_obstacle/workpiece`).
3. **Recovery has nothing to offer.** `classify` maps blocked motion
   only in the carrying stages (`transport_to_machine`,
   `align_with_fixture`). At `extract` the condition is `unknown`, the
   only candidate is escalation (39 of 39 failed episodes), and the
   cycle has no resume checkpoint after `extract`.

Consequences:

- **The gap belongs to the shared recovery layer, not to memory.** No
  choice at the first decision can change the episode outcome. Memory
  could rank the re-entry options only by their local outcome, which
  was verified for all of them.
- **In population-2, episode-level evidence for the F08 options is
  uninformative.** Every option is followed by a failure at extraction.
  Aggregation item 19 reports this honestly as a 0 % completion rate
  for every option.
- **Fixing it requires** a classification of blocked motion during
  extraction, a candidate and primitive for it, and a checkpoint from
  `extract` to `place_output`. The obstacle must not be removed.

## 25. Shared extraction re-planning

Implemented in `cnc_tending.recovery.v2` and exposed to every v2
controller alike.

- **Classification** (`extraction.classify_v2`). A failure during
  `extract` is classified as blocked motion when:
  - the part is held; and
  - the stage reported unexpected contact, a planning failure or a
    tracking error.

  Everything else keeps the v1 classification.
- **Candidates.** `replan(mode=exit, raise_m)` for the shared heights
  (5, 7.5 and 10 cm), then escalation. The v1 repeat limits apply, so
  each height is tried at most once.
- **Primitive** `reroute_exit`. Each move is straight, collision-checked
  and contact-monitored:
  1. back along the path just travelled to above the seat (only the
     existing contact is allowed while the part separates);
  2. up by `raise_m`;
  3. out to the raised door waypoint.

  It is verified only when the part is still held securely and the
  robot touches nothing. The task then resumes at `place_output`.
- **Checkpoint.** `extract` → `place_output` is added to the cycle's
  resume table. The entry condition of `place_output` (part held) is
  checked by the cycle as for every checkpoint. v1 controllers never
  return this checkpoint, so their behaviour is unchanged.
- **Coordinator.** The frozen v1 coordinator module is not edited.
  `RecoveryCoordinatorV2` repeats its loop unchanged except for two
  hooks: the v2 primitive dispatch and the v2 classification for
  escalation categories. `controller("reactive-v2")`, and the v2 memory
  controllers, run on it.
- **Not done.** The obstacle is not moved, removed, made non-colliding
  or revealed to the controller. The safety supervisor and the budgets
  check every exit proposal as they check any other.

Physical check on 6B development seeds, F08 high:

| Part | Seed | reactive-v1 | reactive-v2 |
| --- | --- | --- | --- |
| billet | 3003 | fails at `extract` | completed: re-entry 5 cm, then exit 5 cm |
| cylinder | 3004 | — | completed: re-entry 5 cm, then exit 5 cm |
| irregular | 3005 | — | completed: re-entry 5 cm, then exit 5 cm |

## 26. F02 irregular-workpiece grasp

**Observation.** Every F02 (rotated workpiece) episode on the irregular
part failed at `acquire_workpiece`, at every severity, in both
population-1 controllers (6 of 6 per controller). Billet episodes all
completed.

**Diagnosis.** Reproduced on 6B development seed 3006, at low severity:

1. **The nominal grasp is rejected by verification.**
   - The part is turned 4.6° and the nominal grasp is not turned with it.
   - `close_and_verify` predicts the finger width from the part's bounding
     box projected on the closing direction: 76.3 mm.
   - The fingers measure 70.1 mm: they close on the 70 mm body, and the
     lobe makes the bounding box a poor model off-axis.
   - Verification is part of the nominal cycle and is not changed.
2. **The retry was never attempted.**
   - `retry_grasp` turns the grasp to the observed yaw (closing on the
     faces, expected width 70.0 mm). It then validates each candidate by
     inverse kinematics with 10 mm clearance between the open fingers
     and everything, including the part itself, at the grasp pose.
   - The irregular part is 80 × 70 mm and the fingers open to 80 mm, so
     no grasp pose can have that clearance. Every candidate was rejected
     ("no clear IK solution … none with 10 mm clearance").
   - The retry reported "no untried valid grasp" twice, then the
     controller escalated.
   - The nominal descent to the grasp pose never asks for this clearance:
     it allows finger and hand proximity to the part (`NEAR_PART_PAIRS`).

**Shared fix in v2** (`recovery.v2.grasp`, dispatched by the v2
coordinator for every v2 controller):

- the candidate's grasp pose is checked with the nominal allowance;
- the approach pose keeps the full clearance check;
- everything else is the v1 retry: the same motion sequence, the same
  `close_and_verify` (contact, width, force) and the same lifted
  `verify_grasp_hold`.

**Verification is not weakened.** The retried grasp has to pass every
check the nominal grasp has to pass.

Physical check on 6B development seeds, under reactive-v2:

| Part | Severity | Seed | Retry grasp turn | Outcome |
| --- | --- | --- | --- | --- |
| irregular | low | 3006 | 4.6° | completed |
| irregular | medium | 3006 | 14.2° | completed |
| irregular | high | 3006 | 45.2° | grasp verified; **safe stop at `withdraw`** |
| billet | medium | 3007 | 104.3° (symmetric face pair) | completed |

The high-severity irregular case stops at `withdraw` because the retreat
plan finds 9.9 mm of clearance against the 10 mm required (vise jaw to
hand). This is a remaining limitation of the shared retreat planning,
not of memory. The clearance requirement is not relaxed.

## 27. reactive-v2 baseline and fairness

**reactive-v2 is frozen.** `tests/test_recovery_v2_frozen.py` checks
two things:

- the sha256 digest of every module in `cnc_tending.recovery.v2`;
- its configuration: policy version, v2 coordinator, budget, repeat
  limits, height grid and the `extract` → `place_output` checkpoint.

reactive-v1 stays frozen by `test_recovery_baseline_frozen.py`. Any
further change to v2 recovery must become reactive-v3.

**Fairness.** reactive-v2, structured-memory-v2 and hybrid-memory-v2
share:

- the same coordinator;
- the same candidates, primitives and parameter grid;
- the same safety supervisor, budgets and repeat limits.

The memory policies can only reorder what reactive-v2 proposes. Memory
therefore has no recovery primitive, parameter or observation that the
reactive baseline lacks. The pilot can then separate three effects:

- **A. Engineering:** reactive-v1 vs reactive-v2.
- **B. Data:** population-1 vs population-2, with the same v2
  retrieval.
- **C. Retrieval:** v1-style vs calibrated v2 retrieval, on the same
  population-2 corpus.

**Remaining fairness caveat.** population-2 was collected with the v2
height grid, but before extraction re-planning existed. Its episode-level
outcomes for F08 understate completion: every F08 branch ends at
extraction. Local (stage-level) outcomes, which drive the ranking, are
unaffected.
