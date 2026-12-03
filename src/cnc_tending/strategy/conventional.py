"""Conventional option selection (Phase 6C items 21-22).

These selectors use only what the robot measures in the current episode
and fixed engineering rules. They use no record of earlier episodes. They
choose from the same validated options as every other selector (the cell
offers only valid options) and may pick any of them.

``ConventionalSelector`` (item 21) applies three rules:

- **Grip.** When the part lies turned (the yaw-aligned grip is offered, so
  the measured turn is at least 1 degree), close across its faces as it
  lies. Otherwise use the validated centred grip.
- **Carry.** Pick the speed from the slip measured while lifting, the one
  in-hand measurement taken under motion before the carry. A nominal part
  settles about 0.6 mm in the fingers as it lifts (calibration on a
  nominal billet). Up to 1 mm, the part carries briskly (0.20 m/s,
  0.75 m/s^2): the fastest level that kept nominal parts within the 5 mm
  slip limit in the item 01 probe. Above 1 mm the validated limits are
  kept, and above 2.5 mm (half the slip limit) the part is carried
  carefully at half of them. The rule never raises a carry that recovery
  has lowered (the cell caps that).
- **Insertion.** When the held part is measurably tilted from level,
  insert in stages: stop above the jaws, let it settle, measure again and
  re-plan the descent. Otherwise use the validated insertion.

The thresholds were declared in this module before any transport or
insertion comparison was run (Phase 6C log, item 21). The only calibration
was the lift slip of one nominal part, which is not an experiment
result.

``AdaptiveConventionalSelector`` (item 22) adds in-episode adaptation from
the current episode's own evidence:

- **Grasp needed a retry.** If the grasp needed more than one closure in
  this episode (recovery retried it), the part is evidently hard to hold.
  It is then carried at no more than the validated limits and inserted in
  stages.
- **Low finger force.** If the measured finger force is low, carry at no
  more than the validated limits, because the grip has less margin.

Its state belongs to one episode. It is reset when the cell changes and is
never stored.
"""

from __future__ import annotations

import math
from typing import Any

from cnc_tending.strategy.cell import StrategyCell
from cnc_tending.strategy.parameters import ActionOption

CONVENTIONAL_VERSION = "conventional/1"

# Lift slip (in-hand motion of the part while lifting off the tray).
SLIP_SETTLE_M = 0.001         # up to: the normal settling in the fingers
SLIP_LARGE_M = 0.0025         # above: carry carefully (half the slip limit)
# Measured tilt of the held part from level.
TILT_STAGED_RAD = math.radians(2.0)
# Adaptive rules (item 22).
LOW_FORCE_FRACTION = 0.8      # of the summed nominal finger force (2 x 20 N)
NOMINAL_FINGER_FORCE_N = 40.0


def _named(offered: list[ActionOption], *names: str) -> ActionOption:
    """The first of ``names`` that is offered, else the first offered."""
    by_name = {o.name: o for o in offered}
    for name in names:
        if name in by_name:
            return by_name[name]
    return offered[0]


class ConventionalSelector:
    name = "conventional"

    def choose(self, choice: str, offered: list[ActionOption],
               cell: StrategyCell) -> ActionOption:
        context = cell.context()
        if choice == "grip":
            return _named(offered, "yaw-aligned", "centred")
        if choice == "carry":
            return _named(offered, self.carry_level(context), "validated")
        if choice == "insertion":
            return _named(offered, self.insertion_kind(context), "nominal")
        return offered[0]

    def carry_level(self, context: dict[str, Any]) -> str:
        slip = float(context.get("lift_slip_m", float("nan")))
        if math.isnan(slip):
            return "validated"
        if slip > SLIP_LARGE_M:
            return "careful"
        return "brisk" if slip <= SLIP_SETTLE_M else "validated"

    def insertion_kind(self, context: dict[str, Any]) -> str:
        tilt = float(context.get("part_tilt_rad", 0.0))
        return "staged" if tilt > TILT_STAGED_RAD else "nominal"


class AdaptiveConventionalSelector(ConventionalSelector):
    name = "conventional-adaptive"

    def __init__(self) -> None:
        self._cell: StrategyCell | None = None
        self.episode_notes: list[str] = []      # this episode only

    def choose(self, choice: str, offered: list[ActionOption],
               cell: StrategyCell) -> ActionOption:
        if cell is not self._cell:               # a new episode: forget
            self._cell, self.episode_notes = cell, []
        return super().choose(choice, offered, cell)

    def carry_level(self, context: dict[str, Any]) -> str:
        level = super().carry_level(context)
        if level != "brisk":
            return level
        notes = []
        if int(context.get("grasp_closures", 1)) > 1:
            notes.append("grasp needed a retry")
        force = float(context.get("finger_force_n", NOMINAL_FINGER_FORCE_N))
        if force < LOW_FORCE_FRACTION * NOMINAL_FINGER_FORCE_N:
            notes.append(f"finger force {force:.1f} N low")
        if notes:
            self.episode_notes.extend(notes)
            return "validated"
        return level

    def insertion_kind(self, context: dict[str, Any]) -> str:
        if int(context.get("grasp_closures", 1)) > 1:
            self.episode_notes.append("grasp needed a retry: staged insertion")
            return "staged"
        return super().insertion_kind(context)
