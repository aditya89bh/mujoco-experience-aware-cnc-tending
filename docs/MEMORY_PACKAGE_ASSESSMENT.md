# robot-experience-memory: capability assessment

Phase 6 builds on [robot-experience-memory](https://github.com/aditya89bh/robot-experience-memory)
rather than rebuilding general-purpose memory infrastructure. This
assessment was made by reading and testing the code itself.

## Version and provenance

| | |
| --- | --- |
| Package | `robot-experience-memory` 0.2.0 (`pyproject.toml`) |
| Release tag | `v0.2.0` = commit `c476d5bf73e72facebfd7a65d4646007afb75880` |
| Default branch head at assessment | `98a7cda` ("Add v0.2.0 validation notes", documentation only after the tag) |
| Distribution | not on PyPI; installable from the Git tag |
| License | MIT (compatible with this repository's MIT code) |
| Python | `requires-python >= 3.11`. Its 218 tests pass on 3.11.18 and 3.13.18 here. CI checks 3.14 |
| Runtime dependency | `pydantic>=2.7,<3` only; ROS 2 support is optional and imported lazily |
| Typing | ships `py.typed` |

## Public interfaces

- **Models** (`robot_experience_memory.models`). These are frozen
  pydantic models that reject unknown fields. Each round-trips through
  JSON (`to_dict`, `to_json`, `from_dict`, `from_json`, `to_file`,
  `from_file`).
  - `StateSnapshot`: joint positions, pose and free-form `sensor_readings`.
  - `ActionRecord`: `action_type`, `command`, free-form `parameters` and
    `controller`.
  - `OutcomeRecord`: `success`, `summary`, `error_code` and numeric
    `metrics`.
  - `Metadata`: `robot_id`, `environment`, unique `tags` and `notes`.
  - `ExperienceRecord`: links the four records above by ID.
- **Stores** (`robot_experience_memory.store`). `MemoryStore` defines
  `put`, `get`, `put_many`, `get_many`, `list(filters, pagination)` and
  `query_by_*`. A complete experience is stored as an
  `ExperienceBundle`, which also carries a `stored_at` timestamp. Three
  backends implement it: `InMemoryStore`, `JSONLMemoryStore` and
  `SQLiteMemoryStore`, created with `StoreConfig` and
  `create_memory_store`. `ExperienceFilter` filters on IDs, robot,
  environment, operator, tag, success, action type and storage time.
- **Retrieval** (`robot_experience_memory.retrieval`). `RetrievalEngine`
  scores experiences deterministically. Its weighted similarity
  (`RetrievalWeights`) counts exact matches on action type, metadata,
  tags (Jaccard overlap) and outcome, plus a recency term. It returns
  per-match explanations and uses a query cache.
- **Recovery** (`robot_experience_memory.recovery`). `RecoveryEngine`
  suggests retry, fallback or escalation for one failed experience. It
  counts earlier failures and successes of the same `action_type` for
  the same robot, using `max_retries` and `escalation_threshold`.
  Helpers cover failure patterns, outcome clustering, temporal recovery
  chains and sequence scoring.
- **Recorder** (`robot_experience_memory.recorder`). `ExperienceRecorder`
  captures function calls and exceptions as bundles, with hooks.
- **Replay** and **ROS 2** adapters are not relevant to this simulator.

## Behaviour that matters here

- **Append-only.** A duplicate experience ID raises
  `DuplicateExperienceError`, and nothing can be updated in place.
  Outcomes that become known later, such as whether the whole episode
  completed, must be stored as separate linked records.
- **SQLite** writes each `put_many` batch atomically in one transaction.
  It uses the default rollback journal and the default 5 s lock timeout.
  Several processes can write, but they serialise on the lock.
- **JSONL** appends one line per bundle and indexes the whole file when
  the store opens. A single corrupt line makes opening fail with a
  validation error.
- **No physical similarity.** Retrieval compares only categorical
  fields: action type, robot, environment, operator, tags and success.
  Nothing numerical in `StateSnapshot` is compared.
- **No semantic retrieval.** There are no text embeddings or lexical
  scoring of summaries, and no vector store.
- **Recovery suggestions** are keyed only on action type and robot. They
  cannot tell two situations apart by their physical context. The
  outcome is a single success flag, with no levels for verification,
  task resumption or manufacturing completion.

## Reuse decision

| Need | Reused from the package | Implemented here |
| --- | --- | --- |
| Experience persistence | the models, the `ExperienceBundle` container and the store backends (SQLite by default, JSONL, in-memory), with their duplicate protection | mapping CNC experiences onto the bundle, read-only access, store roles, fingerprints |
| Record identity | ID fields and validation; the generator is not used | deterministic IDs derived from the episode, attempt and configuration, so records can be reproduced and duplicates detected |
| Coarse filtering | `ExperienceFilter` (action type, success, tags) pushed down into the store | |
| Physical context similarity | none: the package has none | normalised feature extraction and weighted distance |
| Hard compatibility | none | stage, condition, part-type, machine-state and parameter-bound filters |
| Outcome-aware ranking, negative evidence, abstention | the package's retry, fallback and escalate rules are too coarse (keyed on action type and robot) and are not used for decisions | evidence-weighted ranking over compatible, similar experiences |
| Semantic retrieval | none | deterministic lexical retrieval (term-frequency cosine), labelled as lexical |
| Recovery decision | the package's `RecoveryEngine` is not used | memory policies implementing the existing `RecoveryPolicy` interface |

## Proposed upstream improvements (not made: separate authorisation)

1. Publish releases to PyPI, or attach built wheels to releases.
2. Add an outcome-amendment record type, or an "annotations" table, for
   append-only stores.
3. Add numeric state similarity hooks to `RetrievalEngine`.
4. Make the JSONL loader skip and report corrupt lines rather than
   refusing to open the store.
5. Enable WAL mode and a configurable busy timeout in `SQLiteMemoryStore`.
6. Add an explicit read-only store mode.
