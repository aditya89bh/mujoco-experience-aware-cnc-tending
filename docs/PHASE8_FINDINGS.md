# Phase 8: statistics, comparison with Phase 7, findings

Phase 8 asked whether experience memory still helps a simulated CNC
tending cell when conditions change: imperfect measurements, unfamiliar
workpieces, a larger or more diverse store, two failures in one cycle,
equipment wearing over repeated cycles, and a second workcell. The
detailed results are in [PHASE8_RESULTS.md](PHASE8_RESULTS.md) and the
methods in [PHASE8_PROTOCOLS.md](PHASE8_PROTOCOLS.md). Every Phase 8
result is exploratory: the designs were reduced to a minimal sketch
before any final run.

## 1. Statistics (item 41)

Every declared comparison, as analysed. Units are configurations, except
in degradation, where a unit is a sequence of 8 cycles. Paired outcome
per unit (better / same / worse for the first controller), exact
two-sided sign test on the untied units; Holm adjustment where the
protocol declared a family.

| Experiment | Comparison | Units | Better / same / worse | p | Holm | Completed |
|---|---|---|---|---|---|---|
| B. Observation, accurate | hybrid vs tuned (primary) | 12 | 0 / 11 / 1 | 1.0 | 1.0 | 9 vs 9 |
| B. Observation, mild | hybrid vs tuned (primary) | 12 | 0 / 11 / 1 | 1.0 | 1.0 | 9 vs 9 |
| B. Observation, large | hybrid vs tuned (primary) | 12 | 3 / 9 / 0 | 0.25 | 0.75 | 9 vs 9 |
| B. Observation, accurate | hybrid vs memory-disabled | 12 | 5 / 7 / 0 | 0.063 | | 9 vs 9 |
| B. Observation, mild | hybrid vs memory-disabled | 12 | 3 / 9 / 0 | 0.25 | | 9 vs 9 |
| B. Observation, large | hybrid vs memory-disabled | 12 | 3 / 9 / 0 | 0.25 | | 9 vs 9 |
| C. Parts | hybrid vs tuned (primary) | 15 | 2 / 13 / 0 | 0.5 | | 0 vs 0 |
| C. Parts | hybrid vs memory-disabled | 15 | 2 / 12 / 1 | 1.0 | | 0 vs 1 |
| D. Memory | x100 vs original store (primary) | 12 | 1 / 10 / 1 | 1.0 | | 7 vs 7 |
| D. Memory | x100 vs tuned | 12 | 0 / 11 / 1 | 1.0 | 1.0 | 7 vs 7 |
| D. Memory | div450 vs original store | 12 | 1 / 8 / 3 | 0.63 | 1.0 | 7 vs 7 |
| E. Multiple failures | hybrid vs tuned, combined (primary) | 8 | 0 / 8 / 0 | 1.0 | | 4 vs 4 |
| E. Multiple failures | hybrid vs memory-disabled, combined | 8 | 4 / 4 / 0 | 0.125 | | 4 vs 2 |
| F. Degradation | hybrid vs tuned (primary) | 4 sequences | 2 / 2 / 0 | 0.5 | | 19 vs 16 cycles |
| F. Degradation | updating vs frozen memory | 4 sequences | 0 / 4 / 0 | 1.0 | 1.0 | 19 vs 19 |
| F. Degradation | updating memory vs tuned | 4 sequences | 2 / 2 / 0 | 0.5 | 1.0 | 19 vs 16 |
| G. Transfer | source store vs no store (primary) | 8 | 0 / 8 / 0 | 1.0 | | 5 vs 5 |
| G. Transfer | source store vs tuned | 8 | 1 / 7 / 0 | 1.0 | | 5 vs 4 |

**No comparison is significant at 0.05**, before or after adjustment.
This is what the reduced design could show: with 8-15 units, a sign test
reaches 0.05 only if at least 6 of 6 untied units go one way, or 8 of
9. With 4 sequences it cannot go below 0.125. Every result is therefore
inconclusive, and none is evidence of equivalence.

**Not tested** (declared reduction, `PHASE8_PROTOCOLS.md`): the online
conventional controller in degradation and its two comparisons; the
target-store arm of transfer; structured memory in observation and parts;
the x25, x50 and no-failure stores; single-choice-point memory
controllers.

**Direction, descriptively.** Across every comparison of hybrid memory
with its original store against tuned control (observation at three
levels, parts, multiple failures, degradation, transfer), hybrid was
better on 8 units and worse on 2; with the x100 store (D), worse on 1.
The units differ between experiments and the observation levels share
configurations, so this count is not a test. It says only that no
experiment showed memory losing to tuned control by more than one unit.
