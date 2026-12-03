# Phase 6B: measured bottlenecks and experience-quality plan

This plan was written after the Milestone A diagnostics (items 01-04)
and before any Phase 6B simulation. It fixes the exploration protocol
in advance. All Phase 6 data, controllers and stores stay unchanged.

## Measured bottlenecks of the Phase 6 memory

### 1. Corpus coverage

Source: [`data/phase6b_coverage_population1.json`](data/phase6b_coverage_population1.json).

- **Independent evidence is half the apparent size.** The 160 episodes
  with recorded attempts come from only 80 independent configurations:
  each population configuration ran twice, once reactive and once
  exploratory.
- **12 of 34 situations** hold evidence about a single action.
- **13 situations** hold no executed non-terminal action at all: only
  escalations and refused proposals. These include every weak-clamp and
  door-obstruction case, all extraction failures and parts lost in
  transport.
- **The richest genuine choice is the thinnest.** The blocked re-entry
  (5 cm, 10 cm, transport replan) has one configuration of evidence per
  option.
- **Situations met in validation but absent from the corpus:**
  - `clamp|insufficient_clamp` (billet and irregular);
  - `prepare_machine|door_obstruction` (billet and irregular).

### 2. Decision opportunities

Source: [`data/phase6b_opportunities.json`](data/phase6b_opportunities.json).

Of the 56 structured-memory decisions in Phase 6 validation:

| Decision kind | Decisions |
| --- | --- |
| Mandatory stop: only escalation on offer, or the only alternative refused every time | 17 |
| Single feasible option | 27 |
| Genuine choice | 12 |

Only 7 decisions had evidence that could distinguish their options.
Memory cannot improve a decision where there is no choice.

### 3. Abstention causes

Source: [`data/phase6b_abstention_reasons.json`](data/phase6b_abstention_reasons.json).

A re-run of the original validation episodes reproduced every original
decision exactly.

| Cause (70 decisions) | n |
| --- | --- |
| Insufficient supporting evidence | 21 |
| Similarity below threshold | 18 |
| Only stopping on offer | 14 |
| Conflicting outcomes | 6 |
| Recommendation equal to the reactive default | 5 |
| No compatible experience | 5 |
| Discouraged (memory acted) | 1 |

- In 14 of the 18 below-threshold decisions, `fixture.seating_error_m`
  dominates the distance.
- Six of those 18 are within 0.02 of the threshold.

### 4. Feature representation

Source: [`data/phase6b_feature_analysis.json`](data/phase6b_feature_analysis.json),
built from population data only.

- **Seating error dominates.** `fixture.seating_error_m` carries 60 % of
  all pairwise distance:
  - its typical spread is 40 times its 2 mm scale;
  - it correlates with absolute part position at r = 0.999;
  - outside the fixture stages it measures the part's distance from the
    vise, which is irrelevant to a grasp or transport recovery. It still
    dominates acquisition (27 %) and transport (52 %) distances.
- **The real problem is irrelevance, not absolute coordinates.**
  World-position features carry only 2 % of the distance.
- **Unused or redundant features:**
  - contact depth is never observed;
  - jaw forces and clamp fraction are redundant;
  - grasp width error, relative TCP height and door position dominate
    their own stages, which is appropriate.

## Prioritised improvements

1. **Stage-dependent relevance and relative features (items 13-14).**
   Measure seating error only where seating is in question, and judge it
   relative to the seating tolerance. Remove redundant and never-valid
   features.
2. **Independent evidence (items 11, 19-20).** Count support by
   independent configuration, not by record or episode.
3. **Alternative-action evidence (items 06-12).** Concentrate new
   episodes on the genuine choices:
   - the blocked re-entry (heights, transport replan);
   - unstable grasps (after stabilising: replan or regrasp);
   - invalid seating (measure first, or reseat; reseat retries);
   - the hopeless-retry decision for failed acquisitions on the
     irregular part.
4. **Recovery capability gaps (items 24-27).** These are shared
   engineering, not memory:
   - the F08 extraction gap: no extraction checkpoint, an `unknown`
     classification, and no primitive;
   - the F02 irregular grasp-width mismatch.
5. **Calibration (items 16-18).** Calibrate on dedicated calibration
   seeds after items 1-3. Do not lower thresholds to cut abstention.

These are not targets. Mandatory stops (weak clamp, door block, debris)
are physically unrecoverable with the shared primitives. Memory is not
expected to change them, and they stay in the evaluation as such.

## Phase 6B data partitions

| Partition | Seeds | Use |
| --- | --- | --- |
| 6B development | 3000-3099 | debugging the new code |
| 6B population | 3100-3499 | building the expanded store `population-2` |
| 6B calibration | 3500-3699 | selecting retrieval configuration v2 |
| 6B pilot | 3700-3899 | the pre-declared pilot (item 28) |

They are disjoint from Phase 6 development (0-99), retired benchmarks
(100-399), the Phase 6 population (1000-1999), Phase 6 validation
(2000-2999) and the reserved Phase 7 evaluation (5000-5999). Automated
tests enforce this.

## Exploration protocol (declared before execution)

- **Same actions as reactive.** Exploration uses only proposals the
  reactive policy (v1, or v2 once shared capabilities change) offers at
  that decision. Every proposal passes the same safety supervisor,
  budgets and repetition limits. Decisions use controller-visible
  observations only. The configuration the runner selects is used to
  schedule episodes, never inside a policy.
- **Paired alternatives.** For a target configuration, the same initial
  seed, disturbance and parameters are re-simulated from the start once
  per eligible first-choice option, forcing that option at the first
  genuine decision. The simulation is deterministic, so the pre-recovery
  observation must be identical across the branches; this is verified,
  and any deviation is recorded. No simulator state is restored.
- **Scheduling.**
  - Seeded and deterministic.
  - Balanced across the eligible options of each situation.
  - Coverage targets: at least 3 independent configurations per option
    per situation and part.
  - Per-option caps.
  - No repeats of identical configurations.
- **Budget.** At most about 220 episodes for population-2. Collection of
  a situation stops when its coverage target is met.
- **Recording.** Every attempted, refused, unsuccessful, unsafe and
  escalated attempt is recorded, with provenance: partition, phase,
  generation (`paired`), configuration hash and forced option.
- **Store.** A new `population-2` store. `population-1` stays unchanged.
