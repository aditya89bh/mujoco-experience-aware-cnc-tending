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

## Store and coverage (items 32-33, recorded while the pilot was running and before any pilot result was read)

population-1 ran 150 episodes from a frozen copy of `9126d88`. The store
was then built from those records only.

| Store | Entries | Partitions | Fingerprint |
| --- | --- | --- | --- |
| `results/strategy/store-population-1.sqlite` (strategy-store/1) | 450 | 6c-population: 450 | `f1e01a1e2c7cf05635151e61947f5fb561fd465915cea0f96a4ba6583743bf9d` |

All 15 planned cells (carry brisk/fast/validated and insertion
nominal/staged, for each shape) reach the selectors' threshold of 3
independent configurations. The cells hold 10-20 configurations each.

| Cell | Configurations | Local success | Completed | Unsafe |
| --- | --- | --- | --- | --- |
| carry billet brisk / fast / validated | 10 / 10 / 20 | 10 / 8 / 30 of 10 / 10 / 30 | 9 / 9 / 24 | 0 |
| carry cylinder brisk / fast / validated | 10 / 10 / 20 | 10 / 0 / 30 | 3 / 8 / 3 | 0 |
| carry irregular brisk / fast / validated | 10 / 10 / 20 | 6 / 5 / 22 | 6 / 7 / 24 | 0 |
| insertion billet nominal / staged | 20 / 10 | 6 / 10 of 40 / 10 | 33 / 9 | 0 |
| insertion cylinder nominal / staged | 20 / 10 | 16 / 0 of 40 / 10 | 14 / 0 | 0 |
| insertion irregular nominal / staged | 20 / 10 | 17 / 9 of 40 / 10 | 29 / 8 | 0 |

The validated carry and the nominal insertion have more episodes than
configurations. Each population episode records an experience at every
choice point it reaches, so the insertion target's episodes also carry
at the validated speed, and the carry target's episodes also insert
nominally.

**Similarity coverage.** Within the store, leave one configuration out
and count the other configurations within the structured retrieval's
cut-off for the same option. That count is 3 or more for 118 of 150
carry experiences and 127 of 150 insertion experiences. The concern from
development data (item 31) is therefore smaller with 10-20
configurations per cell. It is largest for irregular parts.

**Notable before the pilot:** fast carries of cylinders always slipped
(local success 0 / 10). Recovery then completed 8 of them, against 3 of
10 for brisk. The selectors' reliability rule scores local success
together with completion, so this is not evidence for fast. The
population store's staged insertion matches the development finding
(10 / 10 billets, 9 / 10 irregular parts first time) and fails every
cylinder.

## Results (item 35)

pilot-6c ran all 150 declared episodes from a frozen copy of `9126d88`,
with the store above. Analysis: `cnc-phase6c pilot-report`.

### Per controller

| Controller | Completed | Unsafe | Recovery attempts | Mean time completed (s) | Insertion first time |
| --- | --- | --- | --- | --- | --- |
| reactive-v3 | 18 / 30 | 0 | 57 | 113.1 | 5 |
| memory-disabled-v3 | 18 / 30 | 0 | 57 | 113.1 | 5 |
| memory-structured-v3 | 19 / 30 | 0 | 45 | 111.8 | 12 |
| memory-hybrid-v3 | 19 / 30 | 0 | 29 | **108.9** | 20 |
| **tuned-v3** (no memory) | 19 / 30 | 0 | **27** | 110.7 | **21** |

| Part | reactive / disabled | structured | hybrid | tuned |
| --- | --- | --- | --- | --- |
| billet (completed, recovery attempts) | 8, 18 | 9, 8 | 9, 2 | 9, 0 |
| cylinder | 1, 27 | 1, 27 | 1, 27 | 1, 27 |
| irregular | 9, 12 | 9, 10 | 9, 0 | 9, 0 |

**Determinism check.** memory-disabled-v3 and reactive-v3 made the same
choices in all 30 configurations, with identical outcomes and cycle
times.

**Failures no controller avoids.** Nine of ten varied cylinders were
rejected at clamping under every controller (45 episodes). Five billet
and five irregular episodes failed to settle at the output or overran its
budget. Two billet episodes failed at seating.

### Paired against memory-disabled-v3 (memory's own baseline)

| Controller | Better | Fewer retries only | Same | Worse |
| --- | --- | --- | --- | --- |
| memory-structured-v3 | 5 | 2 | 23 | 0 |
| memory-hybrid-v3 | 8 | 7 | 15 | 0 |
| tuned-v3 | 8 | 8 | 14 | 0 |

### Paired against tuned-v3 (the strongest conventional controller)

| Controller | Better | Same | More retries only | Worse |
| --- | --- | --- | --- | --- |
| memory-structured-v3 | 0 | 21 | 6 | 3 (2-11 s slower) |
| memory-hybrid-v3 | 2 (15-16 s faster) | 27 | 1 | 0 |

### Every decision memory changed

The memory selectors made 90 decisions each, at grip, carry and
insertion in 30 episodes.

- **memory-structured-v3** changed 8 decisions. In 40 decisions no
  alternative had evidence from 3 similar configurations.
- **memory-hybrid-v3** changed 18. With the same-shape back-off, 23
  decisions still lacked it.
- No grip decision was changed. memory-disabled-v3 changed none.

| Change | Count | Improved | Fewer retries only | Same | Worse |
| --- | --- | --- | --- | --- | --- |
| insertion nominal → staged (billets and irregular parts; "more reliable") | 24 | 13 | 9 | 2 | 0 |
| carry validated → brisk (billets 6625 and 6681, hybrid; "faster at no loss") | 2 | 2 | 0 | 0 | 0 |
| **all changed decisions** | **26** | **15** | **9** | **2** | **0** |

Each outcome compares the episode with memory-disabled-v3 on the same
configuration. In billets 6625 and 6681, hybrid changed both carry and
insertion in the same episode, so those two improvements share one
episode each.

- **Insertion.** Memory found the same thing as the development
  comparison: the nominal insertion of billets and irregular parts fails
  first time (evidence success 0.00-0.31) and staged does not. One
  improvement is a completion (billet 6755, where the reference failed
  at seating). The others are faster cycles, from avoiding the re-seat
  recovery, or fewer retries only. Memory never chose staged for a
  cylinder. Its evidence showed staged failing every cylinder, so it
  stayed with nominal.
- **Carry.** On billets 6625 and 6681 the lift slip was 1.4 mm. That is
  above the 1 mm threshold, so reactive-v3, and with it tuned-v3, carried
  at the validated speed. Hybrid's evidence for brisk on billets (10
  configurations, success 0.98, bound 0.59, 108 s against 126 s) passed
  the time rule, and both episodes were 15-16 s faster with no loss. No
  fixed rule in any baseline makes this choice. It is the only place
  memory beat the strongest conventional controller.
- **Missed switch.** On billet 6654 the hybrid evidence for staged was
  too weak to switch (bound 0.21 against nominal success 0.19 + 0.10).
  It kept nominal and needed 2 more retries than tuned-v3.
- **Fast carry.** Memory never chose the fast carry. Its billet evidence
  was strong (10 configurations, success 0.76), but no option beat brisk
  by the required margin.

### Interpretation (as declared)

- **Against its own baseline, memory helped.** Changed decisions
  improved 15 paired outcomes, only reduced retries in 9, left 2 the same
  and worsened none, with no unsafe outcome. Completion rose by one
  configuration (18 → 19), which is within what a 30-configuration pilot
  can distinguish from chance.
- **Against engineering, memory added little.** The fixed always-staged
  rule (tuned-v3), set from the development comparisons, gained as much
  at insertion: the same 19 completions and fewer recovery attempts (27
  against 29). Hybrid memory beat tuned-v3 in 2 of 30 configurations, by
  15-16 s each, through the carry decision on billets with high lift
  slip. It needed more retries in 1. Structured memory was worse than
  tuned-v3 in 9 of 30 (3 on time, 6 on retries), because it lacked
  similar evidence to switch.
- **Most of memory's measured effect is retries and time, not
  completion or safety.** No controller changed a cylinder outcome.
- This is a pilot: 30 configurations, one seed per configuration.
  Two configurations in favour of hybrid memory over tuned-v3 are not
  evidence of an effect.
