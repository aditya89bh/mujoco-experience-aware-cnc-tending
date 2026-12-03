# Phase 6C development log

Phase 6C tests memory where the robot has genuine choices of *how* to
grip, carry and insert a part (40-item commit map, milestones A-H).

## Preflight (at `e3654fa`)

- **Repository:** local HEAD equals the remote, with 255 commits and a
  clean tree.
- **Identity:** the repository-local identity is Aditya, with signing
  off. Global settings are untouched.
- **CI:** the last three pushes passed.

## Commit map

| # | Commit | Change |
| --- | --- | --- |
| **A** | | **Support different ways of performing an action** |
| 01 | | action-parameter inventory and preliminary speed probe |
| 02 | | action parameters: grip, carry and insertion records with declared limits |
| 03 | | option generation: validated nominal plus one-parameter variations, geometry-pruned |
| 04 | | option validation (limits, reachability, collision, opening, interlocks); StrategyCell applies chosen parameters; nominal selector reproduces the fixed cycle exactly |
| 05 | | strategy experience: context, exact parameters, implementation versions, measured execution, local and episode outcomes; 6C seed partitions |
| **B** | | **Different gripping strategies** |
| 06 | | grip positions from the part's contact geometry (flat faces, L-shaped step, cylinder tangent lines); executed offsets measured |
| 07 | | grip orientations: wrist tilt 20-40 degrees and mirrored closing; 90-degree-turned grasp rejected (jaw gap, pad lean, opening) |
| 08 | | reproducible physical variations: mass, centre of mass, friction, starting yaw (hidden from controllers) |
| 09 | | grip comparison runner and matrix declared before execution |
| 09c | | post-fix grip matrix declared (grip-compare-2: the grip-compare-1 configurations, plus the yaw-aligned grip) |
| 10 | | grip results (docs/PHASE6C_GRIP.md): post-fix, outcomes differ by grip in 10/12 configurations (failures of specific grips); the reactive-v3 pick loses only on time (2 configurations, ~3 s) or a local step, never on completion or safety; grip-independent failures reported; paired-state test |
| **C** | | **Different transportation speeds** |
| 11 | | carrying speed levels tied to validated limits (careful, validated, brisk, fast) |
| 12 | | acceleration variants at the brisk and fast speeds (symmetric minimum-jerk: deceleration equals acceleration) |
| 13 | | carrying stability measurements: in-hand translation and rotation, finger-force range and drop, contact loss, tracking error |
| 14 | | transport comparison matrix declared before execution (6 carry options x 12 configurations, seeds disjoint from the grip matrix) |
| 15 | | transport results and integrity tests (docs/PHASE6C_TRANSPORT.md): the fast carry slips on every cylinder but saves ~9 s on billets and irregular parts; lift slip does not predict it; slower does not always win; reactive-v3 pick not among the best in 7/12 (4 on time); drop cannot be hidden; a recorded episode reproduces exactly |
| **D** | | **Different CNC insertion strategies** |
| 16 | | approach directions: door waypoint shifted 4 cm either side (diagonal entry), nearer the door, higher or lower above the seat (one commit with 17 and 18: shared parameters and route code) |
| 17 | | insertion angles: final descent tilted 10 or 20 degrees towards the open jaw side, part kept level |
| 18 | | waypoints through the existing planner: alignment height, staged descent (settle, re-measure, re-plan); backward route plan seat -> alignment -> above seat -> door, never replayed |
| 19 | | insertion comparison matrix declared (11 insertion options x 12 configurations, part and fixture varied: vise offset up to 10 mm, jaw friction 0.5-1.0) |
| 20 | | insertion tests: options executed as chosen (every move logged with the decision), clearance checks stay active near the jaws, no clamping or machining while the part is not seated |
| **E** | | **Conventional baseline** |
| 21 | | conventional selector: yaw-aligned grip when the part lies turned; carry speed from the measured lift slip (brisk up to 1 mm, careful above 2.5 mm); staged insertion when the held part is off level by more than 2 degrees; thresholds declared before any transport or insertion comparison |
| 22 | | in-episode adaptive conventional selector: a grasp that needed a retry, or a low finger force, caps the carry at the validated limits (and a retried grasp is inserted in stages); notes kept for the current episode only, never stored |
| 23 | | shared action availability: the cell generates and validates options before any selector sees them; nominal, conventional, adaptive and a stand-in memory selector receive identical offered, valid and rejected sets and context; a selector cannot pick outside them |
| 24 | | reactive-v3 frozen (strategy source digest; adaptive conventional selector on reactive-v2 recovery; v1 and v2 unchanged); named strategy controllers; engineering-gains matrix declared |
| **F** | | **Memory v3** |
| 25 | | retrieval by exact executed parameters (not option names), same choice point and part shape, weighted by similarity of controller-visible measurements available at that choice point |
| 26 | | outcome comparison per offered option: support, independent configurations, similarity, local success, completion, unsafe outcomes, time; conservative lower bound |
| 27 | | outdated experience: recorded under any other cell, options, parameters or validation version, it is set aside and counted, never used as evidence |
| 28 | | revised memory selection (structured, hybrid with same-shape backoff, disabled control) on top of the reactive-v3 pick: departs only for a more reliable option where the fallback failed in similar contexts, or a faster one at no loss, each on independent evidence; every decision explained; v1 and v2 memory controllers untouched |
| 28b | | memory selector revision 2 (pre-pilot, development data only): the faster-at-no-loss rule uses the bound on the option's own step and requires completion, local success and safety no worse, because whole-episode bounds were held below 0.6 by failures no option affects (carry-compare-1) |
| **G** | | **Memory experiments** |
| 29 | | alternative-action matrix analysis: per configuration the best option, the reactive-v3 pick recomputed from the recorded decision context, and the success, safety and time deltas; reports whether outcomes differ, whether the best depends on the configuration and whether the conventional pick is worse |
| 32a | | strategy experience store code (existing SQLite adapter, built once, read-only, fingerprinted; only 6c-development and 6c-population; pilot and reserved seeds refused) and runner support for memory selectors; written ahead of item 31 while runs were in progress, the population store itself follows in 32 |
| 33a | | coverage code (independent configurations per choice, shape and option; feature ranges; planned-cell check against the selectors' evidence threshold), written while the insertion comparison ran; the coverage validation itself follows in 33 |
| 04b | | validation/2: a grip is valid only if a loading route exists for the part held that way, for the closing direction the approach will use (found by the item 09 run) |
| 08b | | fix (post grip-compare-1): a starting-yaw variation turned the cell's designed orientation too (``CncCell`` takes the part's pose at start as the seating orientation), so turned parts were seated turned; ``varied_cell`` keeps the designed orientation |
| 07b | | grip orientation from the current measurement: a yaw-aligned grip turns the grasp to close across the faces of a part lying turned (offered when the measured turn is at least 1 degree; not for the round cylinder); available to every controller (added after grip-compare-1) |
| 18b | | fix (insertion probe, before any comparison): a low alignment waypoint is reached by correcting at the entry height and lowering straight down with the jaw contact allowance of the final descent; the diagonal move clipped the fixed jaw (0.5-0.7 mm) |
| 09b | | fix (shared, post grip-compare-1): expected finger width across a turned cylinder is its diameter; the box projection rejected sound grasps of cylinders turned a few degrees |
| 19r | | insertion-compare-1 results (132 episodes): staged insertion seated 9 / 12 first time against 4 / 12 nominal (8 / 8 billets and irregular parts), fewest recoveries, fastest; reactive-v3 pick not among the best in 7 / 12 (1 completion, 5 time, 1 local); no insertion option helps cylinders (clamp interlock); `docs/PHASE6C_INSERTION.md` |
| 24b | | strongest conventional baseline: tuned-v3 = reactive-v3 with always-staged insertion (the fixed rule insertion-compare-1 supports; grip and carry results support no fixed change); reactive-v3 sources unchanged (digest of the files it runs equals item 24), package digest re-frozen; engineering-2 matrix declared (tuned-v3 on the engineering-1 configurations) before engineering-1 results were read |
| 30 | | headroom across the three comparisons (384 episodes): reactive-v3 not among the best in 3 / 7 / 7 configurations (grip / carry / insertion), mostly on time; insertion headroom taken by the tuned rule; the plausible memory headroom is carry speed by shape; `docs/PHASE6C_HEADROOM.md` |
| 31 | | collection situations: carry brisk / fast / validated, insertion nominal / staged; structured retrieval finds few similar configurations when the fixture varies (recorded, retrieval not changed) |
| 32m | | population matrix declared (population-1: 150 episodes on 60 configurations of 6c-population seeds, part and fixture varied), before execution |
| 34 | | pilot declared before the population run finished and before the store existed: 30 fresh 6c-pilot configurations x 5 controllers (tuned-v3, reactive-v3, memory structured / hybrid / disabled), measures, paired analysis code and fixed interpretation; `docs/PHASE6C_PILOT.md` |
| 38 | | `cnc-phase6c` CLI, extending the existing per-phase pattern: run (resumable, --dry-run), table, headroom, build-store (refuses pilot and reserved seeds, never overwrites), coverage, pilot-report |
| 36 | | safety regression: memory ignores evidence for options not offered, never moves to an option that ended unsafe, does not alter its experience; the shared-action, carry-limit, insertion-clearance, recovery-safety and memory-supervision tests re-run |
| 24r | | engineering-1 and engineering-2 results (72 episodes): conventional = reactive-v3 (adaptation never triggered), 16 s faster than nominal at equal completion (11 / 18); tuned-v3 12 / 18, 12 recovery attempts against 36, never worse than reactive-v3; `docs/PHASE6C_ENGINEERING.md` |
| 32 | | population-1 run (150 episodes, frozen `9126d88`) and store built from it alone: 450 experiences, all 6c-population, fingerprint f1e01a1e...bf9d |
| 33 | | coverage: all 15 planned cells reach 3+ independent configurations (10-20 each); leave-one-out structured neighbours 3+ for 118 / 150 carry and 127 / 150 insertion experiences; recorded before pilot results were read |
| 35 | | pilot-6c (150 episodes): completed tuned 19, hybrid 19, structured 19, reactive / disabled 18 (identical), no unsafe; 26 memory-changed decisions: 15 improved, 9 fewer retries only, 2 same, 0 worse; against tuned-v3 hybrid better in 2 / 30 (carry 15-16 s), structured worse in 9 / 30 (time or retries); `docs/PHASE6C_PILOT.md` |

| 37 | | reproducibility: store rebuild gives the same fingerprint; memory-disabled-v3 = reactive-v3 on all 30 pilot configurations; 6 declared pilot episodes re-run from scratch, 6 / 6 identical |
| 39 | | docs: README status and roadmap (6C), frozen versions, reproduction, Phase 7 readiness |
| 40 | | final validation: memory-v3 freeze test (source digest, versions, store fingerprint); full pytest 994 passed, 1 skipped (91 % line coverage; strategy and memory.v3 92-100 %); ruff clean; mypy strict clean (169 files); wheel built and `cnc-phase6c` run from a clean install; every Phase 6C record in its declared partition, no reserved seed, no existing configuration changed; CI on 3.11 and 3.14 |

## Frozen versions

| Version | What | Fingerprint |
| --- | --- | --- |
| `reactive-v3` | strategy cell + adaptive conventional selector on reactive-v2 recovery | `tests/test_reactive_v3_frozen.py` (sources reactive-v3 runs: `135a084f…064d`) |
| `tuned-v3` | reactive-v3 with always-staged insertion | `tests/test_reactive_v3_frozen.py` (whole strategy package: `724dd9d5…b0e5b`) |
| `memory-structured-v3`, `memory-hybrid-v3`, `memory-disabled-v3` | `memory.v3` package, selector revision 2 | `tests/test_memory_v3_frozen.py` (`a770f97c…ba8c`) |
| `store-population-1` | Phase 6C strategy store, 450 experiences | `f1e01a1e2c7cf05635151e61947f5fb561fd465915cea0f96a4ba6583743bf9d` |
| reactive-v1/v2, memory v1/v2, population-1/2 | earlier phases | unchanged, their own tests |

Versions: parameters/3, options/6, validation/2, strategy-cell/3,
variations/2, strategy-compare/2, conventional/1, conventional-tuned/1,
memory-selector-v3/2, strategy-retrieval/2, strategy-store/1.

**Seed partitions** (disjoint, enforced by tests): 6c-development
6000-6199, 6c-population 6200-6599, 6c-pilot 6600-6799. The Phase 7
reserve (5000-5999) was never accessed in Phase 6C. Strategy stores accept
only 6c-development and 6c-population experience.

## Reproduction

Every run reads a declared matrix and resumes from its checkpoint.
`build-store` refuses to overwrite a store. Run them in this order:

```bash
cnc-phase6c run experiments/strategy_grip_6c_postfix.json --out results/strategy/grip-compare-2.jsonl
```

```bash
cnc-phase6c run experiments/strategy_carry_6c.json --out results/strategy/carry-compare-1.jsonl
```

```bash
cnc-phase6c run experiments/strategy_insertion_6c.json --out results/strategy/insertion-compare-1.jsonl
```

```bash
cnc-phase6c run experiments/strategy_engineering_6c.json --out results/strategy/engineering-1.jsonl
```

```bash
cnc-phase6c run experiments/strategy_engineering_6c_tuned.json --out results/strategy/engineering-2.jsonl
```

```bash
cnc-phase6c run experiments/strategy_population_6c.json --out results/strategy/population-1.jsonl
```

```bash
cnc-phase6c build-store --records results/strategy/population-1.jsonl --target results/strategy/store-population-1.sqlite
```

```bash
cnc-phase6c coverage results/strategy/store-population-1.sqlite --out results/strategy/store-population-1.coverage.json
```

```bash
cnc-phase6c run experiments/strategy_pilot_6c.json --out results/strategy/pilot-6c.jsonl
```

```bash
cnc-phase6c pilot-report results/strategy/pilot-6c.jsonl --out results/strategy/pilot-6c-report.json
```

`cnc-phase6c table` and `cnc-phase6c headroom <records> --nominal <option>`
produce the comparison tables.

**Reproducibility checks (item 37;** `cnc-phase6c reproduce experiments/strategy_pilot_6c.json results/strategy/pilot-6c.jsonl`**).**

- Rebuilding the store from the population records gives the same
  fingerprint (`f1e01a1e…bf9d`).
- In the pilot, memory-disabled-v3 and reactive-v3 made identical choices
  with identical outcomes and cycle times in all 30 configurations.
- A declared sample of pilot episodes (the first configuration of each
  part, for tuned-v3 and memory-hybrid-v3: 6 episodes) was re-run from
  scratch. Each re-run reproduced its recorded success, cycle time,
  recovery count, every choice, every memory decision and every
  experience id: 6 / 6 identical.
- Re-running the recorded carry episode billet 6147 reproduces it exactly
  (`test_strategy_transport.py`).

## Phase 7 readiness

**Ready to run.**

- Every controller, the memory selectors and the store are frozen and
  fingerprinted.
- The runners are declared, resumable and paired.
- The Phase 7 reserve has not been accessed.
- The pilot found no unsafe outcome and no decision that memory made
  worse.

**What Phase 6C changes for Phase 7.** Phase 6B found no headroom for
memory. Phase 6C finds some, and memory uses it:

- Against its own fallback (reactive-v3), memory improved 15 of the 26
  decisions it changed, only reduced retries in 9 and worsened none.
- Most of that gain is staged insertion, which a fixed rule set from
  development data (`tuned-v3`) also captures.
- Against `tuned-v3`, hybrid memory is ahead in 2 of 30 configurations.
  Those are 15-16 s faster carries on billets whose lift slip exceeded
  the conventional threshold, a choice no fixed rule makes. Structured
  memory is behind in 9 of 30 (time or retries).

**Recommendation for Phase 7.**

1. Compare **hybrid-v3 against tuned-v3** as the primary pair, with
   reactive-v3 and memory-disabled-v3 as controls.
2. The expected difference is small: about 1 in 15 configurations, by
   15 s, on billets. Detecting it needs 10-20 discordant pairs, which at
   the pilot's rate means roughly 150-300 paired configurations (at
   least 50 billets per arm), not tens.
3. Report completion, retries and time separately, as here.

**Blockers.** None in the software.

**Limitations.**

- Most remaining failures are cylinder seating at the clamp (9 of 10
  pilot cylinders under every controller) and output settling. No
  choice point addresses them, so they cap completion near two thirds
  whatever the controller.
- The pilot has 30 configurations, one seed each.
- The fixture's jaw friction is hidden from every controller.
- The fast carry was never chosen, and its value stays unmeasured in
  the pilot.
