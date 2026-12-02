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
