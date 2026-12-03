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
