# Phase 6C: transport experiment (items 11-15)

This experiment uses the matrix `experiments/strategy_carry_6c.json`
(carry-compare-1). It runs six carrying options on 12 development
configurations (3 parts, 4 seeds each), with mass, friction, centre of
mass and starting yaw sampled from each seed, for 72 episodes. Grip and
insertion are nominal, the episodes are fault-free, and reactive-v2
recovery is active. It was run from commit `e9612f5`, after the grip fixes.
The matrix was declared before execution.

The carrying options are:

| Option | Speed (m/s) | Acceleration (m/s²) |
| --- | --- | --- |
| careful | 0.075 | 0.25 |
| validated (nominal) | 0.15 | 0.5 |
| brisk | 0.20 | 0.75 |
| brisk-gentle | 0.20 | 0.40 |
| fast | 0.25 | 1.0 |
| fast-gentle | 0.25 | 0.50 |

The minimum-jerk profile is symmetric, so deceleration equals acceleration.

## Results

| Option | Completed | Carry first time | Unsafe stop | Mean time completed (s) |
| --- | --- | --- | --- | --- |
| careful | 5 / 12 | 11 | 0 | 184.9 |
| validated | 6 / 12 | 12 | 0 | 121.5 |
| brisk | 6 / 12 | 11 | 1 | 104.4 |
| brisk-gentle | 6 / 12 | 11 | 1 | 104.5 |
| fast | 6 / 12 | 6 | 0 | 114.5 |
| fast-gentle | 6 / 12 | 6 | 0 | 114.6 |

"Carry first time" means the part reached the seat approach with no slip
failure, no recovery and no drop.

Lowering the acceleration at the same speed (the gentle variants) changed
nothing measurable. These carries are speed-limited, and the 5 mm slip
monitor fired in the same episodes.

### Where carrying speed matters

- **The fast carry depends on the part's shape.** The part slipped out of
  limits during the fast carry on all 4 cylinders. On billets and
  irregular parts it slipped once in 4 each (billet 6134, irregular 6194).
  Where it did not slip, the fast carry completed about 9 s faster per
  cycle than brisk and about 25 s faster than validated. Where it slipped,
  recovery re-grasped and carried carefully, which cost 35-50 s or ended
  the episode.
- **The slip measured while lifting does not predict a fast-carry slip.**
  Billet 6134 slipped at only 0.38 mm of lift slip, and the cylinders
  that slipped had 0.50-0.57 mm, the same as the parts that did not. Mass
  and friction do not separate the cases either (billet 6078: 1.11 kg,
  μ 0.35, fast fine; cylinder 6155: 0.45 kg, μ 0.93, fast slips). The
  separating property found here is the part's shape.
- **Slower does not always win.** The careful carry completed the fewest
  configurations (5) and took 60-80 s longer. On irregular 6194 and 6195
  it overran the 60 s stage budget. Validated was the only option with no
  carry failure at all, and it completed no more configurations than
  brisk.
- **One unsafe stop:** brisk on irregular 6194 (1.10 kg, μ 0.56, turned 6.7
  degrees), where the part slipped 5 mm in the grasp.

### Failures that do not depend on the carry

Six configurations failed whatever the speed:

- **Two heavy billets** (6081 and 6134, about 1.15 kg) failed to settle
  when placed at the output: "did not settle within 1.0 s (TCP error 2.0
  mm)".
- **Three varied cylinders** (6035, 6133 and 6140) were rejected at
  clamping because the part was not seated within tolerance. This is the
  same cylinder seating limit found in the grip experiment.
- **Irregular 6194** (1.10 kg, turned 6.7 degrees) slipped at every speed
  except validated, and with validated it then failed at seating.

## Headroom for memory (`analysis.strategy_headroom`)

The reactive-v3 pick is computed from each configuration's recorded lift
slip. It is brisk when the slip is at most 1 mm, as in 11 configurations,
and validated on billet 6046, where the slip was 1.4 mm.

| Measure | Count |
| --- | --- |
| Configurations where outcomes differ by option | 12 / 12 |
| Best option depends on the configuration | yes (fast, brisk or validated) |
| reactive-v3 pick not among the best | 7 / 12 |
| ...on completion | 1 (cylinder 6133: only fast and fast-gentle completed, after recovery; brisk was rejected at clamping) |
| ...on safety | 1 (irregular 6194: brisk ended unsafe; validated ended safe, though it did not complete) |
| ...on time only | 4 (fast was 8.4-9.2 s faster on billet 6147 and irregular 6078 and 6090, and 25.1 s faster than validated on billet 6046) |
| ...on the local step only | 1 |
| Nominal (validated) not among the best | 11 / 12 |

This is the first choice point with headroom for memory. The fast carry
saves about 9 s per cycle on billets and irregular parts but fails on
cylinders. The cell's measurements at the choice point (lift slip, finger
force, grasp) do not reveal this, but recorded experience per shape
could. The completion and safety losses are single cases, one of them
after recovery, and are not a pattern.

## Integrity (item 15)

- The chosen limits are the ones applied to every held motion, and a
  choice never raises limits that recovery has lowered
  (`test_strategy_carry.py`).
- A drop is a carry failure and an unsafe episode whatever the evaluator
  reports (`test_strategy_transport.py`).
- Carry stability is measured from lift to release (`test_strategy_carry.py`).
- Re-running the recorded episode billet 6147 with the fast carry
  reproduces it exactly: the same success, cycle time and carry outcome
  (`test_strategy_transport.py`, skipped where the results file is
  absent).
