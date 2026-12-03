# Phase 6B data: population-2

**What it is.** The paired exploration declared in
[`experiments/memory_population_6b.json`](../experiments/memory_population_6b.json):

- 152 episodes over 84 configurations;
- seeds 3100–3499 (the 6b-population partition);
- run from source commit `8ab6aea4f3f5`.

**The store.**

- `results/memory/population-2.sqlite` holds every entry of
  population-1 (651 copied unchanged) plus the 401 new entries.
- It was written through the single-writer isolated ingest: 0
  duplicates and 0 errors.
- population-1 is unchanged.
- Manifest: [`data/phase6b_population2_manifest.json`](data/phase6b_population2_manifest.json).

| | population-1 | population-2 |
| --- | --- | --- |
| store sha256 (prefix) | `60f9d9a90a7ae31f` | `a0717b77a572ef91` |
| attempt records | 363 | 612 |
| executed, non-refused | 312 | 528 |
| episodes | 160 | 264 |
| independent configurations | 80 | 143 |
| contextually distinct records | 139 | 279 |
| local successes (chain-aware) | 99 | 199 |
| situations with a single executed action | 12 | 11 |
| situations with conflicting outcomes | 10 | 11 |
| situations without two independent configurations for any action | 4 | **0** |
| situations with at least two actions, each in at least two configurations | 4 | **9** |
| escalation-only situations | 13 | 14 |

## Pairing integrity

- **44 configurations** were run as paired branches.
- **28 reached a genuine decision in every branch.** In all 28, every
  branch had an identical pre-decision observation hash and identical
  disturbance activation: 0 state deviations.
- **16 configurations reached no genuine decision in any branch.**
  These are mostly medium severities, where the disturbance was
  absorbed or offered only one option. Their branches are identical
  reactive episodes and add no comparative evidence. No configuration
  was mixed, with a decision in some branches and not in others.

## Outcomes

| Scenario | Outcome |
| --- | --- |
| F08 high | 24 of 24 recovered locally, then failed at `extract` (item 24) |
| F08 medium | 24 of 24 completed |
| F04 | 10 completed, 10 failed at `clamp`, 4 failed at `withdraw` |
| F10 | 12 completed, 2 failed at `seat_workpiece`, 2 failed at `withdraw` |
| F12 | 8 completed, 16 failed at `clamp` |
| F02 | 4 completed, 4 failed at `acquire_workpiece` (irregular; item 26) |
| F05 | 6 completed, 2 failed at `acquire_workpiece` |
| F06 | 5 failed at `transport_to_machine`, 1 failed evaluation |
| F14 | 4 completed, 2 failed at `transport_to_machine` |
| F15 | 4 completed, 2 failed at `prepare_machine` |
| F16 | 4 completed, 2 failed at `machining` |

## What the new data does and does not fix

**Fixed:**

- Every situation now has at least two independent configurations of
  evidence for some action.
- The number of situations where two or more options each have two or
  more independent configurations rose from 4 to 9. This is what a
  comparative choice needs.

**Not fixed:**

- Escalation-only situations remain:
  - weak clamp, door block and lost parts are mandatory stops;
  - extraction (`extract|unknown`) is a capability gap, now addressed
    in v2 recovery rather than in data;
  - a new `withdraw|unknown` (irregular) appeared.
- Conflicting outcomes slightly increased. More evidence exposes real
  variability rather than removing it.
