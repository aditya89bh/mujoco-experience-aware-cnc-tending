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
| 15 | `a712336` | geometry- and symmetry-aware similarity (geometry/2) |
| 16 | `371e0ee` | normalisation and weight calibration harness; calibration matrices declared |
| 17 | `2ac5e6e` | threshold and abstention calibration (hard filters unchanged) |
| **D** | | **Decision quality** |
| 19 | `b5bfd73` | contextual action-outcome aggregation over independent units |
| 20 | `221eb70` | evidence-aware ranking with conservative estimators |
| 21 | `fd85c15` | negative experience and retry optimisation |
| **E** | | **Shared engineering** |
| 24 | `bcc80a6` | F08 extraction-gap analysis |
| 22 | `b01ff1b` | parameter recommendations on the shared v2 grid |
| 25 | `beb9650` | shared extraction re-planning (recovery/v2, reactive-v2, v2 coordinator) |
| 26 | `be9022b` | F02 irregular grasp analysis; v2 retry candidate check (code in 25) |
| 23 | `7692f9c` | structured-memory-v2 and hybrid-memory-v2 (lexical plus structured) |
| 27 | `68f8569` | reactive-v2 frozen; fairness of the v2 comparison |
| 12b | | population-2 executed: store, pairing integrity, dataset comparison |
| 18 | `90560d7` | retrieval calibration evaluation on held-out 6B data |
| **F** | | **Pilot and release** |
| 28 | `75307f6` | pilot matrix declared before execution |
| 29 | `3426540` | pilot executed (pre-declared result) |
| 29a | | post-remediation: stale-capability evidence excluded (v2r), matrix declared |
| 29b | | post-remediation pilot executed and analysed (exploratory) |
