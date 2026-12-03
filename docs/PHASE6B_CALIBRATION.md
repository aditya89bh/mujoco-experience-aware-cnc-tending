# Phase 6B retrieval calibration (items 16-18)

**Setup.**

- **Data:** paired branches at the genuine choices (F08, F04, F10, F12),
  declared in `experiments/memory_calibration_6b_{tuning,held_out}.json`
  before any run:
  - tuning half: seeds 3500–3599, 56 episodes, 14 decisions;
  - held-out half: seeds 3600–3699, 56 episodes, 15 decisions.
- **Ground truth:** every option was run from the same seed, so every
  option's local and episode outcome is known.
- **Memory corpus:** `population-2`, opened read-only.
- **Results:** [`data/phase6b_calibration.json`](data/phase6b_calibration.json).
- **Selected configuration:** [`data/phase6b_retrieval_v2.json`](data/phase6b_retrieval_v2.json).

## Representation and scales (selected on tuning only)

| Candidate (default thresholds) | Tuning Brier | Coverage | Pairwise order | Decisions changed |
| --- | --- | --- | --- | --- |
| v1 representation | 0.062 | 0.80 | 1.00 | 0 |
| v2, physical scales | 0.060 | 0.80 | 1.00 | 0 |
| v2, robust scales fitted on tuning | **0.052** | 0.75 | 1.00 | 0 |

The v2 representation with fitted scales predicts option outcomes best,
and is selected.

## Thresholds (selected on tuning only)

**The grid:** 45 settings covering minimum similarity (0.3–0.7),
minimum independent support (1–3) and margin (0.05–0.2).

**No setting changed a single tuning decision.** By the rule declared
in item 17, ties go to the most conservative setting:

- similarity 0.7;
- support 3 independent configurations;
- margin 0.2.

Abstention was not reduced for its own sake.

## Held-out evaluation (seeds 3600–3699, never used for selection)

| Configuration | Brier | Coverage | Pairwise order | Helped | Harmed |
| --- | --- | --- | --- | --- | --- |
| v1-style retrieval | 0.062 | 0.83 | 1.00 | 0 | 0 |
| v2 fitted, default thresholds | 0.051 | 0.79 | 1.00 | 0 | 0 |
| **v2 fitted, calibrated thresholds (selected)** | **0.038** | 0.33 | 1.00 | 0 | 0 |
| selected, on population-1 only | — | 0.00 | — | 0 | 0 |

## The central finding: no headroom at the first decision

The comparison uses the oracle, which picks the best option with
hindsight.

| | Tuning | Held-out |
| --- | --- | --- |
| Decisions | 14 | 15 |
| Default worse than the best option (local) | 0 | 0 |
| Default worse than the best option (episode) | 0 | 0 |
| Default strictly better than some alternative (local) | 11 | 11 |
| Every option gives the same episode outcome | 14 | 15 |

**At every genuine first choice, the reactive default was already as
good as any alternative.** Under the shared capabilities, these were
the defaults:

- for seating faults: measure the fixture before reseating;
- for the blocked re-entry: the lowest re-entry height first.

So **no reordering at these decisions could improve completion**, for
any memory, however well calibrated.

Memory still has some value here:

- **Retrieval is accurate.** v2 halves v1's prediction error at the
  same ordering accuracy.
- **It would avoid harm.** It never recommends a worse option.

But it has nothing to gain at these decisions. The calibrated
configuration therefore mostly abstains, which is the correct
behaviour, not a failure of calibration.

### Caveats

- **Sample size.** 29 decisions over 4 scenarios.
- **Runner.** The calibration branches ran with the population-2 runner,
  which has the v2 height grid but not extraction re-planning. So every
  F08 branch ends at extraction, and F08 episode outcomes cannot
  separate the options. Local outcomes, which separate them clearly,
  are unaffected.
- **Scope.** Later decisions (retries after a failed first choice) are
  not covered by this ground truth.
