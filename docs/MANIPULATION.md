# Trajectories, grasping and pick-and-place (Phase 3.3–3.5)

## Motion

- **Trajectories** (`manipulation.trajectory`):
  - Rest-to-rest joint segments, or straight TCP lines.
  - Minimum-jerk time scaling: zero velocity and acceleration at both ends.
  - Default limits: 30 % of the Franka datasheet joint velocity, 20 % of its
    acceleration, and 0.15 m/s TCP speed.
- **Validation.** Before execution, every move is checked for joint limits,
  dynamic limits and clearance at least every 0.01 rad of joint motion, with
  the held part's collision geometry. `manipulation.planning` sequences named
  waypoints and picks clear IK solutions; it does not search for paths.
- **Execution** (`manipulation.execution`):
  - The arm is driven only through its position actuators.
  - Each actuator target includes inverse-dynamics feedforward:
    `ctrl = q_ref + (tau_ref + kv·qd_ref) / kp`, with τ from `mj_inverse` on
    a scratch state.
  - Every step is monitored for TCP tracking error (abort above 20 mm), joint
    limits, unexpected contacts, and optional task conditions such as slip.
  - A violation stops the motion and holds the current position. Settling is
    time-bounded.

**Measured tracking.**
- With feedforward, the maximum TCP error across 60 pick-and-place episodes
  was **0.43 mm**.
- In the same probe without feedforward, error reached 20 mm and the motion
  was aborted.
- Repeated execution from a deterministic reset is bitwise identical on one
  machine.

## Grasping

`manipulation.grasping.Manipulator` provides the primitives: approach,
align, close and verify, lift, transport, place, release and retreat.

- **No assistance.** The part is held only by simulated finger contacts:
  there are no welds and no writes to the part's state. Part pose and size
  come from exact simulator state; there is no perception.
- **Gripper.** 20 N per finger by default (validated 15–25 N), with a 2 ms
  timestep.
- **Verification:**
  - contact on both fingers;
  - finger width within 4 mm of the part width;
  - at least 50 % of the configured force on each finger;
  - the open fingers do not push the part during descent (≤ 2 mm);
  - slip in the TCP frame stays ≤ 3 mm, checked every step while held;
  - after lifting, the part no longer touches its support;
  - after release, no finger contact, the part rests on the named support,
    and it is at rest.
- **Detected faults (tested):** an empty grasp, slip under a 60 N
  disturbance, fingers jammed on a part they cannot straddle, release onto
  the wrong support, and an external pull during transport.

**Grasp evaluation** (`cnc-grasp-eval --seeds 20`). Seeds 0–19 per part,
±5 mm spawn jitter; each trial grasps, lifts, holds the part in the air for
1 s, places it back and releases. **60/60 succeeded.** The maximum hold slip
was 0.03–0.14 mm.

On flat faces only the four small fingertip pads touch the part. They stand
1.5 mm proud of the main pad, so the measured normal force on the billet is
13.4 N per finger against the 20 N setting.

## Pick-and-place

`tending.pick_place` runs these states in order:

`identify → open_gripper → approach → align → grasp → lift → transport → place → release → verify_placement → retreat → return_home`

Each state has a simulated-time budget, and the episode stops safely at the
first failure. Placement is verified after 0.5 s of further settling: within
10 mm of the output-tray centre, within 3 mm of the tray surface, tilt
≤ 5°, drift ≤ 1 mm, and contact with the tray.

**Evaluation** (`cnc-pick-place --evaluate 20`), seeds 0–19 per part:

| Part | Success | Placement error (mean / max) | Cycle time (mean) |
| --- | --- | --- | --- |
| Billet | 20/20 | 0.22 / 0.26 mm | 21.1 s |
| Cylinder | 20/20 | 0.66 / 0.69 mm | 20.3 s |
| Irregular (rotated) | 20/20 | 0.73 / 0.84 mm | 20.4 s |

- Overall 60/60. The maximum slip in any episode was 1.47 mm.
- Mean stage times: approach 3.9 s, transport 4.0 s, return home 5.3 s, and
  about 1 s each for align, grasp, lift, place, release and retreat.
- The cycle time reflects the conservative default velocity and acceleration
  limits; it has not been optimised.

## Demonstration

```sh
cnc-pick-place --part billet --seed 0                                      # run and summarise
cnc-pick-place --evaluate 20 --out results/pick_place.json                 # reproducible evaluation
MUJOCO_GL=egl cnc-pick-place --part billet --record videos/pick_place_billet.mp4
cnc-pick-place --part billet --viewer                                      # interactive, needs a display
```

- Use `MUJOCO_GL=osmesa` (Mesa `libosmesa6`) where EGL is unavailable.
- Recording renders the live simulation through a step hook and needs
  `ffmpeg`.
- `videos/` and `results/` are git-ignored.

## Limitations

- **Observation:** exact simulator state stands in for perception, with no
  sensor noise and no occlusion.
- **Evaluation set:** the seeds vary spawn position by ±5 mm only. There is
  no orientation error, no disturbance, and no variation in friction or mass
  during the evaluation. These are nominal-condition results.
- **Motion:** a fixed waypoint sequence with no planner, so paths that need
  detours are not found. Joint moves at the trays rely on validation to
  reject sweeps that collide.
- **Machine:** the CNC door, vise loading and the machining cycle are not
  part of this workflow yet.
- **Determinism:** shown on one platform only; cross-platform bitwise
  determinism has not been tested.
