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
