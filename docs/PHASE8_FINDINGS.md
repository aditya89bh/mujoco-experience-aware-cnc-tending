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

## 2. Comparison with Phase 7 (item 42)

Phase 7 evaluated the same frozen controllers on 300 configurations of
the original cell, with familiar parts, accurate measurement, one
injected failure at a time and no wear ([PHASE7_RESULTS.md](PHASE7_RESULTS.md)).
Phase 8 changed one condition at a time, on far fewer units.

| Question | Phase 7 (300 configurations) | Phase 8 (changed conditions, 8-15 units each) |
|---|---|---|
| Hybrid memory vs tuned control | better 9, same 271, worse 20 (p = 0.061); completion 185 vs 184 | no difference in any experiment; better 8, worse 2 over all units (§1); never significant |
| Hybrid memory vs its fallback (memory-disabled) | better 87, worse 4 | better in every experiment that had failures to avoid (B 5/7/0 at accurate measurement, E 4/4/0), never significantly; worse 1 on new parts (C) |
| Where memory's gain came from | staged insertion: 107 of 113 changes | the same: most changes were staged insertion; grip changes stayed rare (abstention for lack of evidence) |
| Staged insertion as a fixed rule | captured all of memory's gain; nominal better on 6 of 177 configurations | lost 4 units where nominal insertion completed: 3 equipment-wear cycles (F), 1 cylinder in cell-b (G) |
| Safety | unsafe 7 vs 7, the same configurations | unsafe 4 vs 4 over all experiments, on different units: memory's carry choice preceded one drop (D), tuned control one finger-jaw contact (C), both one F06 drop in E |
| Decision cost | 3.7 ms more per decision than tuned | 3.1 ms (450 experiences) to 7.0 ms (1,125); negligible against a 100 s cycle |
| Store size | 450 experiences, 60 configurations | 1,125 experiences, 117 configurations: memory abstained less and changed more, with no change in outcomes (D) |

**What Phase 8 adds to Phase 7.**

- **The Phase 7 conclusion held under every changed condition tested.**
  Memory did not beat tuned control, did not lose to it by more than one
  unit, and did not add unsafe outcomes. At this sample size that is a
  consistent absence of evidence, not a demonstrated equivalence.
- **The one recurring difference is the insertion rule, in the other
  direction.** In Phase 7 the always-staged rule matched memory almost
  everywhere. In Phase 8, under fixture drift with weaker clamping and in
  a cell with a moved vise, staged insertion failed to seat a part in 4
  units where nominal insertion succeeded. In each, memory had *kept* its
  fallback's nominal insertion for lack of evidence: it did not recognise
  the condition. A fixed rule, unlike memory, cannot fall back. This
  suggests, but on 4 units does not show, that a fixed rule tuned in
  one set of conditions can become a liability when the equipment
  drifts.
- **Memory's characteristic risks appeared, as Phase 7's design
  predicted, but rarely.** It transferred the familiar billet's choices to
  a taller billet by shape class and both changes were followed by
  failures (C); it chose a brisk carry on a slippery cylinder and the part
  was later dropped (D); its incorrect recommendations rose with
  measurement error (B: 0, 1, 3).
- **Learning within a job did not show.** Memory updated with the job's
  own cycles changed 3 of 32 decisions, without changing an outcome (F).
  About 20 new experiences against 450 frozen ones carry little weight in
  retrieval.
- **Phase 8 found two harness defects and one layout defect that Phase 7's
  conditions never exercised** (the collection partition labels, the
  recovery notification, and cell-b's vise offset range), each corrected
  or reported as a logged item.
