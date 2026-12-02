# Shared recovery capabilities across controllers

The experimental variable in Phases 6 and 7 is how recovery actions are
*selected*. Every recovery-capable controller must therefore have the
same physical abilities. This page records the audit made in Phase 6
(item 45).

## What is shared

All three recovery-capable controllers run inside the same Phase 5
`RecoveryCoordinator`:
- **Controllers:** reactive-v1, structured-memory and hybrid-memory.
- **Shared machinery:**
  - the same observations and safety context;
  - the same eligibility checks and machine interlocks;
  - the same budgets and repetition limits;
  - the same execution dispatch onto the shared primitives;
  - the same verification, resumption checkpoints and terminal verdict.

They differ only in the policy object.

The memory policies start from the reactive policy's own proposal list at
every decision. They can only:
- reorder it;
- demote variants with well-supported similar failures;
- put escalation first when every other option is demoted.

They cannot add an action or a parameter value. In particular:
- The only tunable parameter, the re-entry raise, is limited to the
  validated 5 and 10 cm (`memory.compatibility.PARAMETER_BOUNDS`).
- Remembered experiences with other values are excluded as evidence.

`tests/test_memory_shared_capabilities.py` checks this for the
following observed conditions:
- failed acquisition;
- unstable grasp;
- blocked motion;
- insufficient clamp;
- machine unavailable.

For each condition and both memory policies, it uses five randomly
generated memories. In every case the memory policy proposes exactly the
reactive set of action variants.

## The F08 extraction gap

In all six F08 high benchmark episodes in Phase 5, the raised re-entry
recovered the loading. The persistent obstacle then blocked the part on
its way out, during `extract`.

The Phase 6 audit traced why nothing can recover there:
- `tending.cycle.RESUME_CHECKPOINTS` has no entry for `extract`, so no
  recovery could resume the cycle from it.
- `recovery.classification.classify` maps a failure in `extract` to
  `unknown` (only `transport_to_machine` and `align_with_fixture` count
  as carrying stages).
- `recovery.candidates` therefore offers only escalation.
- There is no primitive for leaving the machine along a raised path with
  the part in hand.

Closing the gap needs four changes:
1. A classification rule for blocked extraction.
2. A candidate.
3. A raised-exit primitive.
4. Its dispatch in the coordinator, plus an `extract -> place_output`
   checkpoint.

Changes 1 to 3 and the dispatch are inside the frozen `recovery`
package. Making them would change the reactive-v1 code that
`tests/test_recovery_baseline_frozen.py` pins.

The rules for this phase allow a change of this kind, but only as
follows:
- as shared infrastructure, available to all policies;
- with reactive-v1 preserved;
- with a new reactive-v2 baseline that must be benchmarked before
  anyone relies on it.

That means a parallel copy of the coordinator and candidate generator
for v2, and a new paired benchmark. **It was not done in Phase 6.**
There are two reasons:

- **Fairness is unaffected.** The gap is identical for reactive-v1 and
  both memory policies: none of them can propose anything at
  extraction. So the gap gives memory no advantage and hides no memory
  benefit. Memory cannot "fix" F08 either, because it can only reorder
  actions that exist.
- **The cost belongs to Phase 7 preparation.** A raised exit carrying
  the part must be physically developed and validated, and then
  benchmarked as reactive-v2 on its own. Implementing it untested
  would weaken the baseline's validity more than leaving the documented
  gap.

Status: **reactive-v2 not introduced.** The F08 extraction gap remains
a documented limitation shared by every controller.
