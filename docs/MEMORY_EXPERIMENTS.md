# Phase 6 memory experiments

These are **engineering experiments**: they check that the memory
infrastructure and the two memory controllers work end to end on real
recovery decisions. They are **not** the definitive comparison of the
controllers, which Phase 7 will run on reserved evaluation seeds.
Sample sizes are small and nothing here is evidence for or against the
research hypothesis beyond what is stated.

## Memory corpus: population-1

The corpus is described in
[`data/memory_population_manifest.json`](data/memory_population_manifest.json)
and diagnosed in
[`data/memory_population_diagnostics.json`](data/memory_population_diagnostics.json).

- **Episodes:** 288 on population seeds 1001-1003, all 16 scenarios at
  every severity on all three parts. Half used reactive-v1 and half the
  bounded exploratory policy. They ran from commit `258c2f3`.
- **Experiences:** 363 recovery attempts:
  - 195 verified;
  - 81 completed but not verified;
  - 36 attempted;
  - 51 refused by the safety supervisor.
- **Episode records:** 288 (172 completed, 102 safe stops, 14 unsafe
  stops).
- **Context groups:** 21 groups of stage, observed condition and part.
  Only **9** hold executed evidence about more than one action:
  - measuring the fixture vs reseating;
  - stabilising vs regrasping;
  - the two re-entry heights.

  Elsewhere the reactive candidate generator offers a single action, so
  memory can at most decide to stop trying it.
- **Persistent faults leave no evidence.** Weak clamps and blocked doors
  are refused by the interlocks before any retry runs. They appear only
  as refusals and escalations, which carry no evidence about effect.
- **Twin episodes.** Reactive and exploratory episodes ran on identical
  conditions, so the first decision of each pair has an identical
  before-state (median nearest-neighbour similarity 1.0). The corpus
  therefore contains less independent evidence than its size suggests.

## Validation experiment: validation-1

The matrix is
[`experiments/memory_validation.json`](../experiments/memory_validation.json),
committed in `12a9548` before any of its episodes ran. It has 170
episodes on validation seeds 2001-2004 and was run from commit `12a9548`
with frozen, read-only stores. Episode records (compacted, with the
analysis verified identical) are in
[`data/memory_validation_episodes.jsonl`](data/memory_validation_episodes.jsonl).

### Retrieval (item 54)

The full retrieval report is in
[`data/memory_validation_retrieval.json`](data/memory_validation_retrieval.json).
Relevance is defined by explicit criteria:
- the experience passed the hard compatibility filter (same stage,
  observed condition, part control, machine state and part type, an
  offered action, valid parameters);
- its contextual similarity is at least 0.5.

Scenario identity is never used.

| | structured-memory | hybrid-memory |
| --- | --- | --- |
| Policy decisions (60 episodes each) | 81 | 81 |
| ... only stopping on offer / memory empty | 14 / 11 | 14 / 11 |
| ... with retrieval | 56 | 56 |
| Compatible experiences per retrieval (median) | 4 | 4 |
| Admitted (similarity >= 0.5, median) | 2 | 2 |
| Retrievals with at least one relevant experience | 59 % | 73 % |
| Top similarity (median, min-max) | 0.89 (0.56-1.00) | 0.93 (0.60-1.00) |
| Verdicts: recommend / discourage / insufficient / none | 5 / 1 / 15 / 60 | 3 / 1 / 22 / 55 |
| Abstention rate (all decisions) | 93 % | 95 % |
| Decisions that changed the reactive order | 1 | 1 |
| Incompatible recommendations | 0 | 0 |
| Retrieval latency, median / p95 / max | 1.3 / 2.1 / 5.7 ms | 2.2 / 7.3 / 14.9 ms |

Observations:
- **Memory almost always abstained.** Most "none" verdicts were
  compatible experiences that fell below the 0.5 similarity threshold.
  The states on the new validation seeds differ physically from the
  population seeds by more than the fixed physical scales tolerate.
  Fewer cases had no compatible experience at all: a blocked re-entry,
  a seating failure, a clamp failure.
  This is the "sparse coverage" limitation, measured. The threshold and
  scales were not tuned on these results.
- **Recommendations mostly agreed with the reactive order.** All 5
  (structured) and 3 (hybrid) recommendations named the action the
  reactive policy already offered first: measuring the fixture before
  reseating, reseating, or waiting out a machining hold. They therefore
  changed nothing.
- **Hybrid retrieval admitted more evidence** (73 % vs 59 % of
  retrievals had a relevant experience), but it made fewer
  recommendations. The lexical and tag scores raise the fused
  similarity of physically similar records, yet the extra evidence was
  too mixed to recommend.
- **Latency is negligible:** milliseconds against recovery actions that
  take seconds of simulated time.

### Physical recovery (item 55)

The full report is in
[`data/memory_validation_physical.json`](data/memory_validation_physical.json).

| Set (episodes per controller) | reactive-v1 | structured-memory | hybrid-memory |
| --- | --- | --- | --- |
| V_observed (40): completed / safe stop / unsafe stop | 15 / 21 / 4 | 15 / 21 / 4 | 15 / 21 / 4 |
| V_unseen_severity (10) | 2 / 7 / 1 | 2 / 7 / 1 | 2 / 7 / 1 |
| V_empty (10, memory controllers only) | - | 6 / 3 / 1 | 6 / 3 / 1 |
| Recovery actions executed, V_observed | 52 | 51 | 51 |

In the paired comparison (V_observed, 40 pairs), the executed actions
differed in **one** condition, F05 high on the irregular part:
- the reactive controller retried the grasp twice, then escalated;
- both memory controllers retried once, then escalated. Memory had
  well-supported evidence that the grasp retry fails in this situation
  (28 failures in 28 attempts on the irregular part in the population).

The terminal outcome was the same safe stop, reached 0.3 s sooner with
one fewer recovery action. No condition was completed by one controller
and not the other (McNemar p = 1.0), and unsafe stops were identical
(4 vs 4, 1 vs 1). With an empty store, both memory controllers
reproduced reactive decisions in every decision, as designed.

**What this shows:**
- **Mechanics work.** The memory controllers make real, traced, safe
  decisions from a real corpus. Abstention and fallback work. Negative
  evidence can shorten a hopeless recovery.
- **No measurable benefit, no harm.** In this small validation set,
  memory produced no measurable improvement in manufacturing completion
  and no degradation. This is a valid, preliminary result, mostly
  explained by the limitations above.

### Limitations investigated

| Limitation | Found? |
| --- | --- |
| Insufficient experience diversity | **Yes**: 9 of 21 context groups have alternatives; persistent faults leave no effect evidence |
| Sparse coverage of rare conditions | **Yes**: most validation retrievals fell below the similarity threshold |
| Retrieval of physically incompatible experiences | No: 0 incompatible recommendations (hard filter) |
| Negative transfer between geometries | Not observed (cross-shape retrieval is off by default) |
| Overfitting to historical configurations | Not measurable at this size |
| Excessive fallback to reactive rules | **Yes**: 93-95 % abstention |
| Retrieval overhead exceeding benefits | No: milliseconds |
| Repeated retrieval of unsuccessful actions | No: negative evidence shortened the one hopeless retry sequence |
| Structured vs semantic conflicts | Hybrid admits more evidence but recommends less; no conflicting recommendation observed |
| Schema incompatibility after controller changes | Guarded: unknown schema versions are skipped and reported |

### What would have to change for memory to matter (input to Phase 7)

None of these changes was made in Phase 6.
- **A corpus with real alternatives.** That means more exploratory
  population on the 9 alternative groups, or more candidate actions in
  the shared generator. The latter is a reactive-v2 decision that must
  also benefit the baseline.
- **Similarity calibrated for cross-seed variation.** Phase 7 can select
  a versioned retrieval configuration on the validation partition, which
  the protocol allows. It must never be selected on evaluation seeds.
- **Independent population episodes** instead of reactive/explore twins
  on identical conditions.
