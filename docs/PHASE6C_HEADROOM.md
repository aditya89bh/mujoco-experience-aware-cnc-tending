# Phase 6C: headroom for memory and the collection plan (items 29-31)

## Item 30: alternative-action comparisons

Three paired comparisons were run on 6c-development seeds. Each ran every
option of one choice point on the same configurations, from the same
reset state, fault-free and with reactive-v2 recovery: 180 + 72 + 132 =
384 episodes. For each configuration, `analysis.strategy_headroom`
compares the best option with the option reactive-v3 would have picked
from the measurements recorded in that configuration.

| Choice point | Configurations | Outcomes differ | reactive-v3 not among the best | on completion | on safety | on time only | on the local step only |
| --- | --- | --- | --- | --- | --- | --- | --- |
| grip (grip-compare-2) | 12 (10 with a pick) | 10 | 3 | 0 | 0 | 2 (3.1-3.4 s) | 1 |
| carry (carry-compare-1) | 12 | 12 | 7 | 1 | 1 | 4 (8.4-25.1 s) | 1 |
| insertion (insertion-compare-1) | 12 | 12 | 7 | 1 | 0 | 5 (1.3-14.9 s) | 1 |

The grip row counts billet 6166 under "local step only" and both slower
grips under "time only". Two irregular configurations had only one valid
grip, so there was no choice to make. Details are in
`PHASE6C_GRIP.md`, `PHASE6C_TRANSPORT.md` and `PHASE6C_INSERTION.md`.

**Where the headroom is:**

- **Grip: little.** The reactive-v3 pick was never worse on completion
  or safety, and only 3-3.4 s slower twice. Most of the differences
  between grips are particular grips failing.
- **Carry: shape-dependent speed.** The fast carry is about 9 s faster
  on billets and irregular parts where it holds, but it slipped on every
  cylinder. Nothing measured at the choice point predicts the slip. The
  shape is known, and the record of earlier fast carries by shape is the
  kind of evidence memory can hold. A fixed rule cannot take this
  headroom safely, because fast slipped on 1 in 4 billets and irregular
  parts at a cost of 35-50 s or the episode.
- **Insertion: staged insertion.** Staged insertion seated every billet
  and irregular part the first time. A fixed rule (always staged) takes
  this headroom without memory, so it was added to the strongest
  conventional baseline (`tuned-v3`, item 24b). Against tuned-v3, little
  insertion headroom is left for memory.

There is therefore headroom, and it is not large. The one place where
memory could plausibly beat the strongest conventional controller is the
carry speed by shape. Even there, the expected gain over brisk is small
or negative unless the evidence separates the parts that hold from the
parts that slip.

## Item 31: where collecting experience is useful

The memory selectors depart from reactive-v3 only on evidence from at
least 3 independent configurations per option (`memory.v3.selector`).
Experience is therefore collected where an option other than reactive-v3's
pick won on development data, together with reactive-v3's own pick in the
same situations, so that the two can be compared:

| Choice point | Options collected | Why |
| --- | --- | --- |
| carry | brisk (the reactive-v3 pick), fast, validated | fast wins on time per shape; validated is reactive-v3's pick under slip or retry |
| insertion | nominal (the reactive-v3 pick), staged | staged wins on billets and irregular parts |

Grip is not collected beyond what the episodes record anyway (centred
grip). It has no completion or safety headroom, and the alternative grips
that won by 3 s did so in single configurations. The slow carry
(careful) and the other insertion variants are not collected: they did
not beat the reactive-v3 pick in any configuration where it mattered, or
they failed to plan.

**Retrieval similarity.** With the fixture position varied (±10 mm, scale
5 mm), the structured retrieval found almost no similar configuration on
development data. The nearest same-shape billet in insertion-compare-1 was
3.4-3.9 scaled units away, beyond the 2.45 cut-off. The structured selector
may therefore rarely have enough evidence. The hybrid selector exists for
this case: it backs off to same-shape evidence at weight 0.3. The
retrieval was not changed after this was found. Coverage (item 33)
reports what the population store actually provides.

## Item 32: the population run (declared)

`experiments/strategy_population_6c.json` (population-1) runs on
6c-population seeds (6200-6599), which no development or pilot run uses.
The part and fixture are varied as in insertion-compare-1. The run has two
targets with disjoint seeds:

- carry: brisk, fast and validated on 10 configurations per part
  (90 episodes);
- insertion: nominal and staged on 10 configurations per part
  (60 episodes).

That is 150 episodes on 60 configurations. Every episode records an
experience at each choice point it reaches. So the carry episodes also add
nominal-insertion experience, and every episode adds centred-grip
experience. The store is built once from these records alone. The
development records are not added: they would give the memory selectors
evidence the tuned conventional controller was already designed from, and
the store must hold population experience only. The run uses a frozen
copy of commit `9126d88`.
