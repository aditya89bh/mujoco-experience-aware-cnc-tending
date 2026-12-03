# Phase 6B development log

Phase 6B studies experience quality, action diversity and retrieval
calibration in a 30-item commit map (milestones A-F). The original
Phase 6 results, controllers (fixed, reactive-v1, structured-memory-v1,
hybrid-memory-v1), memory store `population-1` and seed partitions are
preserved; anything revised is versioned separately (`memory/v2`,
`recovery/v2`), outside the frozen source digests.

## Preflight (at `8d7e3b4`)

- **Repository:** local HEAD equals the remote, with 221 commits and a
  clean tree.
- **Identity:** repository-local Aditya identity, with signing off and
  attribution disabled.
- **Fingerprints:** the `reactive-v1` and `phase6-memory-v1` tests pass.
- **CI:** the release and the visualisation commits passed.
- **Tags:** `reactive-baseline-v1` points at `88a583c` and
  `phase6-memory-v1` at `d40f46c`, both verified. Pushing them was
  refused again by this session's git proxy (HTTP 403); they remain
  local.

## Commit map

| # | Commit | Change |
| --- | --- | --- |
| **A** | | **Experience coverage and decision diagnostics** |
| 01 | `ebb62e7` | experience-corpus coverage analysis |
| 02 | `68eaef6` | action-selection opportunity analysis |
| 03 | `ad6b9e8` | abstention root-cause diagnostics (original decisions reproduced exactly) |
| 04 | `356ed73` | physical feature contribution analysis (population data only) |
| 05 | `64177c5` | experience-quality improvement plan and declared exploration protocol |
| **B** | | **Safe alternative-action exploration** |
| 06 | `b7af9c5` | alternative-action exploration interface |
| 07 | `e327bea` | reproducible exploration scheduling and Phase 6B partitions |
| 08 | `86644e4` | paired alternative-action experiment design (re-simulated branches, equivalence checks) |
| 09 | `bfe36bd` | safe action-parameter exploration (shared 7.5 cm re-entry height; other parameters need new primitives, documented) |
| 10 | `eba4308` | experience collection budgets and coverage-driven stopping |
| 11 | `06d5c1e` | experience deduplication and independence accounting |
| 12 | `8ab6aea` | expanded memory-population matrix and runner (declared before execution) |
| **C** | | **Context similarity calibration** |
| 13 | `5ef365c` | stage-dependent feature relevance (features/2) |
| 14 | `2715323` | relative physical-state representation (representation/2) |
| 15 | `a712336` + `371e0ee` | geometry- and symmetry-aware similarity (geometry/2) |
| 16 | `2ac5e6e` | normalisation and weight calibration harness; calibration matrices declared |
| 17 | `90560d7` | threshold and abstention calibration (hard filters unchanged) |
| **D** | | **Decision quality** |
| 19 | `b5bfd73` | contextual action-outcome aggregation over independent units |
| 20 | `221eb70` | evidence-aware ranking with conservative estimators |
| 21 | `fd85c15` | negative experience and retry optimisation |
| **E** | | **Shared engineering** |
| 24 | `b01ff1b` | F08 extraction-gap analysis |
| 22 | `7692f9c` | parameter recommendations on the shared v2 grid |
| 25 | `bcc80a6` | shared extraction re-planning (recovery/v2, reactive-v2, v2 coordinator) |
| 26 | `beb9650` | F02 irregular grasp analysis; v2 retry candidate check (code in 25) |
| 23 | `be9022b` | structured-memory-v2 and hybrid-memory-v2 (lexical plus structured) |
| 27 | `68f8569` | reactive-v2 frozen; fairness of the v2 comparison |
| 12b | `75307f6` | population-2 executed: store, pairing integrity, dataset comparison |
| 18 | `3426540` | retrieval calibration evaluation on held-out 6B data |
| **F** | | **Pilot and release** |
| 28 | `88e1b10` | pilot matrix declared before execution |
| 29 | `b39f6d5` | pilot executed (pre-declared result) |
| 29a | `335e2a2` | post-remediation: stale-capability evidence excluded (v2r), matrix declared |
| 29b | `2fa2393` | post-remediation pilot executed and analysed (exploratory) |
| 30 | | release validation and freeze: memory v2 frozen, `cnc-phase6b`, documentation, full regression, Phase 7 readiness verdict |

### Deviations from the declared order

**Order.** The items were committed in this order: 19-21, 24, 22, 25,
26, 23, 27, 12b, 18, 28, 29, 29a, 29b, 30.

- **Items 24-26 before 23.** The engineering analyses came before the
  v2 memory controllers, because the controllers had to sit on the
  repaired `reactive-v2`.
- **Item 12 split.** It was split into the declared matrix (12) and the
  executed store with its comparison (12b).
- **Item 18 after 12b.** The calibration evaluation came after 12b,
  because it is scored against population-2.
- **Item 29 split.** It was split into the pre-declared result (29), a
  labelled remediation (29a) and an exploratory post-remediation run
  (29b).
- **Extra commit `371e0ee`.** It fixes a test committed with item 15.

**Hashes.** An earlier version of this table filled hashes sequentially
and mis-assigned rows 16-29. They are corrected above.

**Item 30 cleanup.** Item 30 also:

- removed unreachable code after a `return` in `memory/v2/evidence.py`;
- moved three constants in `memory/v2/policies.py`.

Neither changes behaviour. The pilot and calibration outputs were
re-derived from the stored records by the new `cnc-phase6b` analysis
commands and match the committed files exactly. Both changes were made
before the memory v2 freeze digest was taken.

## Frozen versions

| Version | What | Fingerprint |
| --- | --- | --- |
| `reactive-v1` | Phase 5 baseline | `tests/test_recovery_baseline_frozen.py` |
| `structured-memory-v1`, `hybrid-memory-v1` | Phase 6 memory | `tests/test_memory_release_frozen.py` |
| `population-1-frozen` | Phase 6 store | sha256 prefix `60f9d9a90a7ae31f` |
| `reactive-v2` | v1 plus shared extraction re-planning, grasp-retry check, v2 re-entry grid | `tests/test_recovery_v2_frozen.py` |
| `structured-memory-v2`, `hybrid-memory-v2` (+ `v2r`) | Phase 6B memory | `tests/test_memory_v2_frozen.py` |
| `retrieval-v2` | calibrated retrieval (`docs/data/phase6b_retrieval_v2.json`) | `tests/test_memory_v2_frozen.py` |
| `population-2` | Phase 6B store | sha256 prefix `a0717b77a572ef91` |

**Seed partitions.** All partitions are disjoint, and tests enforce
this:

| Partition | Seeds |
| --- | --- |
| Phase 6 | 0-99, 1000-2999 |
| retired | 100-399 |
| 6b-development | 3000-3099 |
| 6b-population | 3100-3499 |
| 6b-calibration | 3500-3699 |
| 6b-pilot | 3700-3899 |
| Phase 7, reserved and untouched | 5000-5999 |

## Reproduction

Every command reads a declared matrix and writes a resumable checkpoint.
Stores are opened read-only. The exception is `build-store`, which
refuses to overwrite an existing store. Run them in this order:

```bash
cnc-phase6b populate experiments/memory_population_6b.json --out results/memory/population-2.jsonl
```

```bash
cnc-phase6b build-store --base results/memory/population-1-frozen.sqlite --records results/memory/population-2.jsonl --target results/memory/population-2.sqlite
```

```bash
cnc-phase6b calibration-run tuning
```

```bash
cnc-phase6b calibration-run held_out
```

```bash
cnc-phase6b calibrate --out-dir results/memory
```

```bash
cnc-phase6b pilot experiments/memory_pilot_6b.json --out results/memory/pilot-6b.jsonl
```

```bash
cnc-phase6b pilot experiments/memory_pilot_6b_remediation.json --out results/memory/pilot-6b-remediation.jsonl
```

```bash
cnc-phase6b pilot-report results/memory/pilot-6b.jsonl --out results/memory/pilot-6b-report.json
```

**What the pilot uses.** It uses the committed
`docs/data/phase6b_retrieval_v2.json` by default.
`cnc-phase6b calibrate` writes its own copy under `--out-dir`, and
running it against the committed stores and records reproduces the
committed file exactly.

## Phase 7 readiness verdict: RESEARCH LIMITATION

**The Phase 7 infrastructure is ready.**

- Every controller version, store and retrieval configuration is
  frozen and fingerprinted.
- The runners are declared, resumable and paired.
- The Phase 7 partition (5000-5999) has never been accessed.
- The full regression passes.

Nothing blocks *running* Phase 7.

**But Phase 6B found no headroom for memory on this action space.**
That is a research limitation, not a defect to fix before Phase 7.

1. **The oracle analysis.** It covers 29 calibration decisions, each
   with every option branched from an identical state.
   - In none of them was the reactive default worse than the best
     alternative.
   - In 22 of them the default was strictly better locally.
   - Every option led to the same episode outcome.
2. **The pilot.** v2 memory improved no outcome. After remediation, the
   structured controller equals `reactive-v2` and the hybrid controller
   is one harm worse.
3. **All measured gains are shared engineering.** They went from 8 to
   14 of 20 completions, and every v2 controller has them.

**What a Phase 7 run of the current four controllers would measure.**
The expected result is equivalence: memory equal to its reactive
baseline, or slightly worse for hybrid. It would not measure a memory
benefit. A Phase 7 that is meant to test whether memory *can* help
needs a richer action space first: for example, alternative grasp
poses, speeds or approach directions, where the reactive order is not
already optimal.

**If Phase 7 proceeds as planned, it should fix these choices in
advance.**

- **Baselines.** Use `reactive-v2` as the reactive baseline for v2
  memory, and keep `reactive-v1` only for continuity.
- **Memory arms.** Pre-declare whether the memory arms are v2 or v2r,
  and report the other as secondary.
- **Configuration count.** Use at least 100 independent configurations.
  The pilot's 20 configurations (one seed each) cannot separate effects
  of 1-2 episodes.

**Remaining fairness concerns.**

- **Evidence without capability tags.** Population evidence carries no
  capability-version tag. v2r therefore excludes every grasp-retry
  experience; future recording should tag the capability version.
- **Hybrid's lexical component.** It harmed one F10 case, and was not
  re-tuned after the pilot.
- **The F06 medium drop.** It is scenario-inherent: every controller
  dropped the part during transport before any recovery could act.
- **The calibration objective rewards caution.** The selected
  thresholds abstain more (coverage 0.33). That was the declared rule,
  not tuning toward lower abstention.
