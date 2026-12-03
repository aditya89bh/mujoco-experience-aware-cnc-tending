# Phase 6C: engineering-only gains (items 21-24, 24b)

These two runs measure what the strategy choices gain **without memory**.

- `experiments/strategy_engineering_6c.json` (engineering-1, from commit
  `6abbbbe`) runs three controllers on 18 fresh development
  configurations (6 per part, part varied, fixture not varied).
  - `nominal-v3` always takes the validated nominal options, so it
    behaves as the fixed cycle.
  - `conventional-v3` applies rules to current measurements.
  - `reactive-v3` applies the same rules with in-episode adaptation.
- `experiments/strategy_engineering_6c_tuned.json` (engineering-2, from
  commit `9126d88`) runs `tuned-v3` on the same 18 configurations.
  tuned-v3 is reactive-v3 with always-staged insertion (item 24b).

All four controllers are fault-free and use reactive-v2 recovery. Both
matrices were declared before execution, and engineering-2 was declared
before engineering-1's results were read.

## Results

| Controller | Completed | Unsafe | Recovery attempts | Mean time completed (s) | Insertion first time |
| --- | --- | --- | --- | --- | --- |
| nominal-v3 | 11 / 18 | 0 | 31 | 125.2 | 4 |
| conventional-v3 | 11 / 18 | 0 | 36 | 108.9 | 3 |
| reactive-v3 | 11 / 18 | 0 | 36 | 108.9 | 3 |
| **tuned-v3** | **12 / 18** | 0 | **12** | **105.9** | **14** |

Paired per configuration (order: safety, completion, time > 2 s, then
recovery attempts; `analysis.strategy_pilot.paired`):

| Comparison | Better | Fewer retries only | Same | More retries only | Worse |
| --- | --- | --- | --- | --- | --- |
| conventional-v3 vs nominal-v3 | 10 | 0 | 6 | 2 | 0 |
| reactive-v3 vs nominal-v3 | 10 | 0 | 6 | 2 | 0 |
| tuned-v3 vs nominal-v3 | 12 | 1 | 4 | 1 | 0 |
| tuned-v3 vs reactive-v3 | 7 | 5 | 6 | 0 | 0 |

## Findings

- **Conventional rules save about 16 s per cycle.** The brisk carry
  (picked in 17 of 18 configurations from the lift slip) and the
  yaw-aligned grip (11 of 18) make each completed cycle 14-26 s faster.
  They change no completion, and no outcome got worse.
- **The in-episode adaptation of reactive-v3 never triggered.** No grasp
  needed a retry and no finger force was low before the carry, so
  reactive-v3 behaved exactly as conventional-v3 in all 18.
- **Staged insertion removes the re-seating.** With the nominal
  insertion, every varied billet and five of six irregular parts were
  seated outside tolerance. The interlock rejected them and recovery
  re-seated them, costing 2 attempts each. The fixture was not varied
  here, so this is the varied part, not a misplaced vise. tuned-v3 seated
  them first time: 14 of 18 first-time insertions against 3, and 12
  recovery attempts against 36. It completed irregular 6131, which
  reactive-v3 did not: reactive-v3's recovery path overran the output
  stage's 60 s budget. It was never worse than reactive-v3.
- **What no strategy choice fixes.** Four of six varied cylinders were
  rejected at clamping under every controller, the cylinder seating
  limit seen in every Phase 6C experiment. Billet 6107 and cylinder 6115
  did not settle at the output. These failures limit the reachable
  completion rate to about 12 / 18 on this sample whatever the choices.

**Engineering-only gain, summarised.** Compared with the fixed cycle
(nominal-v3), the strongest conventional controller (tuned-v3) completes
one more configuration in 18, is about 19 s faster per completed cycle,
and needs a third of the recovery attempts. It uses no memory. This is
the bar the memory selectors are measured against in the pilot.
