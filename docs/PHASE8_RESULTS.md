# Phase 8 results

Every result here is **exploratory**: the final designs were reduced to a
minimal design before any final run (`docs/PHASE8_PROTOCOLS.md`,
"Declared reduction"). A non-significant comparison is reported as
inconclusive, never as equivalence. Analyses are the declared ones
(`phase8.report`); the full outputs are in
`docs/data/phase8_results_*.json`.

## B. Imperfect measurements (item 12)

108 episodes (12 configurations × accurate, mild, large × tuned, hybrid,
memory-disabled), all recorded, none raised, none unsafe.

**Completion did not move.** Every controller completed 9 / 12 at every
error level; the same three configurations failed for all.

**Primary (hybrid against tuned, per level, Holm across levels):**

| level | better / same / worse | p (Holm) | completed | time saved per completed cycle (95 % CI) |
|---|---|---|---|---|
| accurate | 0 / 11 / 1 | 1.0 (1.0) | 9 vs 9 | -0.4 s (-1.8, 0.4) |
| mild | 0 / 11 / 1 | 1.0 (1.0) | 9 vs 9 | -0.3 s (-1.3, 0.3) |
| large | 3 / 9 / 0 | 0.25 (0.75) | 9 vs 9 | +5.4 s (1.7, 10.6) |

Inconclusive at every level. At large errors hybrid finished 3
configurations faster than tuned (about 5 s per completed cycle on
average); with 12 configurations this is not significant.

**Hybrid against memory-disabled** (the stored experience on the same
code path): 5 / 7 / 0 accurate (p = 0.06), 3 / 9 / 0 mild and large
(p = 0.25). All the differences were in time or recovery attempts, not
completion.

**Memory decisions:** hybrid changed 6, 6 and 7 of 35-36 decisions at the
three levels; the changed decisions whose step then failed at the first
attempt ("incorrect") rose from 0 to 1 to 3. Decision stability (the
share of decisions equal to the same configuration's decision under
accurate measurement) at large errors: hybrid 0.69, tuned 0.67,
memory-disabled 0.33; at mild: 0.86, 0.94, 0.86.

**Against the interpretation fixed in advance:** memory "helps compensate
for inaccurate observations" only if hybrid beats tuned at mild or large
errors *and* its incorrect recommendations do not rise with the error.
Neither holds: the large-error difference is not significant and the
incorrect count rose (0, 1, 3). Memory's decisions were no less stable
than tuned's. Large errors cost every controller about 10 s per completed
cycle (tuned 105.6 → 118.0 s) but no completions.

## C. Unfamiliar workpieces (item 17)

45 episodes (15 configurations: 3 of each new design × tuned, hybrid,
memory-disabled), all recorded, none raised.

**The new designs are outside what the cell can do.** 1 of 45 episodes
completed (memory-disabled on p8-billet-tall). Every other episode
stopped at the same kind of geometric limit for every controller, as the
development runs predicted (item 14): the flat billet failed the grasp
width check, the cylinders were refused at clamping (not seated within
tolerance), the compact irregular part was refused on withdrawal (hand
too close to the jaw) and the tall billet stopped carrying to the door
(stalled inverse kinematics or a 5 mm slip).

**Primary (hybrid against tuned):** 2 / 13 / 0, p = 0.5; 0 vs 0
completed. **Hybrid against memory-disabled:** 2 / 12 / 1, p = 1.0; 0
vs 1 completed. Inconclusive.

**Unsafe:** one episode (tuned, p8-cylinder-short): the finger touched
the vise jaw (0.3 mm) while clamping; the frozen contact check stopped the
cell. No part was dropped.

**Memory on new designs.** Hybrid consulted memory on 33 decisions,
always through the same-shape back-off (item 16: no stored neighbour
within the retrieval radius). It changed 5 decisions: 3 on the compact
irregular part (no effect on the outcome, which was the same refusal on
withdrawal) and 2 on the tall billet, which used what had worked on the
familiar billet: a brisk carry "faster at no loss" and staged insertion
"more reliable". Both tall-billet episodes then failed while carrying (an
IK stall and a 5 mm slip); the memory-disabled controller completed one
of those two configurations. Those 2 changes count as incorrect
recommendations.

**Against the interpretation fixed in advance:** memory does not
generalise to these designs (hybrid beat neither tuned nor disabled). The
two tall-billet changes, transferred from a smaller billet by shape
class alone, are a small instance of negative transfer: too few to test,
but in the direction the item 16 analysis warned of.
