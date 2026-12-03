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
