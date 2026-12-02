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
| 57 | | memory CLI (`cnc-memory`; memory controllers in `cnc-failures`) |
| 58 | | experience-memory documentation |
| 59 | | memory-aware demonstrations (6 real runs, 5 videos outside Git; two clearly labelled handcrafted fixture stores) |
