# Phase 8 protocols

Each experiment's final design is declared here and committed before it
runs. The matrices are in `experiments/phase8_*.json`, and their SHA-256
digests are recorded in `docs/data/phase8_protocols.json`. The shared
rules are in `phase8.rules`, and the analysis is in `phase8.analysis`
(the Phase 7 paired statistics, unchanged).

**Common to every experiment**

- The units are configurations: a workpiece, a seed and the physical
  variation drawn from it. For the degradation experiment, the unit is a
  sequence of cycles.
- Controllers and conditions are paired within a unit.
- The primary comparison is `memory-hybrid-v3` against `tuned-v3`. It
  uses the ordered paired outcome (safety, completion, time beyond 2 s,
  recovery attempts) and an exact two-sided sign test. The key outcomes
  S1-S4 are Holm-adjusted, as in Phase 7.
- Results from fewer than about 100 units are labelled preliminary. A
  non-significant difference is reported as inconclusive, not as
  equivalence.
- Stores are read-only. No threshold, weight or policy is changed after a
  run.

## Declared reduction (2026-12-04, before any final run)

Phase 8 is a conceptual study of how the frozen controllers behave under
changed conditions; Phase 7 already answered the main question with 300
configurations. To keep its cost proportionate, the final designs below
were reduced to a minimal design **before any final episode was run**
(only development, calibration and collection episodes existed). The
reduction was chosen on cost alone: the 7-8 hours of the full plan
against about 1.7 hours.

| experiment | declared | reduced | how |
|---|---|---|---|
| observation | 48 units × 3 levels × 4 controllers = 576 | 12 × 3 × 3 = 108 | first 4 units per part; structured memory dropped |
| parts | 50 units × 4 = 200 | 15 × 3 = 45 | first 3 units per design; structured memory dropped (item 16: it cannot act on new designs) |
| memory | 39 units × 12 = 468 | 12 × 5 = 60 | first 4 units per part; tuned, disabled, original, x100, div450 |
| multiple | 24 units × 3 × 3 = 216 | 8 × 3 × 3 = 72 | all eight failure sets on the billet only |
| degradation | 12 sequences × 8 × 4 = 384 | 4 × 8 × 3 = 96 | billet and cylinder per condition; tuned, frozen hybrid, updating hybrid |
| transfer | 30 units × 4 = 120 | 9 × 3 = 27 | first 3 units per part; tuned, no store, source store |
| total | 1,964 | 408 | |

- For observation, parts, memory and transfer the reduced units are the
  first units of the declared design: the same seeds and variations
  (`tests/test_phase8_matrix.py` checks the prefix). Multiple and
  degradation keep their seed rules on fewer parts and sequences.
- **Deferred, not run:** the target-cell store arm of the transfer
  experiment and its 120-episode collection
  (`experiments/phase8_transfer_population.json`). Memory acts only with
  at least 3 independent configurations per option and shape; a
  collection small enough for the reduced budget could never reach that,
  so the arm could not test anything. Also deferred: structured memory in
  observation and parts, the 25 % and 50 % stores, `nofail`, the three
  single-choice-point memory controllers, and the online conventional
  controller in degradation (`conventional-online-p8`, implemented and
  tested, item 33, but not evaluated).
- Every comparison that involved a dropped controller is removed from its
  family; the remaining primary comparisons are unchanged. The analyses
  (`phase8.report`) implement the reduced families.
- **Every Phase 8 result is exploratory.** With 8-15 units (4 sequences
  for degradation), only large, consistent differences could reach
  significance. A null result means "no large effect seen", never "no
  effect" or equivalence.

The sections below describe the designs as first declared; where they
differ, this table governs.

## B. Imperfect measurements (item 12)

**Matrix:** `experiments/phase8_observation.json`.
- 48 configurations: 16 each of billet, cylinder and irregular, with
  part and fixture varied and no injected failure.
- Seeds come from the observation block (8000-8149).
- Every configuration runs under three observation levels
  (`phase8.observation.LEVELS`) with `tuned-v3`, `memory-structured-v3`,
  `memory-hybrid-v3` and `memory-disabled-v3`: 576 episodes.

**Levels:**

| Error | Accurate | Mild | Large |
| --- | --- | --- | --- |
| part position (per axis) | 0 | 2 mm | 5 mm |
| fixture position | 0 | 2 mm | 5 mm |
| end-effector position | 0 | 1 mm | 3 mm |
| measured extents | 0 | 1 mm | 2 mm |
| part orientation | 0 | 1° | 3° |
| in-hand tilt | 0 | 1° | 3° |
| finger force | 0 | 5 % | 15 % random, reads 10 % low |
| lift slip estimate | 0 | 0.3 mm | 1 mm |
| delay | 0 | 0 | 0.1 s |

These are simulated levels, not calibrated sensor errors. Every
controller and level of a configuration gets the same seeded draw.

**Primary:** hybrid against tuned at each level. That is three sign
tests, Holm-adjusted across the levels.

**Secondary:**
- each memory controller against tuned and against `memory-disabled-v3`
  at each level;
- within each controller, completion at large against accurate errors
  (paired by configuration, bootstrap interval).

**Descriptive:**
- failed first grasps and first seatings, recovery attempts, time and
  unsafe episodes;
- memory decisions changed, abstained and incorrect;
- decision stability: the share of each controller's decisions that are
  the same as its decision under accurate observation of the same
  configuration.

**Interpretation, fixed in advance:**
- Memory helps compensate for inaccurate observations only if hybrid's
  paired outcome against tuned is better at the mild or large level, and
  its incorrect-recommendation count does not rise with the error level.
- If memory's decisions change more with the error level than tuned's,
  inaccurate measurements make retrieval less reliable.

## C. Unfamiliar workpieces (item 17)

**Matrix:** `experiments/phase8_parts.json`.
- 50 configurations: 10 of each new design (`docs/PHASE8_PARTS.md`), part
  and fixture varied, no injected failure, accurate observation.
- Seeds come from the parts block (8150-8299).
- Run by `tuned-v3`, `memory-structured-v3`, `memory-hybrid-v3` and
  `memory-disabled-v3`: 200 episodes.

**Primary:** hybrid against tuned over the 50 configurations (ordered
paired outcome, exact sign test).

**Secondary:** hybrid against `memory-disabled-v3` (the effect of the
stored experience on the same code path) and structured against
`memory-disabled-v3`; per design, descriptively.

**Descriptive:** completion, safety, stop stage and reason per design and
controller; memory decisions changed and their reasons; whether every
structured-memory decision abstained, as item 16 predicts.

**Interpretation, fixed in advance:**
- Development feasibility was 1 / 10 (item 14): many configurations are
  expected to fail for every controller, and ties carry no information.
  The test has little power, and the result is labelled preliminary
  whatever it shows.
- Memory generalises to new designs only if hybrid's paired outcome is
  better than both tuned and memory-disabled. Changes made through
  same-shape back-off that lead to worse outcomes are reported as
  negative transfer.
- If structured memory changes any decision on a new design, item 16's
  reading of the code is wrong, and that is reported.

## D. Memory size and diversity (item 24)

**Stores (items 20-22, `phase8.stores`).** The expanded store is the
frozen 450 experiences plus everything collected by population-8 and
population-8b (8-population seeds). The variants are fixed by seeded rules
in code, declared before the store is built:
- `x25a`, `x25b`, `x50a`: 25 %, 25 % (another seed) and 50 % of the
  expanded store's configurations;
- `x100`: all of it;
- `div450`: as many experiences as the original store, drawn evenly across
  choice/shape/option cells;
- `nofail`: the expanded store without the injected-failure episodes.

The variants' sizes and coverage are recorded with the store
(`docs/data/phase8_store_variants.json`) before the final run.

**Matrix:** `experiments/phase8_memory.json`.
- 39 configurations from the memory block (8300-8449): 13 each of billet,
  cylinder and irregular. One unit in two has a single medium injected
  failure (F05, F07, F14 in turn), so stored failure experience can
  matter.
- 12 controllers: `tuned-v3`, `memory-disabled-v3`, `memory-hybrid-v3`
  (original store), hybrid on `x25a`, `x25b`, `x50a`, `x100`, `div450`
  and `nofail`, and hybrid on `x100` consulting memory only at grip, only
  at carry or only at insertion: 468 episodes (the plan said 40 units and
  480; 39 keeps the parts balanced).

**Primary:** hybrid on `x100` against hybrid on the original store
(does more, targeted experience change outcomes?), ordered paired outcome
and exact sign test over 39 units.

**Secondary (Holm-adjusted together):**
- `x100` against `tuned-v3`;
- `div450` against the original (same size, more diversity);
- `nofail` against `x100` (the failure experience);
- each restricted controller against `memory-disabled-v3`.

**Descriptive:** completion by store size (x25a, x25b, x50a, x100) as a
curve with per-point bootstrap intervals, without a trend test; the two
25 % draws show how much the selection alone matters; decisions changed,
abstained and their reasons by store; retrieval time per decision
(`selector_calls_s`) and store size on disk.

**Interpretation, fixed in advance:**
- "More experience helps" requires `x100` to beat the original store, and
  the size curve to rise. A rise in changed decisions without a rise in
  outcomes is not a benefit.
- "Diversity matters more than size" requires `div450` to beat the
  original store at equal size.
- A choice point contributes only if its restricted controller beats
  `memory-disabled-v3`.

## E. Multiple failures (item 29)

**Preliminary (development, `experiments/phase8_multiple_dev.json`).**
One `tuned-v3` episode per combination at default timing: both failures
of every pair were injected and logged, and the safety audit
(`failures.safety_audit`) found nothing. Two of the four completed.

**Matrix:** `experiments/phase8_multiple.json`.
- 24 units from the multiple block (8450-8599): 8 failure sets × billet,
  cylinder and irregular. The sets are orientation+friction (two sets,
  default timing), and fixture+grasp, disturbance+seating and
  obstacle+slip, each at default and at during-recovery timing.
- Phase 7's substitutions apply (F02 and F10 on the cylinder use the
  irregular part), so the units are 12 irregular, 8 billet and 4
  cylinder.
- Each unit runs in three conditions: the pair combined, the first
  failure alone and the second alone (alone always at default timing).
  The single-failure conditions use Phase 7's single-failure path
  unchanged.
- Run by `tuned-v3`, `memory-hybrid-v3` and `memory-disabled-v3`: 216
  episodes, all at medium severity.

**Primary:** hybrid against tuned in the combined condition, over the 24
units (ordered paired outcome, exact sign test).

**Secondary:** hybrid against `memory-disabled-v3` in the combined
condition; for each controller, combined against the worse of the two
single-failure outcomes of the same unit (the interaction cost; paired by
unit, descriptive interval).

**Descriptive:** per combination and timing: completion, unsafe episodes,
recovery attempts, budget exhaustion, whether a held failure fired, the
per-failure verdicts (an upper bound, see item 28), and the safety audit
of every record (any audit finding is reported).

**Interpretation, fixed in advance:**
- Memory "handles interacting failures better" only if hybrid's combined
  outcome is better than tuned's, and also better than disabled's.
  Recovery itself is the shared reactive-v2 for every controller, so
  memory can act only through its grip, carry and insertion choices.
- 24 units are preliminary; a null result is inconclusive.

## F. Degradation (item 35)

**Calibration (8-calibration seeds, `tuned-v3`, not part of any
comparison).** `experiments/phase8_degradation_calibration.json`: one
8-cycle sequence per condition for billet and irregular (32 cycles; the
plan said 16). Data: `docs/data/phase8_degradation_calibration.json`. The
question was only whether the declared schedule (`wear/1`) makes late
cycles measurably harder without making the cell inoperable. It does,
mildly and in the expected places: with the pads at 0.53 of the part's
friction (cycle 6) the irregular part slipped 5 mm at the lift; with the
clamp at 0.57 of its force (cycle 6) the jaw-force check refused the
clamp; other stops (output settling, an IK stall at the door) also occur
in new equipment. The schedule is kept unchanged. Its effect is small, so
differences between controllers are expected to be small too.

**Matrix:** `experiments/phase8_degradation.json`.
- 2 conditions (`grip-wear`, `equipment-wear`) × 6 sequences (billet,
  cylinder, irregular, twice) × 8 cycles, seeds from the degradation block
  (8600-8749), 96 cycles.
- Four controllers run every sequence: `tuned-v3`,
  `conventional-online-p8` (item 33), `memory-hybrid-v3` (frozen memory)
  and `memory-hybrid-updating-p8` (item 34): 384 episodes.
- Every controller gets the same parts, seeds and wear at every cycle. A
  learning controller is built per cycle from its own job's completed
  earlier cycles only.

**Unit:** the sequence (12). Cycles of one sequence are not independent
for the learning controllers.

**Primary:** `memory-hybrid-v3` against `tuned-v3`: per sequence, the
difference in completed cycles; exact two-sided sign test over the 12
sequences.

**Secondary (Holm-adjusted together):**
- `memory-hybrid-updating-p8` against `memory-hybrid-v3` (does updating
  help?);
- `conventional-online-p8` against `tuned-v3` (does conventional
  adaptation help?);
- `memory-hybrid-updating-p8` against `conventional-online-p8` (learning
  memory against learning conventional control).

**Descriptive:** completion, unsafe episodes, recovery attempts and time by
cycle (wear step) and controller; carry choices by cycle; for the updating
memory, the experiences added, the decisions they changed and whether a
changed decision's outcome was better (local outcome) than the frozen
memory's on the same cycle.

**Interpretation, fixed in advance:**
- With 12 sequences, only a large and consistent difference can be
  significant (two-sided sign test at 0.05: 6 of 6 untied sequences, or 9
  of 10); the result is labelled preliminary.
- Updating memory "adapts to degradation" only if it completes more
  late cycles (4-7) than frozen memory and the decisions that its new
  experiences changed were followed by better local outcomes.
- If neither learning controller beats its non-learning counterpart, the
  degradation in this simulation is not one that choosing among the
  offered options can compensate for.

## G. Experience transfer (item 38)

**Second cell:** `cell-b` (`phase8.workcell`, item 36): the robot is
mounted 30 mm along +x, 20 mm along -y and 20 mm higher, and the vise sits
(+15, -10) mm off; everything else is the same cell.

**Stores:**
- *source*: the frozen original store (`memory-hybrid-v3`), all
  experience from the original cell;
- *target*: only experience collected in cell-b by
  `experiments/phase8_transfer_population.json` (item 37, 120 episodes,
  8-transfer-population seeds), read by `memory-hybrid-p8-target`.

**Matrix:** `experiments/phase8_transfer.json`.
- 30 configurations from the transfer block (8750-8899): 10 each of
  billet, cylinder and irregular, no injected failure, all in cell-b.
- Run by `tuned-v3`, `memory-disabled-v3` (no store), `memory-hybrid-v3`
  (source) and `memory-hybrid-p8-target` (target): 120 episodes.

**Primary:** source against no store (does experience from another cell
help, or harm, here?), ordered paired outcome and exact sign test over 30
units.

**Secondary (Holm-adjusted together):** target against no store; target
against source; source against `tuned-v3`.

**Descriptive:** the retrieval distance of cell-b contexts to the source
store (position features move with the layout, which can make the
source's experience look unfamiliar to similar-context retrieval);
decisions changed and their reasons; completion, safety and time by part.

**Interpretation, fixed in advance:**
- Experience transfers positively if source beats no store, and harms if
  no store beats source (negative transfer).
- Experience is cell-specific if target beats source.
- 30 units are preliminary; a null result is inconclusive.
