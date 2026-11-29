# Reachability and workcell layout

Reproduce (about 6 minutes on one CPU core, MuJoCo 4.0.1):

```sh
cnc-reachability --layouts --seeds 24 --rng-seed 0 --out results/reachability
```

## Method

- **Targets.**
  - Input tray: grasp, then lift.
  - Output tray: place, then retreat.
  - Vise: seat with a held part, followed by a 100 mm lift and exit through
    the door; and release and retreat without the part.
- **Grasp.** The TCP grips the top 15 mm of the part. Six gripper
  orientations: fingers closing along x or y, yaw-flipped, plus x-closing
  grasps tilted 30° about the closing axis. The vise uses the four x-closing
  orientations, because it clamps along y.
- **IK.** 24 starts per target (the home posture plus 23 seeded random
  configurations). Converged solutions within 0.05 rad of each other count as
  one distinct solution.
- **Path check.** Every distinct solution with sufficient clearance is checked
  along its complete Cartesian segments, every 5 mm or less.
- **Acceptance.**
  - Position error < 1 mm and orientation error < 0.01 rad.
  - No joint-limit violations.
  - ≥ 10 mm clearance for every non-task pair: self, workcell, and the held
    part against the workcell.
  - Task contacts may come closer but must not penetrate by more than
    1.5 mm. These are the fingers around the part and the part on its tray or
    in the fixture.

Counts are sampling-based: they show that feasible solutions exist and how
often they are found, not that the solution space has been enumerated.

## Adopted layout (Phase 3.2)

Relative to Phase 2:

- The machine roof is 200 mm higher (inside height 0.645 m), with the walls
  and the sliding door extended to match.
- The vise is 100 mm closer to the door.
- The irregular part sits on the input tray rotated 90° about z, so the
  gripper closes across its 70 mm side and the vise clamps its 80 mm side.
- The home posture has joint 1 at π/2, placing the arm over the table between
  the trays. The previous home hovered over the machine roof with 10.5 mm
  clearance and touched the door after a 0.15 rad rotation.

Results at the nominal fixture position. Tray columns are valid complete
paths / distinct solutions; vise columns are valid complete paths.

| Part | Input tray | Output tray | Vise load | Vise unload | Best vise path clearance |
| --- | --- | --- | --- | --- | --- |
| Billet | 36 / 56 | 36 / 36 | 3 | 3 | 22.4 mm |
| Cylinder | 40 / 62 | 35 / 35 | 2 | 2 | 10.6 mm |
| Irregular (rotated) | 41 / 61 | 37 / 38 | 4 | 4 | 23.0 mm |

Across all 15,840 IK attempts in this run (5,648 converged), every converged solution was
within 0.10 mm and 0.001 rad of its target, with zero joint-limit
violations.

### Supported fixture offsets

The validated range of ±30 mm in x and y is retained. In the full study,
every axis extreme and all four corners have 2-5 valid load and unload paths
for every part. An additional sweep in 10 mm steps along each axis gave the
same result.

| Region | Best path clearance |
| --- | --- |
| x ≤ 0 and y ≤ 0 (toward the robot side and the door) | 22-23 mm |
| x > 0 or y > 0 | 10.4-10.8 mm |
| Cylinder at nominal | 10.6 mm |

The positive offsets and the cylinder pass with little margin. In the
positive offsets, only the tilted grasps clear the roof. Later manipulation
work should prefer nominal or negative offsets.

`tests/test_reachability_study.py` requires load and unload paths for every
part at nominal, as a regression gate.

## Alternatives considered

**B (adopted): raised roof and vise toward the door.** This is two
dimensional changes with no moving roof parts, and it gives 22-23 mm best
clearance for the billet and the irregular part.

**A: wrap-over door,** with the Phase 2 roof height and the front strip of
the roof opening with the door. It was evaluated against the Phase 2
geometry with openings of 150-350 mm and the vise moved 0-100 mm:

- Openings up to 250 mm produced no valid paths for the billet or cylinder.
- A 350 mm opening (half the roof depth) with the vise 100 mm forward
  produced 7-10 paths per part, with best seat clearance of 10.8-13.9 mm for
  the billet and cylinder.

In the final layout study (with the new home posture and taller walls), the
350 mm wrap-over variant gives 2-3 paths per part at 10.4-10.6 mm best
clearance. It needs a roof panel that moves with the door and has about half
B's clearance margin.

**Phase 2 layout,** for comparison: no vise path for any part. The roof
blocks the wrist (`link5`/`link6`) at every seat pose. See the Phase 3.1 log
for the full analysis.

## Limitations

- Static kinematic checks along fixed straight segments. This is not a
  planner, so an infeasible segment does not prove that no path exists.
- Executed motion is validated separately, by actuator tracking in
  `tests/test_execution.py`.
- Grasp tilts are limited to 0° and 30°.
- Clearance uses MuJoCo's convex collision geometry, not the visual meshes.
