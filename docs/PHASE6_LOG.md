# Phase 6 development log

Phase 6 adds persistent experience memory and memory-informed recovery
policies in a 60-item commit map (milestones A-J), one commit per item.

## Preflight (at `88a583c`)

- **Repository:** local and remote HEAD were both `88a583c`, the
  working tree was clean, and there were no concurrent remote changes.
  The history held 157 commits.
- **Phase 5 CI:** run 46832481038 succeeded on Python 3.11 and 3.14.
- **Baseline:** the `reactive-v1` source digest test passes. `src/` is
  identical to `db95ea9`, and `experiments/benchmark_recovery.json` was
  last changed in `763b2f4`.
- **Tag:** `reactive-baseline-v1` was created locally at `88a583c`.
  Pushing it was refused by this session's git proxy (HTTP 403), so it
  is not on the remote. It can be pushed from a machine with tag rights:
  `git push origin reactive-baseline-v1`.
- **Git identity:** repository-local Aditya identity, signing off. The
  global configuration was not modified.

## Commit map

| # | Commit | Change |
| --- | --- | --- |
| **A** | | **Existing memory repository integration** |
| 01 | `8f1b201` | external memory package capability assessment |
| 02 | `1b0e448` | dependency integration and version pinning |
| 03 | `3483283` | simulator-independent memory port |
| 04 | `394d180` | external memory adapter |
| 05 | `4d118bb` | memory configuration |
| 06 | `84b58d9` | memory integration tests |
| **B** | | **Robotic experience schemas** |
| 07 | `5e81ac5` | experience identity and versioning |
| 08 | `4c4b113` | pre-recovery observation snapshot (adds part yaw, part shape and TCP yaw to `Observation`) |
| 09 | `0399d09` | recovery action representation |
| 10 | `6a7e27d` | post-recovery observation snapshot and comparison |
| 11 | `21930d9` | recovery experience outcome schema |
| 12 | `0da3a49` | experience validation and serialization |
| **C** | | **Physical context representation** |
| 13 | `f905a7c` | robot-state feature extraction |
| 14 | `406a1bd` | workpiece-state feature extraction |
| 15 | `1f5db54` | contact and grasp features |
| 16 | `dd70f1c` | machine and fixture features (adds the machine's seating measurement and machining progress to `Observation`) |
| 17 | `0504ad7` | context normalisation (fixed physical scales; fitting restricted to development and population data) |
| 18 | `b6d653a` | physical feature validation |
| **D** | | **Experience recording and persistence** |
| 19 | `c20c379` | recovery lifecycle recording hooks |
| 20 | `4653fb3` | verified outcome finalisation (episode outcome as a linked record) |
| 21 | `3b89da5` | successful experience recording |
| 22 | `a1995dc` | unsuccessful experience recording |
| 23 | `7bc6c6d` | persistent storage isolation |
| 24 | `2b3671c` | recording reliability and persistence tests |
| **E** | | **Contextual similarity and retrieval** |
| 25 | `391a916` | retrieval query representation |
| 26 | `0dfade8` | compatibility filtering |
| 27 | `2c29c40` | numerical physical-state similarity |
| 28 | `47a9025` | categorical and contextual similarity |
| 29 | `a68b9a4` | outcome-aware retrieval ranking |
| 30 | `26fd9ee` | negative experience handling |
| 31 | `a2da701` | retrieval confidence and abstention |
| 32 | `f851488` | retrieval correctness and performance tests (adds a feature-caching experience index) |
| **F** | | **Structured-memory recovery policy** |
| 33 | `45fd4c1` | structured-memory policy (registered as `structured-memory`) |
| 34 | `9a5f795` | experience-to-action translation |
| 35 | `f75d3c9` | contextual action-parameter adaptation (validated re-entry heights only; other parameters are not exposed by the shared primitives) |
| 36 | `0f93081` | structured-memory fallback |
| 37 | `8ac9372` | structured-memory decision trace |
| 38 | `efabaed` | structured-memory policy integration tests |
| **G** | | **Hybrid-memory recovery policy** |
| 39 | `18922a2` | hybrid retrieval architecture (reuses the upstream tag score) |
| 40 | `ce33816` | experience semantic (text) representation |
| 41 | `3a466fc` | lexical retrieval adapter (TF-IDF cosine; labelled lexical, not learned embeddings) |
| 42 | `a2b7a50` | hybrid score fusion (physical-similarity floor) |
| 43 | `882b833` | hybrid-memory policy (registered as `hybrid-memory`) |
| 44 | `d8fe35b` | hybrid retrieval and policy tests |
| **H** | | **Safety, fairness and information leakage** |
| 45 | `29f7297` | shared recovery-action capability audit; F08 extraction gap analysed; reactive-v2 not introduced (see SHARED_CAPABILITIES.md) |
| 46 | `ade37b1` | memory safety supervisor integration |
| 47 | `99215d8` | ground-truth leakage prevention tests |
| 48 | `fe44bd0` | training and evaluation isolation (seed partitions and provenance) |
| 49 | `795aed9` | adversarial memory safety tests (a claimed success with an unsafe after-state no longer counts) |
| **I** | | **Memory-specific experiments** |
| 50 | `258c2f3` | memory population protocol (reactive-v1 plus bounded exploration, declared matrix) |
| 51 | `10958bb` | memory dataset manifest (288 population episodes, 363 experiences; stores kept out of Git) |
| 52 | `7fa42b7` | memory inspection and diagnostics; corrected the success rule for preparatory steps (measure, stabilise), crediting the recovery they enable |
| 53 | `12a9548` | predeclared memory development-validation matrix (170 episodes on validation seeds) |
| 54 | `31de78e` | memory retrieval evaluation (validation-1) |
| 55 | `4a3a873` | memory-enabled physical recovery experiments (validation-1, paired) |
| 56 | `77865ce` | memory lifecycle and reproducibility validation |
| **J** | | **CLI, documentation and release** |
| 57 | `a4bebcf` | memory CLI (`cnc-memory`; memory controllers in `cnc-failures`) |
| 58 | `b561617` | experience-memory documentation |
| 59 | `f1bbc55` | memory-aware demonstrations (6 real runs, 5 videos outside Git; two clearly labelled handcrafted fixture stores) |
| 60 | release commit | README, plan, architecture, this log, frozen memory release `phase6-memory-v1`, regression and packaging validation |

Items were committed in map order. Items 52-58 were written while the
population and validation runs used the CPU, and were committed in
order once their data existed. No item was consolidated, omitted or
split.

## Deviations, corrections and findings

- **Baseline tag.** `reactive-baseline-v1` exists only locally at
  `88a583c`. This session's git proxy refused tag pushes (HTTP 403).
- **reactive-v2 not introduced (item 45).** Closing the F08 extraction
  gap needs a classification rule, a candidate, a raised-exit primitive
  and its dispatch, all inside the frozen package. The gap is identical
  for every controller. The full reasoning is in
  [SHARED_CAPABILITIES.md](SHARED_CAPABILITIES.md).
- **Observation fields (items 08 and 16).** `Observation` gained the
  part yaw, the configured part shape, the TCP yaw, the machine's own
  seating error and the machining progress. These are measured values,
  read only by memory. The reactive-v1 digest is unchanged.
- **Injected object names.** Contact reports name the injected
  geometry (`fault_obstacle` and others). Memory records replace these
  names with `unknown_object`.
- **Unsafe "successes" (item 49).** A record claiming success with an
  unsafe after-state is never counted as a success.
- **Preparatory steps (item 52).** The population diagnostics showed
  that fixture measurement and stabilisation were always scored as
  failures, because they never resume the task themselves. Memory would
  have skipped measuring, and would have escalated instead of
  stabilising a slipping billet whose regrasp then succeeds (4 of 6).
  A preparatory step now succeeds when it is verified, or when the
  recovery it enabled at the same stage of the same episode succeeds.
  This is a correction of meaning, not tuning: no threshold or weight
  was changed on any data.
- **No tuning on validation results.** The 0.5 similarity threshold,
  the physical scales and the fusion weights are unchanged since they
  were declared.

## Experiments

These are engineering experiments, described in
[MEMORY_EXPERIMENTS.md](MEMORY_EXPERIMENTS.md).

- **population-1.**
  - 288 episodes from `258c2f3`: reactive-v1 and bounded exploration on
    seeds 1001-1003.
  - 363 experiences: 195 verified, 81 completed, 36 attempted, 51
    refused.
  - 288 episode records, store fingerprint `d113f745…`.
  - 9 of 21 context groups hold alternatives.
- **validation-1.**
  - 170 episodes from `12a9548`, on seeds 2001-2004, with frozen stores.
  - Memory abstained in 93-95 % of decisions and made 0 incompatible
    recommendations.
  - It changed one of 40 paired decisions, ending a hopeless grasp retry
    one attempt sooner with the same safe stop.
  - Completions and unsafe stops were identical to reactive-v1.
  - Retrieval latency: 1-2 ms median.

## Phase 7 readiness

- **Frozen controllers.**
  - `reactive-v1`: recovery source digest pinned by
    `tests/test_recovery_baseline_frozen.py`.
  - `structured-memory-v1` and `hybrid-memory-v1`: memory source digest
    and all component versions pinned by
    `tests/test_memory_release_frozen.py`. The components are schema
    `cnc-experience/1`, `features/1`, `physical-scales/1`, weights `v1`,
    `text/1`, `lexical-tfidf/1` and `fusion/1`.
- **Frozen memory dataset.** `population-1` (manifest
  `docs/data/memory_population_manifest.json`, fingerprint `d113f745…`).
  It is regenerated deterministically by
  `cnc-memory --populate experiments/memory_population.json`, as checked
  in `tests/test_memory_lifecycle.py`.
- **Benchmark interfaces.**
  - `analysis.memory_benchmark` runs declared matrices for any of the
    four controllers, with per-set frozen stores, resumable checkpoints
    and decision traces.
  - `analysis.memory_report` reports paired outcomes and retrieval.
- **Runner generalisations still needed.**
  - The Phase 5 paired analysis (`analysis.recovery_benchmark.analyse`)
    still pairs only `fixed` and `reactive`. Phase 7 needs pairwise
    comparisons of each memory controller against reactive-v1, with
    Wilson intervals and exact McNemar tests (`memory_report` already
    does this for validation sets).
  - It also needs a "fixed" controller in the memory runner.
- **Remaining fairness concerns.**
  - The F08 extraction gap affects all controllers equally.
  - The memory controllers cannot add actions, so their possible
    benefit is bounded by the reactive candidate set.
  - A reactive-v2 with more candidates would need its own baseline
    benchmark.
- **Pilot estimates.**
  - At validation-1 rates, memory changed 1 decision in 40 conditions
    and no outcome. Detecting a completion difference of 5 percentage
    points by exact McNemar needs on the order of hundreds of
    *discordant* pairs.
  - With so few discordant pairs, a 144-condition set like Phase 5's
    would very likely show no difference. Phase 7 should report effect
    sizes with exact intervals, and pre-declare that a null result is
    expected unless the corpus changes.
- **Suggested configurations.**
  - The four controllers on the Phase 5 matrix shape, on evaluation
    seeds 5001-5005 with all three parts, using the frozen population-1
    store, read-only.
  - Optionally a second, pre-declared population with independent
    (non-twin) episodes and more exploration in the 9 alternative
    groups, evaluated as a separate memory configuration.
- **Statistical methods.**
  - Paired exact McNemar per memory controller against reactive-v1.
  - Wilson intervals for rates.
  - Paired differences in recovery actions and cycle time.
  - Unsafe terminations must not increase.
  - No significance claims without the declared test.
- **Engineering blockers.** None for running Phase 7. Optional:
  reactive-v2 (F08), and a validation-partition selection of a
  `v2` retrieval configuration (scales and threshold).

## Release validation

- **Tests:** 801 passed and 1 skipped, with 94 % line coverage (memory
  package 79-100 % per module). This was the full suite including the
  release freeze tests, on the release tree.
- **Ruff and mypy (strict):** clean on 115 source files.
- **Package:** the wheel declares the pinned dependencies (MuJoCo 4.0.1,
  NumPy, pydantic 2.14.4, robot-experience-memory at `c476d5b`). It
  installed with all dependencies into a fresh Python 3.11.18
  environment. From outside the repository the installed tools ran
  successfully:
  - `cnc-memory --inspect`, which reproduced the population fingerprint;
  - `cnc-memory --report`;
  - `cnc-failures --list`;
  - a full `hybrid-memory` episode, which made the same decision as on
    Python 3.13.
- **CI:** every Phase 6 milestone push that completed passed on Python
  3.11 and 3.14, which confirms the external dependency installs on
  3.14.
- **Frozen baseline:** the `reactive-v1` digest is unchanged. The
  recovery package is identical to `db95ea9` except for the controller
  registry, which the digest excludes.
- **Provenance:** every population experience is `partition:
  population`; validation used seeds 2001-2004 only. No evaluation seed
  (5000-5999) was used anywhere in Phase 6.
