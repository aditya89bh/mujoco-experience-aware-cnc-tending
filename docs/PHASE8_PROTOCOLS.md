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
