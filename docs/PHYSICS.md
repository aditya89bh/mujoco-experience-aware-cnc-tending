# Physics validation and limitations

Validated with Python 3.13 and MuJoCo 4.0.1 (Phase 3.0, Linux x86-64); Phase 2
checks were first run on macOS arm64, Python 3.14. CI runs Python 3.11 and 3.14.
These checks establish the numerical behaviour of this model. They are not a
calibration against a physical robot, vise or milling machine.

## Solver configuration

| Setting | Value | Evidence |
| --- | --- | --- |
| Integrator | `implicitfast` | Menagerie default; integrates joint and actuator damping implicitly |
| Friction cone | elliptic | With pyramidal cones at mu = 0.3, a 200 N clamp reported 33 N of jaw contact force and the part was ejected. With elliptic cones the measured force equalled the actuator force for mu = 0.3-1.0 |
| `noslip_iterations` | 10 (configurable, 0 disables) | Soft contacts crept under sustained loads below the friction limit: 12 mm (billet) and 30 mm (cylinder) under 20 N over 2 s with a 200 N clamp. With noslip, ≤ 0.01 mm |
| Timestep | 2 ms default (0.5-5 ms accepted) | Clamping is consistent at 1-4 ms. **Gripper holding is validated only at ≤ 2 ms** and was unreliable at 4 ms |

## Vise

The jaw is a stiff position servo (5e4 N/m) whose force saturates at
`FixtureConfig.clamp_force_n` (default 200 N, accepted range 50-500 N). Joint
damping equal to force / `jaw_closing_speed_m_s` (default 20 mm/s) limits
travel speed, because saturation also clips the servo's own damping term.
Without it the jaw reached about 1 m/s and struck parts out of the vise.
Jaw contacts use `solref` 0.004 (2 × timestep, the stiffest stable value) and
`solimp` (0.99, 0.999, 0.001).

Measured with the part between the jaws (`tests/test_clamp_mechanics.py`):

| Check | Result |
| --- | --- |
| Measured contact force on each jaw, 3 geometries × 100/200/300 N | Within 2 % of the configured limit |
| Measured force, billet, mu = 0.3, 0.5, 0.8, 1.0 | Within 2 % of 200 N |
| Sustained 20 N load along the jaws and upward, 2 s, 3 geometries | < 1 mm displacement (typically ≤ 0.03 mm) |
| Newton and CG solvers, 1 ms and 4 ms timesteps | Force within 2 %, < 1 mm under 20 N |
| Deepest part penetration, billet, 100/200/300 N | 0.73 / 1.29 / 1.79 mm |
| Deepest part penetration, cylinder (line contact), 100/200/300 N | 1.32 / 2.59 / 3.90 mm |
| Deepest part penetration, irregular, 100/200/300 N | 0.55 / 0.78 / 1.04 mm |

Penetration grows with force because contact stiffness is limited by the
timestep. The cylinder's line contact is the worst case; the tests bound it at
3 mm up to 200 N and 4.5 mm at 300 N.

`vise_state` classifies from measured contact forces of every collision geom
owned by the workpiece body, plus jaw position:

- `CLAMPED`: both jaws press the part with at least half the configured force.
- `CLOSED_EMPTY`: the jaw is within 2 mm of its closed stop with no part contact.
- `OPEN`: the jaw is within 5 mm of fully open and the part is not clamped.
- `MOVING`: any other condition, including partial contact.

The Phase 2 servo (kp = 50 N/m) produced about 1.25 N of clamp force. Its
`CLAMPED` result depended on contact creep that pushed the part across the
fixture base, and the irregular part could never be classified as clamped
because its second geom was ignored.

## Gripper

The Menagerie finger servo (tendon kp = 100 N/m) squeezed a 70 mm part with
1.75 N per finger, roughly equal to the part weight. The builder now applies
a force-limited servo with `GripperConfig.force_n` per finger (default 20 N,
validated 15-25 N) and closing speed by joint damping (default 50 mm/s). The
control convention (ctrl 0 closes, 255 opens) is unchanged.

In a static hold test the part is placed kinematically with its top 15 mm
between the pads, supported while the fingers close, then released under an
extra 10 N downward load for 4 s (`tests/test_gripper_hold.py`). All three
geometries slipped less than 1 mm at 1 ms and 2 ms, and the finger contact
force was within 5 % of the configured value. At 30-70 N the 15 g fingers
showed contact "breathing" (2.5 mm oscillating penetration) that ejected the
billet, and holding failed at a 4 ms timestep for every force. The validated
range therefore reflects simulation stability, not the Franka Hand's 70 N
continuous rating.

## Workpiece contacts and in-hand motion (Phase 3.7)

Workpiece geoms use `condim` 4, which adds torsional friction (coefficient
0.1). With `condim` 3, the 30° tilted machine-loading grasp let parts pivot
about the four small fingertip-pad contacts. During transfers they moved up to
8.4 mm in the hand (cylinder), and more at lower speed, while the same grasp
held still to within 0.25 mm. Grip force (20 vs 25 N), `impratio` (1–30) and
noslip iterations (10–50) had no effect. With torsional friction, maximum
in-hand motion over the same transfer is:

| Part | In-hand motion |
| --- | --- |
| Cylinder | 3.9 mm |
| Billet | 3.0 mm |
| Irregular | 2.7 mm |

A stiffer part contact (`solref` 0.004) reduced it further, but made the 15 g
fingers oscillate on the billet (finger force 9.7–26 N), so it is not used.

Further measures:

- **Payload limits.** Held motions are also limited at the TCP to 0.15 m/s
  and 0.5 m/s². Joint limits alone allowed 0.8 m/s on long swings.
- **Placement correction.** Placements use the part's measured pose in the
  hand. Insertion orients the TCP so that the part arrives level and square
  to the jaws (for the cylinder, only its axis is levelled).
- **Slip monitor.** It stops a held motion beyond 5 mm of in-hand motion
  (about twice the worst observed), or on 50 ms of lost two-finger contact.

With torsional friction, the clamped cylinder at 100 N transfers up to 3.4 N
to the base (base normal force 4.3 N, μ 0.8). The fixed-jaw reaction then
differs from the movable jaw's 100 N by that amount, which the clamp tests
allow.

## Door

The door is a force-limited servo (60 N) with joint damping for a bounded
travel speed of 0.3 m/s (0.48 m in 1.6 s). It replaced the underdamped
kp = 50 N/m servo, so an obstruction meets a bounded force, and the machine
controller stops the door and faults on contact with the robot or the part.

## Tool centre point

The `tcp` site is 0.1034 m along the hand Z axis (Franka nominal), 0.5 mm from
the fingertip pad centres; see [frames](FRAMES.md).

## Other checks

- The unchanged Menagerie Panda compiles standalone and in the workcell, with
  7 arm joints, 2 finger joints, door and jaw slides, and 10 actuators.
- Each arm actuator tracks a +0.15 rad step within 0.5 s. Out-of-range commands
  respect joint limits in the standalone model.
- At reset no robot geom contacts the workcell.
- A 1 N push on the part resting on the tray creeps without noslip and does
  not with noslip (`test_noslip_controls_creep_under_sub_friction_load`).
- Repeated resets with the same seed give identical generalized positions. A
  reset may change only the seed and spawn jitter; compiled fields must match
  the model's embedded configuration.

## Assumptions and unresolved validation

- Rigid parts: no cutting, deformation, heat or chips. Material sets colour
  only; mass and friction are explicit effective properties.
- MuJoCo combines a contact pair's friction by taking the maximum, so the
  tray's 0.2 sliding friction only matters for parts with friction below 0.2.
- Contact stiffness, impedance, actuator gains and force limits are
  simulation parameters, not hardware measurements. `CLAMPED` does not prove
  milling-grade workholding.
- In-hand motion of 2–4 mm in the tilted grasp is a simulation property whose
  hardware equivalent is unknown; it is compensated by re-measuring the
  in-hand pose, not eliminated.
- Stability checks span seconds of simulated time. They do not demonstrate
  convergence or cross-platform bitwise determinism.
- No physical robot or CNC safety certification is claimed.
