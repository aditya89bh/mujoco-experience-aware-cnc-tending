# Phase 8 results

Every result here is **exploratory**: the final designs were reduced to a
minimal design before any final run (`docs/PHASE8_PROTOCOLS.md`,
"Declared reduction"). A non-significant comparison is reported as
inconclusive, never as equivalence. Analyses are the declared ones
(`phase8.report`); the full outputs are in
`docs/data/phase8_results_*.json`.

## Execution (item 40)

Every declared run is complete: each declared episode has exactly one
record, none missing or duplicated (`cnc-phase8 execution`,
`docs/data/phase8_execution.json`, with a SHA-256 of each run's
records).

| Run | Episodes | Declared before the reduction | Notes |
|---|---|---|---|
| Observation (B) | 108 | 576 | |
| Parts (C) | 45 | 200 | |
| Memory (D) | 60 | 468 | |
| Multiple failures (E) | 72 | 216 | |
| Degradation (F) | 96 cycles | 384 | |
| Transfer (G) | 27 | 120 | 3 not executable (one configuration, §G) |
| Collection, population | 195 | | 27 options not valid for the part, by design |
| Collection, grip | 63 | | 6 options not valid for the part, by design |
| Collection, cell-b target store | not run | 120 | deferred |

408 evaluation episodes and 258 collection episodes ran, against 1,964
evaluation episodes in the full design. Apart from the one refused
configuration, no episode raised an exception or a harness error. The
population collection was resumed once after a harness defect, before
any of its outcomes had been read (log 19c); no evaluation run was
restarted.

## B. Imperfect measurements (item 12)

108 episodes (12 configurations × accurate, mild, large × tuned, hybrid,
memory-disabled), all recorded, none raised, none unsafe.

**Completion did not move.** Every controller completed 9 / 12 at every
error level; the same three configurations failed for all.

**Primary (hybrid against tuned, per level, Holm across levels):**

| level | better / same / worse | p (Holm) | completed | time saved per completed cycle (95 % CI) |
|---|---|---|---|---|
| accurate | 0 / 11 / 1 | 1.0 (1.0) | 9 vs 9 | -0.4 s (-1.8, 0.4) |
| mild | 0 / 11 / 1 | 1.0 (1.0) | 9 vs 9 | -0.3 s (-1.3, 0.3) |
| large | 3 / 9 / 0 | 0.25 (0.75) | 9 vs 9 | +5.4 s (1.7, 10.6) |

Inconclusive at every level. At large errors hybrid finished 3
configurations faster than tuned (about 5 s per completed cycle on
average); with 12 configurations this is not significant.

**Hybrid against memory-disabled** (the stored experience on the same
code path): 5 / 7 / 0 accurate (p = 0.06), 3 / 9 / 0 mild and large
(p = 0.25). All the differences were in time or recovery attempts, not
completion.

**Memory decisions:** hybrid changed 6, 6 and 7 of 35-36 decisions at the
three levels; the changed decisions whose step then failed at the first
attempt ("incorrect") rose from 0 to 1 to 3. Decision stability (the
share of decisions equal to the same configuration's decision under
accurate measurement) at large errors: hybrid 0.69, tuned 0.67,
memory-disabled 0.33; at mild: 0.86, 0.94, 0.86.

**Against the interpretation fixed in advance:** memory "helps compensate
for inaccurate observations" only if hybrid beats tuned at mild or large
errors *and* its incorrect recommendations do not rise with the error.
Neither holds: the large-error difference is not significant and the
incorrect count rose (0, 1, 3). Memory's decisions were no less stable
than tuned's. Large errors cost every controller about 10 s per completed
cycle (tuned 105.6 → 118.0 s) but no completions.

## C. Unfamiliar workpieces (item 17)

45 episodes (15 configurations: 3 of each new design × tuned, hybrid,
memory-disabled), all recorded, none raised.

**The new designs are outside what the cell can do.** 1 of 45 episodes
completed (memory-disabled on p8-billet-tall). Every other episode
stopped at the same kind of geometric limit for every controller, as the
development runs predicted (item 14): the flat billet failed the grasp
width check, the cylinders were refused at clamping (not seated within
tolerance), the compact irregular part was refused on withdrawal (hand
too close to the jaw) and the tall billet stopped carrying to the door
(stalled inverse kinematics or a 5 mm slip).

**Primary (hybrid against tuned):** 2 / 13 / 0, p = 0.5; 0 vs 0
completed. **Hybrid against memory-disabled:** 2 / 12 / 1, p = 1.0; 0
vs 1 completed. Inconclusive.

**Unsafe:** one episode (tuned, p8-cylinder-short): the finger touched
the vise jaw (0.3 mm) while clamping; the frozen contact check stopped the
cell. No part was dropped.

**Memory on new designs.** Hybrid consulted memory on 33 decisions,
always through the same-shape back-off (item 16: no stored neighbour
within the retrieval radius). It changed 5 decisions: 3 on the compact
irregular part (no effect on the outcome, which was the same refusal on
withdrawal) and 2 on the tall billet, which used what had worked on the
familiar billet: a brisk carry "faster at no loss" and staged insertion
"more reliable". Both tall-billet episodes then failed while carrying (an
IK stall and a 5 mm slip); the memory-disabled controller completed one
of those two configurations. Those 2 changes count as incorrect
recommendations.

**Against the interpretation fixed in advance:** memory does not
generalise to these designs (hybrid beat neither tuned nor disabled). The
two tall-billet changes, transferred from a smaller billet by shape
class alone, are a small instance of negative transfer: too few to test,
but in the direction the item 16 analysis warned of.

## D. Memory size and diversity (item 24)

60 episodes (12 configurations, half with one medium injected failure ×
tuned, memory-disabled, hybrid on the original store, on `x100` (1,125
experiences) and on `div450` (450, evenly diverse)), all recorded, none
raised.

**Completion was identical:** 7 / 12 for every controller and store.

| comparison | better / same / worse | p (family Holm) | completed |
|---|---|---|---|
| primary: x100 vs original | 1 / 10 / 1 | 1.0 | 7 vs 7 |
| x100 vs tuned | 0 / 11 / 1 | 1.0 (1.0) | 7 vs 7 |
| div450 vs original | 1 / 8 / 3 | 0.63 (1.0) | 7 vs 7 |

All inconclusive. More experience, or more diverse experience, did not
change outcomes here.

**What the larger stores changed:** memory abstained less (12 → 8 of 34
decisions) and changed more decisions (original 8, div450 10, x100 11);
incorrect recommendations: original 1, div450 0, x100 0. Against
memory-disabled (reactive-v3), every store's changes were mostly
followed by better outcomes (original 7 better / 1 worse, x100 7 / 1,
div450 5 / 1), through fewer recovery attempts (26 for memory-disabled,
12-17 for the memory controllers), as in Phase 7. Tuned control matched
them (12 attempts).

**One unsafe episode** (original store, cylinder, F07 slippery surfaces):
memory changed the carry from validated to brisk ("faster at no loss",
evidence from normal cylinders); the part was then not seated, and it was
dropped during the clamp recovery. Every other controller, including
hybrid on `x100` (which holds the Phase 8 failure experience), stopped
safely on the same configuration. One case; it shows the mechanism by
which failure experience can matter, not that it does reliably.

**Cost of a larger store:** a decision took 3.1 ms on average with the
original store (450), 3.0 ms with div450 (450) and 7.0 ms with x100
(1,125; at most 14.7 ms), against 0.3-0.4 ms for the conventional
selectors: negligible against a 100 s cycle. The stores take 3.3 MB and
9.4 MB.

**Against the interpretation fixed in advance:** "more experience
helps" is not supported (x100 did not beat the original); "diversity
matters more than size" is not supported (div450 did not beat the
original).

## E. Multiple failures (item 29)

Run as declared in the reduced design: billet only, 8 failure sets × 3
conditions (pair combined, first alone, second alone) × 3 controllers =
72 episodes, all executed, no exceptions or harness errors. Data:
`docs/data/phase8_results_multiple.json`. Exploratory: 8 units per
comparison.

**Primary, hybrid vs tuned (combined):** 0 better, 8 same, 0 worse
(p = 1). Both completed 4 of 8, with 7 recovery attempts and 1 unsafe
episode each; completed cycles took the same time (127.4 s). Hybrid
changed 6 of its 22 decisions (1 incorrect), and none of the changes
altered an outcome. Inconclusive; not evidence of equivalence.

**Secondary, hybrid vs memory-disabled (combined):** 4 better, 4 same,
0 worse (p = 0.125). Completed 4 vs 2, recovery attempts 7 vs 10, unsafe
1 vs 2. The direction matches Phase 7 (memory's choices, like tuned
control's, avoid failures that reactive-v3's choices meet), but tuned
control achieved the same; this is not significant.

**Interaction cost** (combined against the worse of the two single
failures of the same unit):

| Controller | Combined worse | Same | Combined better |
|---|---|---|---|
| memory-disabled | 2 | 6 | 0 |
| tuned | 1 | 5 | 2 |
| hybrid | 1 | 5 | 2 |

Two failures together were seldom worse than the worse one alone. Every
"worse" case is orientation + friction (F02 + F07, both at the episode
start): each failure alone was completed, the pair was not (one unit for
tuned and hybrid, both units for memory-disabled). This is the one
interaction cost observed. Of the "better" cases, one per controller
(tuned, hybrid) is obstacle + slip held for recovery, where recovery
never began, so F06 never fired, while F06 alone dropped the part; the
other is orientation + friction where F07 alone stopped but the pair
completed. In a combined episode F07 draws from the second stream
(item 25), so its random values differ from F07 alone; the "better"
cases are therefore not evidence that a pair is easier.

**Did the second failure fire?** At default timing the second failure
fired and completed in 15 of 15 combined episodes. At during-recovery
timing it fired in 2 episodes and was *not triggered* in 7: in those,
recovery never began after the first failure (the cycle either coped
without recovery or stopped before it), so, as declared, the held
failure never fired and the record says so. The during-recovery
condition therefore tested interacting failures only twice; this is
the main limitation of this experiment.

**Safety.** 10 of 72 episodes ended in an unsafe stop with a dropped
part, and every one was caused by F06 (a pull on the part while it is
carried); no combined failure produced a drop that its F06 alone did not
also produce on the same unit:

| Condition | Stage of the drop | Episodes |
|---|---|---|
| F08 + F06 (default) | place output | 3 |
| F06 alone | place output | 3 |
| F08 + F06 (during-recovery) | seat workpiece | 1 |
| F06 alone | transport to machine | 1 |
| F06 alone | evaluation | 2 |

The dropped-workpiece rule held: no drop was counted as a success. The
safety audit (item 28) of all 72 records found nothing after one
correction to the audit itself (log 28c): it had counted two proposals
that the frozen recovery budget *refused* as executed actions. The
budget held in both. Separately, the frozen Phase 7 count
`recovery_attempts` includes such refused proposals, so those two records
report 4 attempts for 3 executed; this is reported, not changed.

**Singles** (for reference): completed tuned 9/16, hybrid 8/16,
disabled 8/16; recovery attempts 13, 14, 28; unsafe 2 each. Hybrid made
3 incorrect recommendations in 14 changes.

**Against the interpretation fixed in advance:** memory does not
"handle interacting failures better": hybrid was no better than tuned in
any unit, though better than memory-disabled in 4 of 8.

## F. Degradation over repeated cycles (item 35)

Run as declared in the reduced design: 2 conditions (grip wear;
equipment wear: gripper force, clamp force and fixture drift together)
× 2 sequences (billet, cylinder) × 8 cycles × 3 controllers (tuned,
frozen hybrid, updating hybrid) = 96 cycles, all executed; no
exceptions, no failed jobs, no unsafe cycle, no drop. Data:
`docs/data/phase8_results_degradation.json`. The unit is a sequence, so
each comparison has 4 units; a two-sided sign test on 4 units cannot go
below p = 0.125, so no result here can be significant. The online
conventional controller (`conventional-online-p8`, item 33) is
implemented and tested but was not run (declared reduction), so the two
secondaries that need it were not made.

**Completed cycles, early (wear steps 0-3) and late (4-7), of 8 each:**

| Controller | Grip wear early | Grip wear late | Equipment wear early | Equipment wear late | Total |
|---|---|---|---|---|---|
| tuned | 5 | 4 | 4 | 3 | 16 |
| hybrid (frozen) | 5 | 4 | 5 | 5 | 19 |
| hybrid (updating) | 5 | 4 | 5 | 5 | 19 |

Wear lowered completion only slightly over 8 cycles, as the calibration
predicted (log 35).

**Primary, hybrid vs tuned:** 2 sequences better, 2 the same, 0 worse
(p = 0.5); completed cycles 19 vs 16; late cycles 9 vs 7. Inconclusive.

**Where the difference came from.** All 3 extra cycles are under
equipment wear (billet cycle 4; cylinder cycles 2 and 6). In each, tuned
control inserted in stages and the part was not seated (clamp recovery
exhausted, safe stop), while hybrid inserted nominally and completed.
Hybrid did not *choose* nominal insertion on evidence about wear: in all
three it kept its fallback's choice ("evidence does not favour another
option"). Over all 32 equipment-wear cycles, hybrid inserted nominally
where tuned staged 10 times: 3 better, 7 the same, 0 worse; under grip
wear 9 times, all the same. So with a drifting fixture and weaker clamp,
the staged-insertion rule that served tuned control in Phase 7 lost 3
cycles that nominal insertion completed. That is a finding about the
rule under this wear, observed on 2 sequences, not evidence that memory
adapts to wear.

**Secondary, updating vs frozen memory:** identical outcomes in every
cycle (0/4/0, p = 1, Holm 1). By the last cycle the updating store held
about 20 experiences from the job on top of the 450 frozen ones; they
changed 3 of 32 cycles' decisions, and each changed cycle had the same
outcome as the frozen memory's. Two of the three are the kind of change
updating is meant to make: in the last two equipment-wear cylinder
cycles (gripper force 79 % and 75 %), it carried at the validated limits
where frozen memory carried brisk. The third set aside staged insertion
on an early grip-wear billet cycle. Updating vs tuned is
the same as frozen vs tuned (2/2/0, Holm 1).

**Carry under wear:** under equipment wear, tuned control's in-episode
rules lowered the carry from brisk to validated in 4 of 8 late cycles
(the gripper force had fallen to 75-86 %); frozen memory stayed brisk in
all 8, updating memory in 6. Under grip wear all three carried brisk in
6 of 8 late cycles and carefully in 1. No carry led to a drop in any
controller.

**Against the interpretation fixed in advance:** updating memory does
not "adapt to degradation" (no more late cycles than frozen memory, and
its changed decisions were not followed by better outcomes). Whether
conventional adaptation helps was not tested. The degradation simulated
here was mild over 8 cycles and, apart from the insertion effect above,
not one that the offered options visibly compensated for.

## G. Experience transfer to a second workcell (item 38)

Run as declared in the reduced design: 9 configurations in cell-b (3
billet, 3 cylinder, 3 irregular), no injected failure, × tuned,
memory-disabled and hybrid with the source store (the frozen original
store, all from the original cell) = 27 episodes. The target-store arm
and its collection (item 37) were deferred by the declared reduction, so
"is experience cell-specific?" was not tested. Data:
`docs/data/phase8_results_transfer.json`.

**One configuration could not be executed.** For irregular seed 8884,
the simulator refused to build the cell (the same for all three
controllers): the irregular part's own vise offset (+10, -10 mm) plus
cell-b's (+15, -10 mm) plus the drawn offset (+5.7 mm) exceed the
validated 30 mm. The layout probes (item 36) had not checked the
irregular part's offset against the full variation range; that is a
design defect of cell-b, found only in the final run. The record is kept
and reported; the configuration is left out of the comparisons (an
outcome-blind exclusion, the same for all controllers, made in
`report.transfer` after the run; log 38b). No replacement seed was drawn.
Comparisons have 8 units.

**Primary, source store vs no store:** 0 better, 8 same, 0 worse
(p = 1); completed 5 vs 5, recovery attempts 9 vs 9, no unsafe
episode. Hybrid changed 3 decisions (all nominal → staged insertion, on
2 billets and 1 irregular), each followed by the same outcome as
memory-disabled. No sign of positive or negative transfer; with 8
units, inconclusive.

**Secondary, source store vs tuned:** 1 better, 7 same, 0 worse
(p = 1); completed 5 vs 4. The one difference is again insertion: on a
cylinder, tuned control inserted in stages and the clamp interlock
refused the part as not seated, while hybrid kept nominal insertion and
completed.

**Cell-b itself was harder for some parts:** cylinders completed 1 of 3
(hybrid, disabled) and 0 of 3 (tuned), each failure a seating refusal
at the clamp after 3 recovery attempts; one irregular part failed for
every controller because the arm did not settle within 1 s at the
output tray (a reach effect of the moved base). Billets completed 3 of 3
for all.

**Against the interpretation fixed in advance:** neither positive nor
negative transfer was observed; the target-store comparison was not run.
