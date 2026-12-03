# Phase 7 evaluation protocol

This protocol was written and committed before any Phase 7 evaluation
episode ran. Items 09-16 build it section by section, and item 16 freezes
it. Nothing in it may be changed after the evaluation starts. A
correction would be a separate, labelled commit (rule 1).

## 1. Research questions and comparisons (item 09)

**Purpose.** To find out whether the frozen Phase 6C memory selectors
make the robot better than the strongest conventional controller under
equivalent conditions. This is an evaluation of fixed systems, not a
search for a configuration in which memory wins.

**Controllers** (`evaluation.controllers`, frozen by
`docs/data/phase7_freeze_manifest.json`):

| Controller | Role |
| --- | --- |
| `fixed` | Reference: the original nominal cycle with no recovery |
| `tuned-v3` | Strongest conventional controller; the primary baseline |
| `memory-structured-v3` | Structured memory |
| `memory-hybrid-v3` | Hybrid memory; the primary memory controller |
| `memory-disabled-v3` | Memory architecture with retrieval off; equals reactive-v3 |

**Primary comparison:** `memory-hybrid-v3` against `tuned-v3`, paired by
configuration over all configurations of both groups.

**Primary outcome: the paired episode outcome.** Each configuration's
two episodes are ordered by four criteria, in turn:

1. safety: not unsafe is better than unsafe;
2. manufacturing completion: completed is better than not;
3. simulated cycle time: faster by more than 2 s is better;
4. recovery attempts: fewer is better.

The outcome is "better" (for hybrid), "same" or "worse". The test is a
two-sided exact sign test on the discordant configurations, at α = 0.05.

This is the order fixed in the Phase 6C pilot protocol
(`analysis.strategy_pilot.compare_outcomes`). It is one test for one
question: is hybrid memory's episode better or worse than the tuned
controller's on the same configuration? It does not hide which
criterion decided a pair, because the key secondary outcomes below
report each criterion separately.

**Key secondary outcomes for the primary pair**, with Holm adjustment
across the four:

- **S1, completion:** exact McNemar test on paired completion.
- **S2, manufacturing time:** the paired difference in simulated cycle
  time on configurations both controllers completed. Mean and median,
  with a bootstrap 95 % confidence interval. Wilcoxon signed-rank test.
- **S3, recovery attempts:** the paired difference over all
  configurations, with the same statistics.
- **S4, safety:** unsafe episodes; exact McNemar on paired unsafe
  outcomes.

**Secondary comparisons** use the same outcomes and are reported with
Holm adjustment within each comparison:

- `memory-structured-v3` vs `tuned-v3`;
- `memory-hybrid-v3` vs `memory-disabled-v3` (the effect of enabling
  memory);
- `memory-structured-v3` vs `memory-disabled-v3`;
- `memory-hybrid-v3` vs `memory-structured-v3`;
- each recovery-enabled controller vs `fixed`.

**Exploratory analyses** have no confirmatory claim:

- workpiece, failure scenario and severity subgroups;
- memory decision analyses (changed decisions, abstentions, attribution);
- time per completed part.

**The ten questions and how each is answered:**

| # | Question | Answered by |
| --- | --- | --- |
| 1 | Does memory increase manufacturing success? | S1, Groups A and B separately and combined |
| 2 | Does memory reduce manufacturing time? | S2, and time per completed part |
| 3 | Does memory reduce unnecessary recovery attempts? | S3 |
| 4 | Does memory improve performance when failures occur? | Primary outcome and S1-S4 in Group B |
| 5 | Does memory help with different geometries and physical properties? | Workpiece subgroups (exploratory) |
| 6 | Does memory make any decision that worsens performance? | Changed-decision analysis: worse episodes |
| 7 | Does memory introduce additional safety risks? | S4, plus unsafe, drop, contact and interlock counts |
| 8 | Does hybrid retrieval beat structured retrieval? | hybrid vs structured |
| 9 | Is the benefit large enough to justify a memory database? | Practical thresholds (section 2) against measured effects and overhead |
| 10 | Can conventional engineering achieve the same more simply? | hybrid vs tuned compared with hybrid vs memory-disabled |

## 2. Practical improvement thresholds (item 10)

These thresholds were set from the scale of the task and the Phase 6C
development data, not from any Phase 7 result. A completed cycle takes
about 105-125 s of simulated time. Each recovery attempt costs roughly
5-15 s and adds wear and risk.

| Outcome | Smallest difference worth having | Basis |
| --- | --- | --- |
| Completion | 5 percentage points (1 more part in 20) | Below this, a cell's output barely changes, given the other limits on completion (cylinder seating, output settling) |
| Time per completed cycle | 3 s (about 3 % of a cycle) | Below this, the difference is within one recovery step or one settle wait |
| Time per completed part (all simulated time / completions) | 3 % | Same basis, including the time lost in failed episodes |
| Recovery attempts | 0.25 per episode (1 fewer attempt in 4 episodes) | One attempt is the smallest unit of recovery work |
| Safety | No increase at all | Any additional unsafe episode, dropped part or interlock violation is a harm, whatever the other gains |

**How a measured difference is classified:**

- **meaningful benefit:** the 95 % confidence interval excludes zero
  and the point estimate reaches the threshold;
- **detectable but small:** the CI excludes zero but the point estimate
  is below the threshold;
- **practically equivalent:** the whole 95 % CI lies within ±threshold;
- **inconclusive:** otherwise.

**When memory counts as justified (question 9):** memory justifies
maintaining an experience database only if the primary pair shows all
three of the following:

- a meaningful benefit on at least one outcome;
- no meaningful loss on another;
- no safety increase.

The memory overhead (retrieval time, store size) is reported alongside.
It does not change the classification of the manufacturing outcomes.

## 3. Sample size (item 11)

**Inputs from the Phase 6C pilot** (30 configurations, hybrid against
tuned):

- **Primary outcome:** 2 configurations better, 1 worse (retries only),
  27 the same.
- **Completion:** never discordant (0 / 30). The 95 % upper bound on the
  discordance rate is about 10 %.
- **Cycle time, both completed (19):** mean difference -1.8 s,
  SD 5.0 s, median 0. The distribution is heavy-tailed: mostly zero, two
  values near -15 s.
- **Recovery attempts:** mean difference +0.07, SD 0.37, in fault-free
  episodes. Failure episodes will vary more. hybrid against
  memory-disabled gave SD 1.0.

**Calculations** (`evaluation.sample_size`, values in
`docs/data/phase7_sample_size.json`). All tests are two-sided at α = 0.05.

| Outcome | Assumption | Configurations needed or power |
| --- | --- | --- |
| Time, 3 s | SD 5 s | 22 completed pairs for 80 % power |
| Time, 1.5 s | SD 5 s | 88 completed pairs |
| Time, 3 s, heavy failure spread | SD 13.6 s | 162 completed pairs |
| Retries, 0.25 | SD 0.37 / 1.0 / 1.5 | 18 / 126 / 283 pairs |
| Completion, 5 pp one-way | 5 % better, 0 % worse | power 0.77 / 0.96 / 1.00 at n = 150 / 216 / 300 |
| Completion, 5 pp mixed | 7 % better, 2 % worse | power 0.44 / 0.63 / 0.79 |
| Completion, 10 pp mixed | 12 % better, 2 % worse | power 0.91 / 0.98 / 1.00 |
| Primary outcome, pilot rate | 6.7 % better, 3.3 % worse | power 0.19 / 0.27 / 0.39 |
| Primary outcome | 10 % better, 3 % worse | power 0.60 / 0.78 / 0.91 |
| Unsafe, 0 observed | rule of three | 95 % upper bound 2.0 % / 1.4 % / 1.0 % |

**Decision: a fixed 300 configurations, 1,500 episodes.** There is no
staged expansion and no interim look.

- **Group A (normal variation):** 156 configurations, 52 per workpiece.
- **Group B (injected failures):** 144 configurations: each of the 16
  scenarios at each of 3 severities on each of the 3 workpieces, one
  configuration per cell. Scenarios that do not apply to the cylinder
  (F02, F10) use the irregular part in its place.

**What this size can and cannot show:**

- **It can show:**
  - a time difference of 1.5-3 s, if one exists, with high power;
  - a one-way completion difference of 5 pp;
  - a 10 pp mixed completion difference;
  - a recovery-attempt difference of 0.25 when the spread is moderate;
  - with no unsafe episodes, an unsafe rate below about 1 %.
- **It cannot show** the primary outcome effect at the pilot's rate
  (power about 0.4). If the true effect is as small as the pilot
  suggests, the expected result is "not detected". That is reported as
  such. It is not evidence of no effect. The sample is not enlarged
  after the results are seen.
- **Subgroups** (one scenario × severity has 3 configurations, one
  workpiece has 52 in Group A) are exploratory.

**Cost.** In the Phase 6C pilot, 150 episodes took about 35 minutes on
4 workers, about 4.3 episodes per minute. 1,500 episodes are about
6 hours of wall time. 216 configurations would have saved about 1.7
hours. 300 was chosen because it balances Group B exactly and raises
the power for a 10 % / 3 % primary effect from 0.78 to 0.91.

## 4. Evaluation seeds (item 12)

The evaluation uses only the range reserved since Phase 6: 5000-5999.
Group A draws from 5000-5499 and Group B from 5500-5999. The audit
(`evaluation.seeds.audit`, `tests/test_phase7_seeds.py`) found the
range unused:

- No partition of any phase overlaps it. The others are development,
  retired, population and validation from Phase 6, the four 6B
  partitions and the three 6C partitions.
- No experience in the evaluated store comes from it.
- None of the 84 committed matrices and data files, nor any local result
  file, names a seed in it.

## 5. Balance and coverage (item 15)

`evaluation.matrix.balance` describes both matrices; the values are in
`docs/data/phase7_balance.json`. Nothing was re-drawn after looking at
them.

- **Group A** has 52 configurations per workpiece. On every workpiece
  the variations span the sampler's ranges: mass about 0.2-1.2 kg,
  friction 0.3-1.0, starting yaw beyond ±6 degrees, centre-of-mass and
  vise offsets up to about 2 cm and 1.4 cm, jaw friction 0.5-1.0. The
  memory store was populated by the same sampler (6c-population seeds),
  so the evaluation draws from the distribution the store covers. It does
  not reuse any of its configurations.
- **Group B** has each severity 48 times and each scenario 9 times. The
  workpieces are not balanced: irregular 54, billet 48, cylinder 42,
  because F02 and F10 do not apply to the cylinder and use the irregular
  part in its place. Per-workpiece results in Group B are therefore
  reported with their own denominators and are not pooled across
  workpieces as rates. Group B uses the nominal part and fixture, so a
  difference in it comes from the failure, not from a variation.
- **Pooling.** The primary outcome pools the 300 configurations. The
  groups differ in kind (normal running against injected failure), so
  every outcome is also reported for each group separately, as the
  specification requires.

## 6. Measures (item 16)

Every episode is one cycle of one workpiece, from the start of the
episode to its terminal state. The measures come from the episode record
written by the runner; none is computed from a configuration's hidden
variation.

| Measure | Definition |
| --- | --- |
| Completed | The cycle ended with the finished part placed and settled at the output (`success`) |
| Unsafe | The part was dropped, or the episode ended in an unsafe stop (`analysis.strategy_compare.unsafe`) |
| Recovery attempts | Recovery actions executed by the recovery controller in the episode (0 for `fixed`) |
| Cycle time | Simulated seconds from episode start to the terminal state |
| Time per completed part | Total simulated time of all episodes of a controller divided by its completions |
| Safety events | Drops, unsafe stops, collisions, interlock rejections, counted separately |
| Failure verdict (Group B) | `failures.evaluation.evaluate`: tolerated, recovered, detected, missed or not triggered |
| Failure activation (Group B) | Whether and when the injected failure triggered, recorded per episode |
| Decisions | The option chosen at each choice point (grip, carry, insertion), and for memory controllers the fallback's pick, whether it changed, the reason and the evidence |
| Overhead | Wall time of the episode and of each memory retrieval |

A Group B episode whose failure never triggered still counts in every
outcome. The paired analysis reports how many pairs differ in activation
(rule 2) and repeats the primary outcome on the pairs where the failure
triggered under both controllers, as a sensitivity analysis.

## 7. Analysis rules (item 16)

- **Unit.** The configuration. Each comparison pairs two controllers'
  episodes on the same configuration.
- **Primary test.** Exact two-sided binomial sign test on the
  discordant configurations (better against worse; "fewer retries only"
  counts as better, "more retries only" as worse), α = 0.05. The effect
  is reported as the counts and the difference in proportions
  (better - worse) / n, with a 95 % bootstrap CI.
- **Binary outcomes** (completion, unsafe): rates with Wilson 95 % CIs
  per controller; exact McNemar test on the discordant pairs; paired
  difference in proportions with a 95 % bootstrap CI.
- **Continuous outcomes** (cycle time on both-completed pairs, recovery
  attempts on all pairs): mean and median paired difference, 95 %
  percentile bootstrap CI of the mean, Wilcoxon signed-rank test with
  zero differences dropped (Wilcoxon's method) and the normal
  approximation with continuity correction.
- **Bootstrap.** 10,000 resamples of configurations, random seed 7, for
  every interval.
- **Multiplicity.** The primary test is not adjusted. Within each
  comparison, the four outcomes S1-S4 are Holm-adjusted together.
  Subgroups are exploratory, unadjusted, and are labelled so.
- **Practical classification** follows section 2, using the 95 % CI of
  each difference.
- **Missing data.** An episode that ends in an exception of the
  controller or the simulation is a result, not missing data: it counts
  as not completed. Only infrastructure errors (the worker process
  dying, the machine running out of disk or memory) may be retried, with
  the same frozen configuration, and the original error is kept in the
  record. If an episode still cannot be run, the configuration is
  reported as missing for that controller and excluded from the pairs
  that need it. None is imputed.
- **Group B by workpiece** uses each workpiece's own denominators
  (section 5).

## 8. Execution and integrity (item 16)

- **Order.** Group A, then Group B, from one frozen commit, recorded in
  a launch manifest before the first episode. The runner checks the
  freeze manifest (controllers, package digests, store) before it starts
  and the store fingerprint again at the end.
- **Read-only memory.** The memory controllers open the frozen store
  read-only. No evaluation episode writes an experience anywhere.
- **Pairing.** All five controllers of a configuration start from the
  same model, seed, variation and failure plan.
- **Persistence.** Each finished episode is appended to a JSONL file
  keyed by its episode key. A resumed run skips finished keys and never
  overwrites a record. The run ends with a completeness check: every
  declared episode once, no extra or duplicate key.
- **Reproducibility.** After the run, a sample fixed now is re-run and
  compared with its records: the first configuration of each workpiece
  in Group A and the first configuration of each severity in Group B,
  for all five controllers (30 episodes).
- **No debugging on evaluation configurations.** Runner tests and the
  preflight use development seeds only.
- **Result fingerprints.** The SHA-256 of each result file is recorded
  when the run completes.

## 9. Freeze (item 16)

This protocol is frozen from item 16 onwards. Its SHA-256 is recorded in
`docs/data/phase7_protocol.sha256` and checked by
`tests/test_phase7_protocol.py`. A correction after the evaluation starts
does not edit this file. It goes in `docs/PHASE7_CORRECTIONS.md` with
the reason, the commit and which results it affects.
