# Phase 6C: memory pilot (items 34-35)

## Declaration (item 34, before execution)

This section was committed before the population run finished, before the
population store existed and before any pilot episode ran.

**Matrix.** `experiments/strategy_pilot_6c.json` (pilot-6c) has 30 fresh
configurations: 10 each for billet, cylinder and irregular, on 6c-pilot
seeds (6600-6799). No other run uses these seeds, and no store may hold
them (`memory.v3.store` refuses them). Part and fixture are varied as in
the development insertion comparison and the population run. Episodes are
fault-free, and every controller uses reactive-v2 recovery. There are 5
controllers × 30 configurations = 150 episodes.

**Controllers.** All five use the same strategy cell, so they offer the
same validated options with the same safety checks. They differ only in
how they choose:

| Controller | Role |
| --- | --- |
| tuned-v3 | Strongest conventional: reactive-v3 with always-staged insertion (the fixed rule the development data supports, item 24b) |
| reactive-v3 | Frozen conventional baseline. The memory selectors fall back to it |
| memory-structured-v3 | Memory selector, evidence from similar contexts only |
| memory-hybrid-v3 | As structured, with same-shape back-off at weight 0.3 |
| memory-disabled-v3 | The memory selector with retrieval off. Its choices must equal reactive-v3's |

**Store.** The memory selectors read
`results/strategy/store-population-1.sqlite`. It is built once from
population-1 records only (6c-population seeds), before the pilot starts.
Its fingerprint and coverage (item 33) are recorded below before the
pilot runs. The memory selectors read it only and never write to it
during the pilot: no experience from a pilot episode enters any store.

**Measures** (`analysis.strategy_pilot`):

1. Per controller: completed, unsafe, recovery attempts, mean cycle time
   of completed episodes, and first-attempt local success per choice point.
2. Paired per configuration against memory-disabled-v3: better, same or
   worse. The order is safety, then completion, then cycle time (more than
   2 s), then recovery attempts. An improvement that is only fewer
   recovery attempts is reported separately ("fewer retries only").
3. Every decision a memory selector changed from reactive-v3's pick:
   choice point, the fallback's pick, memory's pick, the reason, the
   evidence for both options, and the paired outcome (improved, same or
   worse).
4. Engineering against memory: tuned-v3 against memory-disabled-v3 (what
   engineering alone gains), and each memory selector against tuned-v3.

**Interpretation, fixed in advance.**

- Memory "helped" only if a memory selector's changed decisions improved
  more paired outcomes than they worsened, with no new unsafe outcome.
- If memory changes no decision, or its changes leave outcomes the same,
  the answer is that memory did not help in this pilot.
- If memory's only effect is fewer recovery attempts, it is reported as
  that and not as better completion or time.
- If tuned-v3 matches or beats the memory selectors, the gain belongs to
  engineering.
- With 30 configurations, this is a pilot. Differences of one or two
  configurations are not evidence of an effect.
- **Check:** memory-disabled-v3 and reactive-v3 make the same choices.
  Their outcomes should also match, which tests determinism of the
  comparison. Any difference between them is reported.

No part of the matrix, the selectors, the store or this plan will be
changed after pilot results are seen. A fix found necessary would go in a
separate commit, and any re-run would be labelled post-fix.
