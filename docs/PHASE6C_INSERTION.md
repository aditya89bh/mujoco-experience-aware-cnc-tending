# Phase 6C: insertion experiment (items 16-20)

This experiment uses the matrix `experiments/strategy_insertion_6c.json`
(insertion-compare-1). It runs eleven insertion options on 12 development
configurations (3 parts, 4 seeds each), for 132 episodes. Each
configuration samples the part's mass, friction, centre of mass and
starting yaw from its seed. The fixture is also varied: the vise is placed
up to 10 mm off in x and y, which the cell measures, and the jaw friction
is set between 0.5 and 1.0, which it does not measure. Grip and carry are
nominal, the episodes are fault-free, and reactive-v2 recovery is active.
The run used commit `6abbbbe`, after the insertion fixes (18b). The matrix
was declared before execution.

## Results

| Option | Completed | Insertion first time | Unsafe | Recovery attempts | Mean time completed (s) |
| --- | --- | --- | --- | --- | --- |
| nominal | 9 / 12 | 4 | 0 | 19 | 125.8 |
| **staged** (align 30 mm above, settle 0.3 s) | 9 / 12 | **9** | 0 | **11** | **122.6** |
| high-entry | 8 / 12 | 5 | 0 | 14 | 125.1 |
| low-entry | 8 / 12 | 4 | 0 | 17 | 124.4 |
| near-door | 8 / 12 | 4 | 0 | 16 | 124.7 |
| from-left | 9 / 12 | 5 | 0 | 18 | 131.4 |
| from-right | 10 / 12 | 5 | 0 | 18 | 125.8 |
| angled-10 | 9 / 12 | 4 | 0 | 21 | 124.9 |
| angled-20 | 9 / 12 | 4 | 0 | 21 | 125.0 |
| low-align | 8 / 12 | 3 | 0 | 22 | 124.1 |
| slow-descent | 9 / 12 | 5 | 0 | 19 | 128.7 |

"Insertion first time" means the part was seated within tolerance with no
recovery. No insertion option caused an unsafe outcome.

### Staged insertion is the reliable option for billets and irregular parts

| Part | nominal: first time | staged: first time |
| --- | --- | --- |
| billet | 1 / 4 | 4 / 4 |
| cylinder | 1 / 4 | 1 / 4 |
| irregular | 2 / 4 | 4 / 4 |

- **Billets.** With the nominal insertion, the varied billets were seated
  1.5-1.8 mm off. The interlock rejected the load and recovery re-seated
  them, which took 2 recovery attempts and cost 1-6 s. Staged insertion
  seated every billet within 0.45 mm the first time.
- **Irregular parts.** Staged insertion seated all four the first time.
  On irregular 6176 (turned 6.7 degrees, μ 0.36) it was the only option
  that completed: the nominal and most other insertions failed to plan
  the descent within the dynamic limits. On irregular 6061 (turned 7.3
  degrees) staged was 14.9 s faster than nominal, which needed 3 recovery
  attempts.
- **Cylinders.** No insertion option helped. Every option was rejected
  at clamping in 2-3 of the 4 cylinders (cylinders 6067 and 6175 in all
  11 options). This is the same cylinder seating limit found in the grip
  and carry experiments, and the insertion path does not change it.

The approach-direction, angled and entry-height variants did not reliably
beat the nominal insertion. Some of them failed planning on the irregular
parts ("dynamic limits exceeded", or the align clearance).

## Headroom for memory (`analysis.strategy_headroom`)

reactive-v3 picks staged insertion only when the part's measured tilt
exceeds 2 degrees or the grasp needed a retry. Otherwise it picks nominal.
On these configurations it picked nominal in 10 of 12.

| Measure | Count |
| --- | --- |
| Configurations where outcomes differ by option | 12 / 12 |
| Best option depends on the configuration | yes |
| reactive-v3 pick not among the best | 7 / 12 |
| ...on completion | 1 (irregular 6176: only staged completed) |
| ...on safety | 0 |
| ...on time only | 5 (staged 1.3-14.9 s faster: billets 6055, 6108 and 6196, irregular 6061; high-entry 5.7 s faster on cylinder 6085) |
| ...on the local step only | 1 (cylinder 6175: neither completed) |
| Nominal not among the best | 7 / 12 |

### Can a conventional rule capture this?

Yes, most of it. A fixed rule, "always use staged insertion", would have
been among the best options in all 4 billet and all 4 irregular
configurations, and never worse than nominal on completion or safety. On
cylinders it made no difference to completion, except cylinder 6085,
where staged was rejected at clamping and nominal was not.

The cell does not need memory to apply this rule: it uses only the
option's name. This is an **engineering** finding from the development
comparison, not something only memory can supply. The rule is recorded
here and taken into account where the conventional baselines are set
(`docs/PHASE6C_ENGINEERING.md`). reactive-v3 itself stays frozen as
declared at item 24.

## Integrity (item 20)

- Every insertion move is logged with its waypoint and limits
  (`decision["moves"]`), and the executed path follows the chosen option
  (`test_strategy_insertion_execution.py`).
- Insertion is aligned at height, then lowered vertically with the vise
  supports as the only contacts allowed (fix 18b). The diagonal descent
  that clipped the fixed jaw is no longer used.
- The fixture offset is measured by the cell. The jaw friction is not
  observed by any controller.
