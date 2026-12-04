# Phase 8 C: unfamiliar workpieces

Five new workpiece designs (item 13, `experiments/phase8_parts/`), none in
any store, each passing the static checks of `phase8.parts`:

| design | shape | size (mm) |
|---|---|---|
| p8-billet-flat | billet | 75 × 75 × 40 |
| p8-billet-tall | billet | 55 × 55 × 95 |
| p8-cylinder-short | cylinder | Ø65 × 50 |
| p8-cylinder-slim | cylinder | Ø45 × 90 |
| p8-irregular-compact | irregular | 70 × 60 × 50 |

## Item 14: feasibility (development, `tuned-v3`)

Two development episodes per design (`experiments/phase8_parts_dev.json`,
8-development seeds, part and fixture varied). Data:
`docs/data/phase8_parts_feasibility.json`.

| design | completed | where the others stopped |
|---|---|---|
| p8-billet-flat | 0 / 2 | grasp verification: finger width 75–77 mm, expected 81–84 mm. The part is turned on the tray (−5°, −8°), the yaw-aligned grip is not offered for a part this wide (its 75 mm face equals the 75 mm safe opening), so the centred grip closes on a turned square and the width check refuses it. Safe stop after 2 recovery actions. |
| p8-billet-tall | 1 / 2 | one completed; one stopped carrying to the door: no seat branch reaches the door (inverse kinematics stalls with the tall part in hand), safe stop after 6 actions. |
| p8-cylinder-short | 0 / 2 | clamp interlock refused: part not seated within tolerance; recovery (3 actions) could not reseat it. |
| p8-cylinder-slim | 0 / 2 | one clamp interlock refusal (not seated), one vise fault (did not reach clamped in 6 s). |
| p8-irregular-compact | 0 / 2 | withdrawal after seating refused by the collision check (hand–jaw clearance 1.1 and 1.3 mm), safe stop with no recovery action. |

No part was dropped, every stop was a safe stop decided by the frozen
checks, and nothing was bypassed. The new designs are mostly outside what
the frozen cell can do: the failures are geometric (gripper aperture, vise
seating, reach, hand clearance), not slips or timing.

**Decision (declared before the final run).** All five designs stay in the
final experiment as planned (item 17: 10 units each, four core
controllers). No design is dropped or replaced on the strength of these
two episodes: a design every controller fails is itself a finding about
generalisation (memory cannot supply an action the cell does not offer),
and dropping designs after seeing conventional results would select the
test. The low feasibility means the final experiment's power to show a
*difference* between controllers is low; it is reported as such.

## Item 16: how stored experience matches the new designs

`parts.compatibility` replays every recorded decision context offline
against the frozen store (450 experiences) with the frozen retrieval
distance (`memory.v3.retrieval`: extents scaled by 3 mm, positions by
5-10 mm, evidence only within a scaled distance of 2.45). Data:
`docs/data/phase8_parts_compatibility.json`.

| parts | median nearest distance (grip / carry / insertion) | decisions with any neighbour |
|---|---|---|
| billet, cylinder, irregular (development, accurate) | 0.8–1.8 | 18 / 18 |
| p8-billet-flat | 10.6 / – / – | 0 / 2 |
| p8-billet-tall | 10.4 / 13.2 / 13.2 | 0 / 6 |
| p8-cylinder-short | 10.5 / 11.2 / 11.2 | 0 / 6 |
| p8-cylinder-slim | 7.6 / 7.6 / 7.6 | 0 / 6 |
| p8-irregular-compact | 5.9 / 5.8 / 5.8 | 0 / 6 |

No decision on a new design has a stored neighbour: the designs differ
from the stored parts by 10-40 mm in extent, far beyond the 3 mm scale.
What follows from the frozen code, before any final episode:

- `memory-structured-v3` (similar-context evidence only) has no evidence
  and must abstain at every choice ("no memory"/"no alternative with
  enough independent evidence"); it should act as reactive-v3.
- `memory-hybrid-v3` backs off to same-shape, same-parameter experience
  at a low fixed weight. On a new design it therefore reuses what worked
  on the *familiar part of the same shape class*, regardless of size. This
  is the only route by which memory can act on a new design, and the
  item 17 run tests whether it helps or harms.
- The shape class is measured (it is in the observed context); the
  design name, mass, friction and centre of mass are not (item 15).
