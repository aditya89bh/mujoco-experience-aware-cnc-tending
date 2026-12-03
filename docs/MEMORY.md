# Experience memory for recovery (Phase 6)

Phase 6 adds persistent experience memory and two memory-informed
recovery controllers. They are built on top of the frozen Phase 5
reactive controller (`reactive-v1`). Its purpose is to make the Phase 7
question testable: does remembered experience improve recovery
decisions beyond a competent reactive controller? Phase 6 does not
answer that question. Its experiments are engineering checks on a small
validation matrix.

## What is reused and what is built here

Memory is built on
[robot-experience-memory](https://github.com/aditya89bh/robot-experience-memory)
0.2.0, pinned to its `v0.2.0` tag commit `c476d5b`. That package is not
on PyPI. See the [capability assessment](MEMORY_PACKAGE_ASSESSMENT.md)
for details.

| Concern | Where |
| --- | --- |
| Data models, `ExperienceBundle`, append-only SQLite, JSONL and in-memory stores, duplicate protection, store-side filters | **robot-experience-memory** (via `memory.adapter`) |
| Tag Jaccard similarity used by the hybrid score | **robot-experience-memory** (`retrieval.tag_similarity_score`) |
| Memory port, configuration, store roles, read-only access, snapshots and fingerprints | `memory.contracts`, `memory.configuration`, `memory.stores` |
| CNC experience schema: identity, snapshots, action, outcome levels, provenance | `memory.identity`, `memory.snapshot`, `memory.action`, `memory.outcome`, `memory.experience`, `memory.provenance` |
| Recording from the recovery lifecycle | `memory.recording`, `memory.persistence` |
| Physical features, normalisation, similarity, compatibility, ranking, confidence | `memory.features`, `memory.normalization`, `memory.similarity`, `memory.compatibility`, `memory.ranking`, `memory.confidence` |
| Lexical retrieval, hybrid fusion | `memory.semantic`, `memory.hybrid` |
| Policies, translation, adaptation, traces | `memory.structured_policy`, `memory.hybrid_policy`, `memory.translation`, `memory.trace`, `memory.policies` |
| Population, experiments, diagnostics, CLI | `memory.exploration`, `analysis.memory_benchmark`, `analysis.memory_diagnostics`, `analysis.memory_report`, `memory.cli` |

The package's `RecoveryEngine` and `RetrievalEngine` are not used to make
decisions. They are keyed only on action type and robot, and they
compare no physical state.

## Architecture

```text
failed stage -> RecoveryController / RecoveryCoordinator  (Phase 5, unchanged)
                  |  build_context (observations, symptoms, safety, history)
                  v
               policy.propose(context)
                  reactive-v1:            rule order
                  structured-memory:      reactive proposals reordered by memory
                  hybrid-memory:          same, with the fused hybrid score
                  |
                  v
               safety supervisor (eligibility, interlocks, budgets, repeats)
               shared primitives execute; outcome verified; resume or escalate
                  |
                  +-- RecordingController (optional): tap on the policy
                        -> RecoveryExperience (before, action, outcome, after)
                        -> ExperienceSink -> MemoryPort -> robot-experience-memory store
```

The rules that hold the design together:
- Memory never executes anything. A memory policy only orders the
  proposals the reactive policy offers. The independent supervisor
  decides whether each one may run, and the shared primitives replan it
  from the current observed state.
- Memory policies cannot add actions or parameter values, so all
  controllers share one action space. See
  [shared capabilities](SHARED_CAPABILITIES.md).
- The frozen `recovery` package is not modified. Recording uses a policy
  tap and the controller registry, which lies outside the `reactive-v1`
  source digest.

## Experience schema

Each attempt is a `RecoveryExperience`:
- **identity:** a deterministic ID from the schema version, an opaque
  episode ID and the attempt index; the controller version; a
  configuration fingerprint; simulated time.
- **before / after:** `ObservationSnapshot` built from the policy's own
  `RecoveryContext`:
  - task stage, observed condition class, symptoms, sanitised report;
  - arm, TCP position and heading;
  - part shape, extents, pose, symmetry-relevant yaw, tilt, supports and
    control;
  - finger forces and separation, robot contacts;
  - jaw forces, vise, seating (the machine's own measurement), door,
    machine state and machining progress.
- **action:** the action, its parameters (numbers and strings only), the
  Phase 5 variant key, preconditions, target, and the planner, speed and
  force settings. Nothing executable is stored.
- **outcome:** the action level (rejected, attempted, completed or
  verified), whether the task resumed, the reason, the duration, refusal
  reasons and any escalation category.
- **provenance:** partition, source controller, source commit, run, and
  generation (recorded or exploratory).

The episode outcome (manufacturing completed, safe escalation or unsafe
termination) is a separate linked `EpisodeRecord`. Stores are
append-only, so an action result is never rewritten.

Injected objects carry identifying geometry names (`fault_obstacle` and
others). These are replaced by `unknown_object` in every recorded text.
Scenario IDs, severities, injection schedules, evaluator findings and
final outcomes never appear in a policy-visible record. This is checked
on a real episode in `tests/test_memory_leakage.py`.

## Physical features and normalisation

Features (`features/1`) are extracted from snapshots only, in SI units,
with explicit validity masks.

| Group | Features |
| --- | --- |
| robot | arm joints, TCP x/y/z, TCP heading (sine and cosine), reported tracking error |
| part | extents, position, yaw reduced by symmetry (billet x4, cylinder none, irregular x1), tilt, pose relative to the TCP, resting on the fixture base |
| grasp and contact | finger contact flags and forces, separation, width error, stability (weaker finger as a share of 20 N), reported slip, push and contact depth, robot contacts |
| machine and fixture | door position, jaw forces, clamp force as a share of the rated 200 N, the machine's seating error, seated, machining progress, robot inside |

Normalisation (`physical-scales/1`) divides each feature by a fixed
physical scale, for example 5 cm of position, 20 N of finger force or
2 mm of seating error. It uses no data, so it cannot leak evaluation
data. A robust fitted alternative exists, but it refuses anything except
development or population data.

## Retrieval

The steps run in this order:
1. **Hard compatibility** (`memory.compatibility`). An experience is
   excluded unless all of these hold:
   - the same stage, observed condition, part control, machine state
     and part type;
   - its action is on offer now;
   - its parameters are within the validated range;
   - it was actually executed (refused proposals carry no evidence).
2. **Physical similarity**:
   d = sqrt(Σ w_i Δ_i² / Σ w_i) over jointly valid normalised features,
   with similarity = exp(-d). The comparison is refused when the shared
   features carry less than half of the query's weight. Weights are
   `v1`: arm joints 0.25; other robot and machine features 0.5; part,
   grasp, contact and fixture features 1.0.
3. **Categorical refinement**: the overlap of symptom kinds, supports,
   vise state, and whether the exact parameters are on offer. This
   agreement can scale physical similarity down by at most half. It
   never creates similarity.
4. **Outcome-aware ranking**: for each action variant,
   - support n = the sum of similarities;
   - successes s = the summed similarity of attempts that were
     verified, resumed the task, and left a safe after-state. A
     preparatory step (measuring the fixture, stabilising) never resumes
     the task itself. It counts as a success when it was verified, or
     when a later attempt at the same stage of the same episode
     succeeded: it is credited with the recovery it enabled;
   - score = (s+1)/(n+2), a Beta(1,1)-smoothed rate. This is a ranking
     score, not a calibrated probability.
5. **Negative evidence**: a variant is demoted when its score is below
   0.35 and its support reaches the minimum support (2.0). A single
   failure is never enough.
6. **Confidence**: recommend, ambiguous, discourage, insufficient or
   none. Anything other than recommend or discourage is an explicit
   abstention, and the reactive order is kept.

**Hybrid** (`fusion/1`) fuses three scores, applied only after the hard
filter and only to experiences whose structured score is at least 0.3:
- 0.6 × structured (physical and categorical similarity);
- 0.25 × lexical similarity of deterministic context descriptions,
  using TF-IDF cosine over unigrams and bigrams with the vocabulary
  from the memory corpus;
- 0.15 × the external package's tag Jaccard score over context tags.

The lexical component is lexical retrieval, not learned semantic
embedding. It uses no model download, no paid API and no language model.

## Recovery decisions

At each decision the structured and hybrid policies:
1. take the reactive proposals;
2. if memory is confident, put the recommended variant first, as the
   current proposal with its current parameters;
3. demote discouraged variants, placing escalation first when every
   option has failed before in similar situations;
4. order the validated values of a parameterised strategy (the 5 and
   10 cm re-entry heights) by remembered outcome;
5. otherwise keep the reactive order and record why.

Grasp orientation, carry speed and approach waypoints are computed by
the shared primitives from the current observation, so memory does not
adapt them. Every decision produces a JSON trace with:
- the query, the counted experiences and their similarities;
- the evidence, the verdict and the adaptations;
- the proposal order and any fallback reason;
- the supervisor's refusals, and the executed action with its measured
  outcome.

## Safety

The coordinator applies to every memory proposal, exactly as to reactive
ones:
- eligibility checks against the measured safety context;
- machine interlocks;
- budgets and repetition limits;
- postcondition verification.

The following are tested in `tests/test_memory_safety_supervision.py`
and `tests/test_memory_adversarial.py`:
- refused proposals;
- exhausted budgets;
- out-of-range remembered parameters;
- records that claim success but leave the part loose;
- outdated schema versions and corrupted records;
- unavailable storage;
- physically distant look-alikes;
- conflicting records;
- actions already failed in the episode.

## Data partitions

| Partition | Seeds | Use |
| --- | --- | --- |
| development | 0-99 | implementation and debugging |
| retired | 100-399 | Phases 3-5 benchmarks; never used for memory |
| population | 1000-1999 | building memory stores |
| validation | 2000-2999 | Phase 6 memory experiments |
| evaluation | 5000-5999 | Phase 7 evaluation only (read-only store) |

Every experience carries its partition. An isolated store refuses
entries from other partitions. Evaluation stores are read-only
snapshots, verified by a content fingerprint.

## Results so far

> Phase 6B revised memory as a separate, frozen v2
> (`cnc_tending.memory.v2`); this document describes v1, which is
> unchanged. See the [Phase 6B log](PHASE6B_LOG.md) and
> [pilot](PHASE6B_PILOT.md).

See [memory experiments](MEMORY_EXPERIMENTS.md). The population corpus
has 288 episodes and 363 experiences. On the 170-episode validation
matrix:
- **Abstention:** memory abstained in 93-95 % of decisions.
- **Decisions changed:** it changed one decision in 40 paired conditions.
  There it ended a hopeless grasp retry one attempt sooner, with the
  same safe stop.
- **Outcomes:** completions and unsafe stops were identical to the
  reactive controller.

These are engineering checks, not the Phase 7 comparison.

## Versions evaluated in Phase 7

Phase 7 froze five controllers by fingerprint
(`docs/data/phase7_launch_manifest.json`, `tests/test_phase7_frozen.py`)
and ran them from the archived commit `a31c90c`. None was changed during
the evaluation.

| Controller | Selector | Recovery | Store | Fingerprint |
| --- | --- | --- | --- | --- |
| `fixed` | none (original plain cell) | none | none | `a5ec9de3…` |
| `tuned-v3` | `TunedConventionalSelector` (reactive-v3 with always-staged insertion) | `reactive-v2` | none | `e7f9317a…` |
| `memory-disabled-v3` | `MemorySelector`, retrieval off (reproduces reactive-v3) | `reactive-v2` | none | `a2196777…` |
| `memory-structured-v3` | `MemorySelector`, structured retrieval | `reactive-v2` | population-1, read-only | `a2196777…` |
| `memory-hybrid-v3` | `MemorySelector`, hybrid retrieval | `reactive-v2` | population-1, read-only | `a2196777…` |

The three memory controllers share one fingerprint because they differ
only in mode. The store is
`docs/data/phase6c_store_population_1.sqlite`: 450 experiences, content
fingerprint `f1e01a1e…bf9d`. It was identical before and after both
evaluation groups. See the [Phase 7 results](PHASE7_RESULTS.md).

## Known limitations

- **Thin corpus:** few alternatives. Only 9 of 21 context groups hold
  evidence about more than one action. Persistent clamp and door faults
  are refused by the interlocks before any retry runs, so they leave no
  evidence about effect.
- **Strict cross-seed similarity.** With fixed physical scales, most
  validation states were below the 0.5 threshold. Phase 7 selected no
  retrieval configuration: it evaluated the frozen memory/v3 selectors as
  they stood (see below).
- **Reorder only.** Memory cannot propose actions the shared generator
  does not offer. The F08 extraction gap is shared and unaddressed (see
  [shared capabilities](SHARED_CAPABILITIES.md)).
- **No adaptation of grasp, speed or waypoint parameters.** The shared
  primitives compute them from the current observation.
- **Twin population episodes.** Reactive and exploratory episodes on the
  same conditions share their first before-state.
- **Lexical, not learned, semantic retrieval.** The text side matches
  words, not meaning.
- **Frozen memory only.** Memory is not updated during an experiment;
  online learning would be a separate protocol.

## Usage

```bash
cnc-memory --populate experiments/memory_population.json --workers 4 --out results/memory/population-1.jsonl --store results/memory/population-1.sqlite
```

```bash
cnc-memory --inspect results/memory/population-1.sqlite
```

```bash
cnc-memory --snapshot results/memory/population-1.sqlite results/memory/population-1-frozen.sqlite
```

```bash
cnc-failures --scenario F08 --severity high --controller structured-memory --memory-store results/memory/population-1-frozen.sqlite
```

```bash
cnc-memory --experiment experiments/memory_validation.json --workers 4 --out results/memory/validation-1.jsonl
```

```bash
cnc-memory --report results/memory/validation-1.jsonl
```
