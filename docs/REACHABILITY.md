# Reachability and layout study (Phase 3.1)

Reproduce (about 4 minutes, MuJoCo 4.0.1):

```sh
cnc-reachability --layouts --seeds 24 --rng-seed 0 --out results/reachability
```

## Method

- **Targets.** Input tray grasp; output tray place; vise seat with a held part;
  vise release and retreat without it. The TCP grips the top 15 mm of the part.
- **Orientations.** Six per tray target: fingers closing along world x or y,
  each yaw-flipped, plus x-closing grasps tilted 30° about the closing axis.
  The tilt keeps the pads flat on a level part and leans the wrist toward the
  door. The vise uses only the four x-closing orientations, because its jaws
  clamp along y.
- **IK.** Damped least squares from the home posture plus 23 seeded random
  configurations per target and orientation. Converged solutions within
  0.05 rad of each other count as one distinct solution.
- **Pose check.** Every distinct solution is checked with the held or unheld
  part, with the door open.
- **Path check.** Each clear solution must also complete its Cartesian
  segments, checked every 5 mm:
  - input tray: descend 100 mm, then lift 100 mm while holding the part;
  - output tray: lower while holding, then retreat 100 mm;
  - vise: a 100 mm vertical lift, then a straight move out through the door
    to y = −0.42 m.
- **Acceptance.**
  - Position error < 1 mm and orientation error < 0.01 rad.
  - No joint-limit violation.
  - ≥ 10 mm clearance for every non-task pair: self, workcell, and the held
    part against the workcell.
  - Task contacts may be closer but must not penetrate by more than 1.5 mm.
    These are the fingers around the part and the part on its tray or in the
    fixture.

Counts come from sampling: they show how often a feasible configuration is
found, not a complete enumeration of the solution space.

## Results: Phase 2 layout

**IK.** 15,840 attempts in the full study, 37 % converged. Most non-converged
attempts started from random configurations that cannot reach the target.
Every converged solution was within 0.10 mm and 0.0009 rad of its target, with
zero joint-limit violations.

**Trays (nominal offset).** Valid complete paths / distinct solutions over all
orientations:

| Part | Input tray grasp + lift | Output tray place + retreat |
| --- | --- | --- |
| Billet | 34 / 57 | 41 / 41 |
| Cylinder | 36 / 57 | 38 / 38 |
| Irregular | 29 / 57 | 42 / 42 |

The trays are adequately reachable. Input-tray failures are mostly the lift
taking `link3`/`link4` within 10 mm of the machine's left wall.

**Vise.** No layout-preserving configuration has a valid path.

| Part, fixture offset (mm) | Seat IK converged | Seat poses ≥ 10 mm | Valid paths | Best seat clearance (mm) |
| --- | --- | --- | --- | --- |
| Billet 0, 0 | 26 / 96 | 2 | 0 | 10.4 |
| Cylinder 0, 0 | 26 / 96 | 0 | 0 | −36.8 |
| Irregular 0, 0 | 25 / 96 | 2 | 0 | 10.4 |
| Any part, +30 mm x or +30 mm y | 21-24 / 96 | 0 | 0 | −38 to −64 |
| Any part, −30 mm x or −30 mm y | 25-28 / 96 | 2 | 0 | 10.4-10.8 |

The obstruction is the machine roof (underside at z = 0.855 m) against the
wrist (`link5`, `link6`, sometimes `link4`):

- Every vertical-grasp seat pose penetrates the roof by 37-93 mm.
- Only the 30° tilted grasps clear it, by 10.4 mm, and then only for the
  shorter parts.
- Their 100 mm lift brings `link6` within 10 mm of the roof, so no path is
  valid.
- The cylinder is 10 mm taller, which raises the wrist further, so no seat
  pose clears the roof.
- Positive fixture offsets move the vise deeper into the enclosure and make it
  unreachable.

## Layout alternatives (study-only model edits, nominal offset)

| Alternative | Billet: seat poses ≥ 10 mm / valid paths | Cylinder | Irregular | Best seat clearance (mm) |
| --- | --- | --- | --- | --- |
| Baseline | 2 / 0 | 0 / 0 | 2 / 0 | 10.4 |
| Base +150 mm toward machine (x) | 1 / 0 | 1 / 0 | 1 / 0 | 10.4-10.8 |
| Base raised 150 mm | 0 / 0 | 0 / 0 | 0 / 0 | −43 |
| Vise 100 mm toward door (−y) | 2 / 0 | 2 / 0 | 2 / 0 | 10.4-10.8 |
| Base toward machine + vise toward door | 2 / 0 | 2 / 0 | 3 / 0 | 10.4-10.8 |
| Roof raised 200 mm | 2 / 1 | 0 / 0 | 2 / 1 | 5.5-10.4 |
| **Roof raised 200 mm + vise 100 mm toward door** | **11 / 5** | **11 / 3** | **11 / 5** | **22.4-23.5** |

Moving or raising the robot does not remove the roof constraint. Raising the
base makes it worse, because the wrist sits higher above the vise. Only the
combination of a higher roof and a vise nearer the door opening gives valid
seat, lift and exit paths for all three parts, with about 22 mm clearance at
the best seat pose. With that change, tray reachability is unchanged.

## Other workcell findings

- **Irregular part grasp.** Gripping across the 80 mm side leaves 1.5 mm of
  open-finger clearance per side, against 6.5 mm for 70 mm grasps. The vise
  needs fingers closing along x, which is the irregular part's 80 mm side in
  its default tray orientation. Options:
  - place it on the tray rotated 90° about z;
  - regrasp it;
  - reduce its x dimension.
- **Fixture offset range.** The validated ±30 mm fixture offset includes
  offsets the arm cannot reach in the Phase 2 layout. Re-validate the range
  after any layout change.
- **Input-tray lift.** It sometimes passes close to the machine's left wall.
  Of the configurations sampled, 29-36 of 57 succeeded, so this is not
  blocking.

## Options for approval (not implemented)

1. **Recommended.** Raise the enclosure roof by about 200 mm and move the vise
   about 100 mm toward the door. This is the only alternative with valid
   paths for every part, and it keeps the robot and tray layout. A roof hatch
   or an open-top enclosure is a variant of this option.
2. Keep the enclosure and develop non-vertical extraction motions, for
   example a short lift followed by a diagonal exit under the roof edge. This
   is not evaluated here. Baseline seat poses have at most 10.4 mm clearance,
   so any such path would have almost no margin.
3. Change the machine concept to horizontal front loading through the door,
   with the fixture reoriented. This is a larger redesign of the fixture and
   grasp strategy.

## Limitations

- Static kinematic checks only. Actuator tracking, dynamics and contact
  during motion are not simulated.
- Paths are fixed straight segments between hand-chosen waypoints. This is
  not a planner, so an infeasible segment does not prove that no path exists.
- Grasp orientations are limited to 0° and 30° tilt. Other tilts and yaw
  angles were not sampled.
- Clearance uses MuJoCo's convex collision geometry for the Panda, not the
  visual meshes.
