# Phase 3 development log

Phase 3 builds the nominal tending capability. Work is split into reviewable
tasks; layout changes need separate approval.

## 3.0 Workcell physics remediation

| Commit | Change | Evidence |
| --- | --- | --- |
| `b3d7ea5` | Vise contacts attributed by workpiece body; `CLOSED_EMPTY` state | Irregular lobe contact attributed; transition sequences tested |
| `160c212` | Force-limited configurable vise clamp (default 200 N) | Measured jaw force within 2 % for 3 geometries × 100-300 N |
| `9ff3961` | Elliptic cones and noslip | 20 N sustained load: 12-30 mm creep → < 1 mm |
| `1773e29` | `tcp` site and frame documentation | Within 1 mm of the fingertip pad midpoint across poses and openings |
| `7bfa416` | Embedded build configuration; reset mismatch rejected; `scene_path` removed | Round-trip and mismatch tests |
| `54e125d` | Force-limited gripper (default 20 N per finger) | Static hold under +10 N load, < 1 mm slip at 1-2 ms |

See [physics validation](PHYSICS.md) for numbers and limitations.

## 3.1 Kinematics and collision-aware reachability

| Commit | Change | Evidence |
| --- | --- | --- |
| `c4a8601` | TCP forward kinematics and Jacobian on scratch state | Matches Franka DH model to 1e-6 m/rad; Jacobian matches finite differences |
| `137944f` | Damped least-squares IK | 97/100 random reachable targets with 8 seeds; failures report a reason |
| `dd18e0f` | Collision and clearance checker with held-part support | 300/300 agreement with live contacts; analytic held-part gaps within 0.5 mm |
| `c6baf44` | Cartesian and joint path validation | Line tracking within 1 mm; table collision detected |
| `28e4208` | Line tracking without null-space drift | No discontinuity failures from far-from-posture starts |
| `627cd40` | Type annotation fix for array postures | MyPy strict passes |
| `591ae91` | Reachability study and `cnc-reachability` | See [reachability report](REACHABILITY.md) |

Outcome: the trays are reachable. The vise is not reachable with 10 mm
clearance in the Phase 2 layout. Layout change is pending approval.

## 3.2 Workcell layout

| Commit | Change |
| --- | --- |
| `5d9152e` | Vise geometry measured from the model; study handles part yaw and roof openings |
| `bc81d25` | Cartesian steps refined at high joint rates (near-singular starts) |
| `5055939` | Adopted layout: roof +200 mm, vise 100 mm toward door, irregular part rotated, safe home |

Outcome: all parts have vise load and unload paths at nominal; ±30 mm offsets
supported (thin margin for positive offsets). See [reachability](REACHABILITY.md).

## 3.3 Trajectory generation and execution

| Commit | Change |
| --- | --- |
| `0bfff82` | Minimum-jerk joint and Cartesian trajectories, limits, validation, waypoint planning |
| `1f1c35e` | Actuator-driven execution with inverse-dynamics feedforward and safety monitor |

## 3.4 Physical grasp and release

| Commit | Change |
| --- | --- |
| `b527cde` | Gripper measurement, grasp/transport/release primitives, slip observer, grasp evaluation |

Evaluation (`cnc-grasp-eval --seeds 20`): seeds 0-19 for each part, with the
experiment files' ±5 mm spawn jitter. Each trial runs grasp, lift, a 1 s
airborne hold, place back and release.

| Part | Success | Max hold slip | Min finger normal force |
| --- | --- | --- | --- |
| Billet | 20/20 | 0.03 mm | 13.4 N |
| Cylinder | 20/20 | 0.14 mm | 20.0 N |
| Irregular | 20/20 | 0.03 mm | 19.2 N |

Overall 60/60. The seed set varies position only, so this is a nominal-
condition result, not robustness to orientation error or disturbances.

## 3.5 Autonomous pick-and-place and visual demonstration

| Commit | Change |
| --- | --- |
| `13a618f` | Step hooks; live-simulation video recorder and viewer |
| `a3b3a41` | Pick-and-place state machine and `cnc-pick-place` CLI |

Evaluation: 60/60 episodes (seeds 0-19 × 3 parts); placement error ≤ 0.84 mm;
mean cycle 20.3-21.1 s. See [manipulation](MANIPULATION.md).

## 3.6–3.10 Autonomous CNC tending

| Commit | Change |
| --- | --- |
| `b411449` | Machine controller with physical interlocks; force-limited door |
| `80b078d` | (Concurrent commit, not from this session) machine seating checks before clamping and machining |
| `5087202` | Torsional friction on workpiece contacts |
| `11464c6` | TCP-limited joint moves, RRT-Connect routing, tilted grasp |
| `973dc59` | Physical loading and clamping |
| `bd19c37` | Physical unloading and retrieval |
| `8e68601` | Complete 18-stage cycle, observations, benchmark runner, `cnc-tend` |
| `91de56b` | Evaluation matrices committed before execution |
| `e7e8d5f` | Physics documentation |
| `3753962` | Clamped seating checked geometrically (benchmark Run 1 root cause) |
| `970b429` | CNC tending documentation, Run 1 and post-hoc diagnostic |

Nominal benchmark: Run 1 54/60 (90 %); Run 2, after the fix, 60/60. Simulated
cycle 123.4 ± 4.1 s. See [CNC tending](CNC_TENDING.md).
