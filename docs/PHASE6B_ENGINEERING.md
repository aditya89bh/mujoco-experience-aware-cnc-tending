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
