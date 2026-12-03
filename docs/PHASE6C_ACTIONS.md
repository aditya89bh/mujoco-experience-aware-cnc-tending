# Phase 6C: action-parameter inventory (item 01)

**The question.** This inventory asks which parameters of the existing
grasp, transport and insertion primitives can already be varied. It
also records what has to be extended so that memory can choose *how*
an action is performed, not only *which* action is performed.

**Scope.** It covers the nominal cycle (`tending/cnc.py`), the
primitives (`manipulation/grasping.py`, `manipulation/planning.py`,
`manipulation/trajectory.py`) and the recovery actions (`recovery/`).

## What exists today

| Parameter | Where | Current value | Varied today? |
| --- | --- | --- | --- |
| Grip position on the part | `Manipulator._grasp_pose` | always the part centre (x, y) | no |
| Grip depth | `GraspSettings.engagement_m` | 15 mm below the top face | no (one setting per run) |
| Grip orientation: closing direction | `CncCell.grasp_rotations` | fingers close along world ±x | the two mirrored directions, first that plans |
| Grip orientation: wrist tilt | `GRASP_TILT_DEG` | 30° toward the door | no (reachability study found 30° feasible for every part) |
| Grip yaw for a rotated part | `recovery.grasp.grasp_candidates` | nominal ± observed yaw, billet ±90° | recovery only |
| Carrying speed and acceleration | `Manipulator.held_limits` | `HELD_LIMITS` 0.15 m/s, 0.5 m/s² | recovery halves it after a slip (`CAREFUL_LIMITS`) |
| Free-arm speed and acceleration | `MotionLimits()` | 0.5 m/s, 2.0 m/s² | no |
| Machine approach: door waypoint | `DOOR_VIA_Y` | y = -0.42 m at the above-seat height | no |
| Machine approach: above-seat height | `APPROACH_HEIGHT_M` | 0.10 m | recovery `REPLAN reroute` raises re-entry 5, 7.5 or 10 cm |
| Insertion | `CncCell.insert` | align at the current height, then a vertical descent | no |
| Insertion: seat gap / press | `SEAT_GAP_M`, `SEAT_PRESS_M` | 1 mm from the fixed jaw, 1.5 mm press | no |
| Trajectory | `MotionPlanner.joint_move / linear_move / joint_route` | minimum-jerk, collision-checked; RRT-Connect for the door route | planned fresh every time |

**Recorded today.** Recovery experiences record the action name, its
variant and the parameters of its proposal (`memory.action`). They do
not record:

- the grip actually used (rotation, position, depth);
- the speed limits that were in force;
- which version of the primitive executed the action.

The last gap caused the Phase 6B harm.

## Preliminary probe (exploratory, not a result)

This was a small probe of carrying speed before any design work, to see
whether the choice is meaningful at all.

- **Setup.** A fault-free cycle, development seed 3001 (6b-development
  partition), a single spawn per part. Mass and friction were overridden
  in the workcell configuration. The probe is exploratory and will be
  repeated formally on Phase 6C development seeds in item 14.
- **Measurement.** Completion of the full cycle with the held-transfer
  limits replaced.

| Carrying limits (m/s, m/s²) | billet | cylinder | irregular | Cycle time when completed |
| --- | --- | --- | --- | --- |
| 0.15, 0.5 (validated) | 4/4 | — | — | about 120 s |
| 0.20, 0.75 | 4/4 | 4/4 | 4/4 | about 104 s |
| 0.25, 1.0 | 1/4 | 0/4 | 4/4 | about 94 s |
| 0.30, 1.5 | 0/4 | 0/4 | 0/4 | — |
| 0.40, 2.0 | 0/4 | — | — | — |

**How to read the table.**

- Each cell covers mass 0.25 or 1.0 kg × friction 0.3 or 0.8.
- "—" means not probed.
- The 0.15 m/s and 0.40 m/s rows were probed on the billet only.
- At mass 2.0 kg every billet grasp failed its force check before any
  carry, whatever the speed or friction.

**What fails, and why it is a real choice.**

- Every failure was the same: the in-hand slip monitor (5 mm) stopped
  the door route. The part was not dropped.
- Within this range, mass and friction barely changed the outcome, but
  part shape did.
- Faster carrying saves 15-25 s of a roughly 120 s cycle. The fastest
  safe setting differs by shape, and no measurement the controller has
  before the carry predicts it.

## What must be extended

1. **One representation of how an action is performed** (item 02):
   - grip: position offset, depth, closing direction, tilt;
   - carry: speed and acceleration limits;
   - insertion: approach height, entry waypoint, alignment, descent
     speed.

   Each parameter gets declared limits.
2. **Generation of feasible options** for each choice point (item 03),
   using the existing planners and checks.
3. **Validation** of each option before execution (item 04): joint and
   gripper limits, collision, interlocks and the validated speed
   envelope.
4. **Recording of the executed parameters** and of the primitive
   implementation version with each experience (item 05).
5. **Choice points in the nominal cycle.** Today parameters change only
   inside recovery. Phase 6C adds three choice points at stage entry:
   - acquisition (grip);
   - carrying (speed);
   - machine loading (approach and insertion).

   Both the conventional and the memory controller choose at these
   points from the same generated options.

**What stays unchanged.** The v1 and v2 controllers keep the existing
cell and the fixed parameters. Nothing in the frozen v1 or v2 sources
changes.
