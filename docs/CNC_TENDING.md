# Autonomous CNC machine tending (Phase 3.6–3.10)

The Franka loads raw stock into the vise, coordinates the machine's door,
clamp and machining timer, retrieves the part and places it on the output
tray. Every motion is physical: the arm and gripper move only through their
actuators, parts are held only by simulated contact, and nothing is welded
or teleported. **Machining is a state and timer; there is no cutting
physics.** Observations come from exact simulator state; there is no
perception.

## Machine controller (`machine.controller`)

| State | Meaning |
| --- | --- |
| `idle` | Door closed, vise open, no part under machine control |
| `ready_for_loading` | Door open, vise open, fixture empty |
| `loaded` | Part seated on the fixture base, not clamped |
| `clamped` | Vise clamps the part, door open |
| `door_closed` | Clamped part, door closed, robot clear |
| `machining` | Timer running; door and clamp monitored every step |
| `machining_complete` | Door still closed |
| `ready_for_unloading` | Door open, part still clamped |
| `unclamped` | Vise open, part held by the robot |
| `fault` | Stopped; reached on obstruction, timeout, or loss of door or clamp |

The logical state is separate from the physical door and jaw positions,
which are measured on every check. Transitions come from an explicit table.
An illegal or unsafe request raises `InterlockError` and leaves the state
unchanged.

### Interlocks

All interlocks are verified physically:

- **Loading** requires the door open, the vise open and the fixture empty.
- **Confirming the load** requires measured base contact and seating within
  tolerance (`correctly_seated`).
- **Clamping** must reach measured jaw forces, and faults if the part leaves
  seating tolerance while clamping.
- **Closing the door and starting machining** require a clamped, seated part,
  the door physically closed (for machining), and no robot geom or unclamped
  part inside the machine region (the enclosure plus the door slab, with a
  30 mm margin).
- **During machining**, the door leaving the closed position or the clamp
  being lost faults the machine.
- **Opening the door** is allowed only after machining completes; a stop
  leaves the machine in `fault` with the door closed.
- **Unclamping** requires the machine's own measurement of the robot's grasp
  (both fingers pressing the part with at least 5 N).
- **The door** is a 60 N force-limited servo moving at 0.3 m/s. It stops
  where it is on contact with the robot or the part.
- **Door and vise operations** have timeouts of 4 s and 6 s.

## Loading, unloading and the cycle

`tending.cnc.CncCell` composes the manipulation primitives with the machine.
`tending.cycle` runs **18 physical stages**, then records the episode.

| # | Stage | Key physical checks |
| --- | --- | --- |
| 1 | initialise | Machine idle, door closed, vise open, part resting on the input tray |
| 2 | acquire_workpiece | 30° tilted x-closing grasp; part not pushed during alignment; contact, width and force on both fingers |
| 3 | verify_grasp | Finger forces ≥ 50 %, separation matches the part |
| 4 | prepare_machine | Door open and vise open, measured |
| 5 | transport_to_machine | Routed carry to the door-side pose. The branch is planned backwards from the seat; RRT-Connect goes around the machine walls; TCP ≤ 0.15 m/s with a held part |
| 6 | align_with_fixture | Straight entry to above the seat |
| 7 | seat_workpiece | Re-measure the in-hand pose; align above the jaws; descend vertically 1.5 mm into the base, 1 mm from the fixed jaw; contact check; release; settled seating ≤ 2 mm, tilt ≤ 1°, yaw ≤ 2° |
| 8 | clamp | Jaw forces ≥ 90 % of 200 N; clamped pose within tolerance; clamp travel ≤ 4 mm; no robot contact |
| 9 | withdraw | Lift, exit through the door, home; no robot geom in the hazard region; part drift ≤ 0.5 mm |
| 10 | close_door | Robot-clear interlock; door closed, measured |
| 11 | machining | Timer (default 5 s) with door and clamp monitored |
| 12 | verify_machining | Complete, door closed, still clamped |
| 13 | open_door | Door open, part still clamped |
| 14 | regrasp | Route in; descend around the clamped part without pushing it; grasp verified |
| 15 | unclamp | Machine measures the grasp first; part still held afterwards |
| 16 | extract | Lift clear of the base and both jaws; exit through the door |
| 17 | place_output | Routed carry, placement, release |
| 18 | final_verification | Placement ≤ 10 mm, level and at rest; robot home; machine confirms empty and closes the door |

**Per-stage contract.** Each stage declares an entry condition, a completion
condition on the observation, a simulated-time budget, and its safe
termination. On failure the arm holds, a running machining cycle is stopped,
and the episode ends as failed. No recovery is attempted.

**Handover.** The part is released onto the fixture base *before* clamping.
The base supports it throughout, and finger and jaw forces never oppose each
other. The open fingers sit on the part's x faces while the jaws act on its y
faces.

### Observation architecture

`tending.observations.observe()` is the single access point for
controller-visible state:

- machine state;
- door and jaw positions, and jaw and finger forces;
- part pose, extents and supports;
- arm and TCP state.

`GroundTruthMonitor` is evaluator-only. It counts unintended robot–world
contacts deeper than 1 mm and dropped parts, and can override a controller
success. `CycleEpisode` records per-stage outcomes, step results and
observation summaries as JSON, ready for later experience-memory work.

## Nominal benchmark (Phase 3.10)

Matrices were committed before execution (`91de56b`):

- **`experiments/benchmark_nominal.json`:** 3 parts × 5 fixture offsets
  (nominal and the four ±30 mm corners) × seeds 101–104 = 60 full cycles,
  with ±5 mm spawn jitter. Development used only seed 0 at the nominal
  offset.
- **`experiments/benchmark_determinism.json`:** one configuration per part,
  run twice.

```sh
cnc-tend --benchmark experiments/benchmark_nominal.json --workers 3 --out results/benchmark_nominal.json
cnc-tend --benchmark experiments/benchmark_determinism.json --workers 3 --out results/benchmark_determinism.json
```

### Results (measured)

Two runs of the same pre-registered matrix are reported.

**Run 1** (code at `91de56b`): **54/60 complete-cycle success (90.0 %),
below the 95 % target.**

| Condition | Billet | Cylinder | Irregular |
| --- | --- | --- | --- |
| Offset (0, 0) | 4/4 | 4/4 | 4/4 |
| (−30, −30) mm | 4/4 | **1/4** | 4/4 |
| (+30, +30) mm | 4/4 | 4/4 | 4/4 |
| (+30, −30) mm | 4/4 | 4/4 | 4/4 |
| (−30, +30) mm | 4/4 | **1/4** | 4/4 |

**Failures.** All six are the cylinder at x = −30 mm, seeds 102–104,
faulting in `clamp` with "part shifted out of seating tolerance while
clamping". Robot placement was within 0.6 mm before clamping.

**Root cause.** Tracing the case showed a measured seating error of 1.59 mm
(limit 2 mm) and a tilt of 0.01° at the fault. The machine's seating
interlock failed on its other criterion: it required a positive
fixture-base contact force. Once clamped, the jaws carried the cylinder's
whole weight by friction, so the base force was exactly zero.

**Disproved hypothesis.** My first explanation, line-contact penetration,
was disproved by a post-hoc rerun at a 100 N clamp
(`experiments/posthoc_cylinder_diagnostic.json`). It failed on exactly the
same six seeds (14/20), while the passing runs' clamped error fell to
about 1.0 mm.

**Fix.** `3753962` checks seating geometrically once clamped: the underside
must be within 0.5 mm of the base surface. Base force is still required
before clamping. A regression test covers the failing case.

**Run 1, other measures.**

- **Stage success.** Every stage except `clamp` succeeded in every episode
  that reached it: 60/60 up to `seat_workpiece`, 54/54 after `clamp`.
  `clamp`: 54/60.
- **Safety and quality:** no grasp, seating, unloading or placement
  failures; no interlock rejections; no unintended contacts (evaluator);
  no dropped parts.
- **Tracking and in-hand motion:** maximum tracking error 0.89 mm and maximum
  in-hand motion 3.74 mm, over all episodes.
- **Accuracy, successful episodes:**
  - seating error: mean 0.32 mm, max 0.91 mm;
  - clamped pose error: mean 0.96 mm, max 1.88 mm;
  - placement error: mean 0.35 mm, max 2.60 mm.
- **Timing:**
  - simulated cycle: 122.5 ± 3.1 s, including 5 s of machining;
  - wall time: 71.5 ± 16.5 s per episode with 3 workers, 1,460 s for the
    whole matrix.
- **Determinism:** 6/6 succeeded, and both repeats of each configuration
  matched exactly in outcome, cycle time and placement error.

**Run 2** (same matrix, after `3753962`): **60/60 complete-cycle success
(100 %).** Every condition is 4/4, and every stage succeeded in all 60
episodes.

| Metric | Run 2 |
| --- | --- |
| Interlock rejections, unintended contacts, dropped parts | 0, 0, 0 |
| Grasp, seating, clamping, unloading and placement failures | 0 |
| Maximum TCP tracking error | 0.89 mm |
| Maximum in-hand motion | 3.74 mm |
| Seating error (before clamping) | mean 0.34 mm, max 0.91 mm |
| Clamped pose error | mean 1.03 mm, max 1.88 mm |
| Final placement error | mean 0.34 mm, max 2.60 mm |
| Simulated cycle time | 123.4 ± 4.1 s (118.4–133.1 s), including 5 s of machining |
| Wall time per episode | 63.7 ± 6.3 s with 4 parallel workers; 966 s for all 60 |
| Determinism (rerun) | 6/6 succeeded; repeats identical |

**How to read Run 2.** It evaluates the same pre-registered conditions, but
after a fix motivated by Run 1's failures, so it is not an independent
held-out test. Both runs are reported.

## Demonstration

```sh
cnc-tend --part billet --seed 0                                              # headless run
cnc-tend --part billet --viewer                                              # interactive, needs a display
MUJOCO_GL=egl cnc-tend --part billet --record videos/cnc_tending_billet_full.mp4
ffmpeg -i videos/cnc_tending_billet_full.mp4 -vf "setpts=PTS/5" -an videos/cnc_tending_billet_5x.mp4
```

- Use `MUJOCO_GL=osmesa` (Mesa `libosmesa6`) where EGL is unavailable.
- Recordings render the live simulation through a step hook. The 5× clip is
  labelled as accelerated on-screen.
- Recording the 120 s cycle took about 20 minutes with OSMesa software
  rendering.
- `videos/` and `results/` are git-ignored.

## Limitations

- **Observation:** exact simulator state with no perception or sensor noise.
- **In-hand motion:** 2–4 mm of in-hand motion in the tilted grasp is a
  simulation property. It is compensated by re-measuring the part's pose in
  the hand, not eliminated.
- **Contact compliance:** cylinder line contacts sink about 2.6 mm at 200 N.
  This is the cause of every baseline failure.
- **Motion:** RRT routes are seeded and deterministic but not optimal. Cycle
  time is dominated by conservative payload limits on held transfers.
- **Machining:** a timer only, with no cutting forces.
- **Determinism:** shown on one platform only.
