# Phase 6B pilot (items 28-29)

**Design.**

- Declared in [`experiments/memory_pilot_6b.json`](../experiments/memory_pilot_6b.json)
  before any pilot run.
- 20 physical configurations on fresh 6b-pilot seeds (3724–3886).
- 8 arms. Every arm ran every configuration, so all comparisons are
  paired on identical episodes. That is 160 episodes, run from commit
  `88e1b10`.
- Memory stores were read-only.
- Results: [`data/phase6b_pilot_results.json`](data/phase6b_pilot_results.json);
  episodes: [`data/phase6b_pilot_episodes.jsonl`](data/phase6b_pilot_episodes.jsonl).

## Results as declared

| Arm | Completed / 20 | Unsafe | Mean cycle time (completed) |
| --- | --- | --- | --- |
| reactive-v1 | 8 | 2 | 124.1 s |
| structured-v1 (population-1) | 8 | 2 | 124.1 s |
| hybrid-v1 (population-1) | 8 | 2 | 124.1 s |
| **reactive-v2** | **14** | 2 | 126.4 s |
| structured-v2 (population-2, calibrated) | 13 | 2 | 126.0 s |
| hybrid-v2 (population-2, calibrated) | 12 | 2 | 125.4 s |
| structured-v2 on population-1 (calibrated) | 14 | 2 | 126.4 s |
| structured-v2 on population-2, v1-style retrieval | 11 | 2 | 124.8 s |

The 2 unsafe episodes are the same 2 F06 configurations in every arm. The
part slips about 5 mm in the hand during transport and falls before any
recovery acts. They count as unsuccessful and unsafe for every arm.

### Attribution (paired, 20 configurations each)

| Effect | Comparison | Helped | Harmed | Unchanged |
| --- | --- | --- | --- | --- |
| **A. Engineering** | reactive-v1 → reactive-v2 | **6** | 0 | 14 |
| Memory v1 | reactive-v1 → structured-v1 | 0 | 0 | 20 |
| Memory v1 | reactive-v1 → hybrid-v1 | 0 | 0 | 20 |
| Memory v2 | reactive-v2 → structured-v2 | 0 | **1** | 19 |
| Memory v2 | reactive-v2 → hybrid-v2 | 0 | **2** | 18 |
| **B. Data** | structured-v2: population-1 → population-2 | 0 | 1 | 19 |
| **C. Retrieval** | structured-v2 on population-2: v1-style → calibrated | 2 | 0 | 18 |

Helped by engineering (A):

| Scenario | Configurations | Repaired by |
| --- | --- | --- |
| F08 high | billet, cylinder, irregular | extraction re-planning, item 25 |
| F02, irregular part | low, medium | grasp-retry check, item 26 |
| F05 high, irregular part | 1 | grasp-retry check, item 26 |

Harmed by memory v2:

- **F02 medium irregular.** structured-v2 and hybrid-v2 escalated
  instead of retrying the grasp.
- **F10 high billet.** hybrid-v2 escalated after measuring, instead of
  reseating.

The retrieval comparison (C) "helps" only by harming less. The v1-style
retrieval escalated in all three irregular grasp cases; the calibrated
retrieval admitted less of the misleading evidence.

### Diagnosis of the harm (a defect)

**The source of the harm.** Every harmful decision was escalate-first,
based on negative evidence. For the irregular-part grasp retry, that
evidence was recorded in population-1 and population-2 with the **v1**
retry primitive. Every v1 retry on the irregular part failed before
moving because of the pre-check defect found in item 26. Memory
correctly learned that the v1 retry never works here. That is false for
the repaired v2 retry.

**Evidence must carry the version of the capability that produced it.**
Without it, memory turns past engineering defects into present
decisions.

## Post-remediation (labelled; exploratory, not pre-declared)

**The fix** (`memory.v2.policies.stale`, versioned v2r):

- Evidence about a primitive whose implementation changed in recovery
  v2 (the grasp retry) no longer counts when it was recorded with the
  v1 primitive.
- The piloted v2 behaviour stays reproducible (default off).

**The run.**

- Declared in [`experiments/memory_pilot_6b_remediation.json`](../experiments/memory_pilot_6b_remediation.json).
- The same 20 configurations, so it pairs with every pilot arm.
- 40 episodes, run from commit `335e2a2`.
- Results: [`data/phase6b_pilot_remediation.json`](data/phase6b_pilot_remediation.json).

| Comparison | Helped | Harmed | Unchanged |
| --- | --- | --- | --- |
| reactive-v2 → structured-v2r | 0 | 0 | 20 |
| reactive-v2 → hybrid-v2r | 0 | 1 (F10 high billet) | 19 |
| structured-v2 → structured-v2r | 1 (F02 medium irregular) | 0 | 19 |
| reactive-v1 → structured-v2r | 6 | 0 | 14 |

**What remains.**

- structured-v2r matches reactive-v2 on every configuration.
- Its only active decision was an early escalation on a hopeless F06
  case, which saved 6.6 s and changed no outcome.
- hybrid-v2r keeps one harm. On F10 high billet, the lexical component
  admits enough negative reseat evidence to escalate after measuring
  the fixture. The reactive order then succeeded with a second reseat.
  This is an honest association error, and is not tuned away after
  seeing the pilot.

## Interpretation

1. **Every gain came from shared engineering, not from memory.**
   - Repairing two capability gaps (extraction, irregular grasp retry)
     raised completion from 8 to 14 of 20 for every v2 controller.
   - Analysing the memory failures is what revealed those gaps.
2. **Memory never improved an outcome, before or after remediation.**
   This agrees with the calibration oracle (item 18): at the genuine
   choices, the reactive order is already at least as good as any
   alternative. Memory's remaining levers are escalate-first and
   demotion, which can only save time on hopeless cases or harm on
   recoverable ones.
3. **Expanding the corpus did not help.** population-1 and population-2
   gave the same outcomes, except where population-2 contained more
   stale negative evidence.
4. **Calibrated v2 retrieval is more accurate than v1-style retrieval,
   and more cautious.** It is not more beneficial.

### Limitations

- **Sample size.** 20 configurations, one seed each.
- **No confidence intervals.** The differences are 0–2 episodes for
  memory, so none would be statistically distinguishable, except that
  the engineering effect (6 of 20, never harmful) is consistent across
  every v2 arm.
