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
