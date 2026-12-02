# Phase 5 development log

Phase 5 builds a reactive, observation-driven recovery controller in a
50-item commit map (milestones A-J). Items 1-41 (milestones A-H) are done,
one commit each, with targeted tests per commit and full validation at
the pushed integration gates.

| # | Commit | Change |
| --- | --- | --- |
| **A** | | **Recovery architecture and contracts** |
| 1 | `30e80c8` | recovery action taxonomy |
| 2 | `88d60e7` | recovery context schema |
| 3 | `ed7c074` | recovery action result model |
| 4 | `1f566e3` | recovery policy interface |
| 5 | `55fde1d` | recovery lifecycle and ground-truth boundary |
| **B** | | **Safety gates and eligibility** |
| 6 | `1875f76` | physical recovery safety context |
| 7 | `2087424` | recovery action eligibility |
| 8 | `b71a6a7` | safe retreat primitive |
| 9 | `98651b1` | verified safe hold and stop |
| 10 | `4976710` | adversarial recovery safety tests |
| **C** | | **Grasp and acquisition recovery** |
| 11 | `a13ea91` | workpiece reobservation |
| 12 | `066196b` | orientation-aware grasp recalculation |
| 13 | `d21967b` | validated alternative grasp candidates |
| 14 | `eaf7784` | missed-grasp recovery |
| 15 | `fea5878` | grasp retry verification |
| 16 | `371e915` | acquisition recovery under F01, F02, F03 and F05 |
| **D** | | **Transport and slip recovery** |
| 17 | `c2db329` | structured slip assessment |
| 18 | `4599da7` | controlled stabilisation after slip |
| 19 | `7c05cdf` | physical regrasp recovery |
| 20 | `2908139` | transport replanning from the current state |
| 21 | `3d379c4` | transport recovery under F06, F07 and F14 |
| **E** | | **Fixture and seating recovery** |
| 22 | `c4760a7` | fixture reobservation and recalibration |
| 23 | `61b0ea5` | obstructed approach recovery by raised re-entry |
| 24 | `76e831b` | incomplete seating recovery by physical reseating |
| 25 | `47f9811` | symmetry-aware seat orientation before (re)seating |
| 26 | `9dddcef` | recover a part displaced during clamping |
| 27 | `22053e7` | fixture recovery regression under F04, F08, F09, F10, F12 |
| **F** | | **Machine and door recovery** |
| 28 | `7cfc5f4` | clamp performance assessment from measured jaw force |
| 29 | `197364e` | safe bounded clamp retry |
| 30 | `ab230c6` | door obstruction recovery with bounded retry |
| 31 | `84bd6fb` | machine readiness recovery by bounded waiting |
| 32 | `6677e0c` | interrupted machining assessment and valid restart |
| **G** | | **Reactive recovery policy** |
| 33 | `16dc901` | observation-based recovery classification |
| 34 | `d04bfad` | recovery candidate generation |
| 35 | `280fb21` | deterministic reactive recovery policy |
| 36 | `470769d` | recovery execution coordinator |
| 37 | `2a6c448` | task resumption from verified checkpoints |
| **H** | | **Budgets and escalation** |
| 38 | `5903a45` | explicit recovery budget model |
| 39 | `de97c5d` | repeated-failure detection within an episode |
| 40 | `f5bb10e` | explicit escalation policy with recorded reasons |
| 41 | `8360619` | verified episode termination for every outcome |

## Results so far (development seed 0, billet)

| Scenario | Recovery |
| --- | --- |
| F01 part offset | absorbed nominally |
| F02 part yaw | 5, 15 and 45 deg recovered by a grasp turned to the observed yaw (all failed in Phase 4); 15 deg completes the full cycle |
| F03 tray offset | 60 mm unrecoverable (out of reach) |
| F04 vise offset | 6 and 15 mm recovered (vise measured, part reseated) |
| F05 push at grasp | 2.5 and 3 N recovered |
| F06 transport load | 30 and 60 N: part falls onto the tray, regrasped and carried |
| F08 obstacle | 8 cm recovered by raised re-entry |
| F09 debris | unrecoverable (recovery does not remove it) |
| F10 twist | 1.5 N m recovered by reseating (second attempt) |
| F11 weak clamp | persistent: one clamp retry, then escalation |
| F12 clamping push | 2 N recovered (grasp, machine release, reseat); 150 N unrecoverable |
| F13 door block | persistent: one door retry, then escalation |
| F14 force on part | 60 N throws the part off any support: escalation |
| F15 not ready | 5 s recovered by bounded waiting; persistent faults escalate |
| F16 machining hold | 3 s resumed for the missing machining time only; persistent hold escalates |

These are development results that informed the design. The evaluation
in milestone I uses separate, pre-declared seeds.

## Findings and corrections

- **Grasp width checks** (close-and-verify and the verify-grasp stage)
  projected world-aligned extents, which is wrong for a turned grasp.
  They now project the part's own dimensions on the closing direction;
  the nominal cycle is unchanged.
- **Retreat** needed a straight lift before a joint route near a part,
  and a separating lift when the held part touches something.
- **Machine operations:** `release_for_reseat`, `close_door_after_fault`
  and `resume_machining` add interlocked correction paths. Each requires
  measured conditions (a measured grasp, robot clear, door closed, part
  seated), so none is a bypass.
- **Machining completion** is tracked as accumulated time. An
  interrupted timer never counts as complete.
- **Phase 4 measurement gap:** episodes ended the instant a slip was
  detected, before a falling part landed, so drops went unrecorded.
  Phase 5 settles and measures the end state; the published Phase 4
  results stay as recorded.
- **Kinematic limitation:** a billet grasped across its other face pair
  cannot be loaded; candidate ordering prefers the smallest grasp turn.

## Continuation point

Next: milestone I (item 42 controller selection, then the corrected
metrics, the pre-declared paired matrix, its runner, analysis and
execution), then milestone J (CLI, documentation, demonstrations,
release). The reactive controller is selected with
`recovery.controller.controller("reactive")`; the fixed controller is
no recovery handler at all.
