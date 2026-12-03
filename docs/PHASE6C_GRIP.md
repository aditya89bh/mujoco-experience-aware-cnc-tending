# Phase 6C: grip experiment (items 06-10)

Each configuration is one part with one 6c-development seed and the
physical variation sampled from that seed (mass, friction, centre of mass,
starting yaw; hidden from every controller). Every grip option is run on
every configuration from the same reset state, with carrying and insertion
held at their validated nominal values. The runs are fault-free (nothing is
injected) and use reactive-v2 recovery. Matrices are declared in
`experiments/` before execution, and raw records are written to
`results/strategy/*.jsonl` (git-ignored).

## grip-compare-1 (pre-fix, validation/1)

The matrix is `experiments/strategy_grip_6c.json`: 3 parts, 4 seeds each
and 14 grip options, for 168 episodes, all of which ran. It was run from
commit `5c2712f`.

| Grip | Executed | Completed | First-attempt grasp | Unsafe |
| --- | --- | --- | --- | --- |
| centred (nominal) | 12 | 3 | 7 | 0 |
| offset +-4 mm | 12 / 10 | 3 / 3 | 7 / 6 | 0 |
| offset +-8 mm | 8 / 6 | 3 / 2 | 5 / 4 | 0 |
| offset +-16 mm | 8 / 6 | 1 / 1 | 5 / 4 | 0 |
| shallow / deep | 12 / 12 | 4 / 2 | 7 / 7 | 0 |
| tilt 20 / 25 / 35 / 40 | 12 each | 3 / 4 / 2 / 2 | 7 each | 0 |
| mirrored | 12 | 0 | 7 | 0 |

"Executed" is below 12 where the offset was not geometrically valid for
the part. A pair of values such as "12 / 10" lists the two variants in the
order given in the row.

The headroom analysis compares the nominal grip with the best option per
configuration. The nominal grip was among the best options in 8 of 12
configurations. It lost on completion in 2: billet 6084, where offset +8
mm completed, and billet 6112, where tilt 25 completed. It lost on time
alone in none, and never on safety.

### Why this run cannot answer the grip question

Most failures did not depend on the grip at all:

- **Grasp rejected for every grip.** This happened on 5 configurations
  (cylinder 6066 and 6091, irregular 6031, 6083 and 6139). The grasp
  check reported, for example, "finger width 71.4 mm, expected 79.3 mm". The cause was a starting yaw. There
  were two defects:
  1. **Item 08 (fix 08b).** The starting-yaw variation was compiled into
     the part's configured orientation. `CncCell` takes the orientation the
     part has at the start as the one to seat it in. So the cell planned to
     seat each turned part turned, and the turn itself could not be
     measured as a deviation.
  2. **The shared width check (fix 09b).** It expected the part's
     dimensions projected on the closing direction. A cylinder is round
     about its axis, so a cylinder turned 7.5 degrees was expected to be
     12 % wider than it is.
- **Clamp verification failed on heavy billets for every grip but one
  each** (6084, 6112, 6166, all 0.76-1.14 kg; on 6166 for every grip). The measured jaw forces were 190 and
  172-178 N, against the 180 N (90 %) verification threshold. The fixed
  jaw reads less than the movable jaw as the part's weight increases. This
  is a physical limit of the cell's clamp check at these masses, not a
  defect, and it is left unchanged: no grip, carry or insertion option
  changes it.
- **Clamp verification failed for every grip on the light cylinder 6023**
  (0.23 kg): "part 2.1-2.3 mm from the seat" at clamping. The cylinder
  was displaced while the jaws closed, whatever the grip. As above, no
  option in the menu acts on this.
- **Offsets of +-16 mm and the mirrored grip failed to plan a loading
  route** for the part held that way. Validation/2 (fix 04b) now rejects
  these grips before anything moves.

The two completion "wins" of non-nominal grips were billets whose clamp
force landed either side of the threshold by a few newtons. They are not
evidence that the grip matters.

All grip-compare-1 records are kept. The post-fix re-run on the same
configurations is grip-compare-2 (`experiments/strategy_grip_6c_postfix.json`),
which adds the measurement-based yaw-aligned grip (07b).

## grip-compare-2 (post-fix)

The matrix is `experiments/strategy_grip_6c_postfix.json`. It uses the
same 12 configurations as grip-compare-1 and the 14 grips, plus the
yaw-aligned grip, for 180 episodes. It was run from commit `e9612f5`, after
fixes 04b, 08b and 09b. A grip that validation rejected in a configuration
is recorded as not executed, so the totals differ.

| Grip | Executed | Completed | First-attempt grasp | Unsafe stop | Mean time (s) |
| --- | --- | --- | --- | --- | --- |
| centred (nominal) | 10 | 6 | 9 | 0 | 123.6 |
| yaw-aligned | 8 | 5 | 8 | 0 | 124.3 |
| offset -4 / +4 mm | 8 / 10 | 4 / 6 | 8 / 9 | 0 | 122.3 / 123.9 |
| offset -8 / +8 mm | 4 / 6 | 3 / 5 | 4 / 5 | 0 | 122.9 / 124.1 |
| offset -16 / +16 mm | 4 / 4 | 1 / 3 | 4 / 3 | **2** / 0 | 125.0 / 127.5 |
| shallow / deep | 10 / 10 | 6 / 5 | 9 / 9 | 0 | 125.9 / 124.2 |
| tilt 20 / 25 / 35 / 40 | 10 each | 6 / 6 / 5 / 5 | 9 each | 0 | 125.7 / 124.1 / 125.2 / 126.5 |
| mirrored | 0 | - | - | - | - |

Mirrored closing is now rejected in every configuration because it leaves
no loading route (validation/2). With a starting turn of 6-8 degrees, the
fixed-orientation grips are also rejected: the part would be 77-80 mm
across the fingers, beyond the 75 mm opening limit. The yaw-aligned grip
is then the only valid grip for every controller.

### Headroom (`analysis.strategy_headroom`, conventional = reactive-v3)

| Configuration | Mass (kg) / friction / yaw (deg) | Completed / executed | Best | reactive-v3 pick | Pick among best? |
| --- | --- | --- | --- | --- | --- |
| billet 6084 | 0.81 / 0.52 / 3.3 | 12 / 14 | offset -8 mm | yaw-aligned | yes |
| billet 6112 | 0.76 / 0.48 / 2.8 | 14 / 14 | tilt 25 | yaw-aligned | yes |
| billet 6159 | 0.51 / 0.85 / -1.5 | 12 / 13 | tilt 25 | yaw-aligned | no: 3.4 s slower |
| billet 6166 | 1.14 / 0.36 / -1.3 | 0 / 13 | (none completes) | yaw-aligned | no: local step only |
| cylinder 6023 | 0.23 / 0.69 / 0.9 | 0 / 9 | (none completes) | centred | yes |
| cylinder 6066 | 0.36 / 0.94 / 4.5 | 0 / 9 | (none completes) | centred | yes |
| cylinder 6091 | 1.13 / 0.63 / -7.5 | 0 / 9 | (none completes) | centred | yes |
| cylinder 6152 | 0.53 / 0.48 / -2.1 | 9 / 9 | offset +4 mm | centred | yes |
| irregular 6031 | 0.27 / 0.41 / 2.9 | 11 / 11 | yaw-aligned | yaw-aligned | yes |
| irregular 6083 | 1.07 / 0.32 / 7.6 | 0 / 1 | yaw-aligned (only valid) | - | - |
| irregular 6139 | 0.75 / 0.73 / 7.3 | 0 / 1 | yaw-aligned (only valid) | - | - |
| irregular 6174 | 0.79 / 0.81 / 1.5 | 8 / 11 | offset +8 mm | yaw-aligned | no: 3.1 s slower |

### Does the best grip change with conditions?

**Do outcomes differ between grips?** Yes, in 10 of 12 configurations,
but mostly through failures of particular grips rather than successes of
others:

- On billets 6084 and 6159, the 16 mm offset grip led to finger-jaw
  contact during clamping (unsafe stops).
- On irregular 6174, three grips could not withdraw clear of the part.

No grip rescued a configuration in which the centred or yaw-aligned grip
failed to complete.

**Does the best grip depend on the configuration?** Nominally yes: the top
grip ranges over offsets, tilt 25 and yaw-aligned. But wherever an episode
completed, the top grips lie within about 3.5 s of each other, against a
cycle time of about 124 s.

**Does the conventional pick (reactive-v3) lose?** In 3 of 10 decidable
configurations:

- twice on time alone, by 3.4 s and 3.1 s;
- once on the first-attempt grasp in a configuration that no grip
  completes.

It never loses on completion or safety. For the grip, memory can at most
save a few seconds per cycle on these configurations.

**What still fails does not depend on the grip.** Clamp verification fails
on the heavy billet 6166 with every grip, and three of the four varied
cylinders fail at clamping, 2.1-2.9 mm from the seat. The cylinders seat
within 0.5 mm when nominal, so this comes from their varied mass, friction
or centre of mass, not from the grip. Irregular parts turned more than 7
degrees fail at seating with the only valid grip. No grip option acts on
any of these, and they are reported as limits of the cell under these
variations.
