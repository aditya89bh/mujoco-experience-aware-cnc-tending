"""Alternative options for each choice point (Phase 6C item 03).

Each choice point offers the validated nominal option plus variations of
one parameter at a time, so every option is interpretable and its effect
attributable. Options are generated from controller-visible observations
only (the part's shape, measured extents and pose) and options that the
part's geometry rules out are not offered:

- a grip offset must keep both finger pads on the face (face half-width
  minus the pad half-width and a 3 mm margin);
- a grip depth must leave at least 5 mm of part below the fingertips.

Whether an offered option can actually be executed from the current
state (reachability, collisions, interlocks) is checked separately by
``strategy.validation``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from cnc_tending.strategy.parameters import (
    ActionOption,
    CarryParameters,
    GripParameters,
    InsertionParameters,
)

OPTIONS_VERSION = "options/1"
PAD_HALF_WIDTH_M = 0.009
PAD_MARGIN_M = 0.003
MIN_BELOW_PADS_M = 0.005

GRIP = GripParameters()
CARRY = CarryParameters()
INSERTION = InsertionParameters()

# One-parameter variations of the validated grip.
GRIP_VARIATIONS: tuple[tuple[str, GripParameters], ...] = (
    ("centred", GRIP),
    ("offset-10mm", replace(GRIP, offset_m=-0.010)),
    ("offset+10mm", replace(GRIP, offset_m=0.010)),
    ("shallow", replace(GRIP, depth_m=0.010)),
    ("deep", replace(GRIP, depth_m=0.022)),
    ("tilt-25", replace(GRIP, tilt_deg=25.0)),
    ("tilt-35", replace(GRIP, tilt_deg=35.0)),
)
# Carrying limits: the validated setting and two faster settings inside
# the free-arm envelope (0.5 m/s, 2 m/s^2); a slower careful carry is a
# recovery action, not an option, since it only costs time when nothing
# slips.
CARRY_VARIATIONS: tuple[tuple[str, CarryParameters], ...] = (
    ("validated", CARRY),
    ("brisk", CarryParameters(0.20, 0.75)),
    ("fast", CarryParameters(0.25, 1.0)),
)
INSERTION_VARIATIONS: tuple[tuple[str, InsertionParameters], ...] = (
    ("nominal", INSERTION),
    ("high-entry", replace(INSERTION, approach_height_m=0.14)),
    ("low-entry", replace(INSERTION, approach_height_m=0.07)),
    ("near-door", replace(INSERTION, door_via_y_m=-0.38)),
    ("low-align", replace(INSERTION, align_height_m=0.03)),
    ("slow-descent", replace(INSERTION, descent_speed_m_s=0.05)),
)


def grip_options(extents_m: Sequence[float],
                 closing_axis: int = 0) -> list[ActionOption]:
    """``extents_m``: the part's measured world extents (x, y, z);
    ``closing_axis``: the world axis the fingers close along (0 = x)."""
    face_half = float(extents_m[1 - closing_axis]) / 2
    height = float(extents_m[2])
    room = face_half - PAD_HALF_WIDTH_M - PAD_MARGIN_M
    out = []
    for name, grip in GRIP_VARIATIONS:
        if abs(grip.offset_m) > room + 1e-9:
            continue
        if grip.depth_m > height - MIN_BELOW_PADS_M + 1e-9:
            continue
        out.append(ActionOption(name, grip))
    return out


def carry_options() -> list[ActionOption]:
    return [ActionOption(n, p) for n, p in CARRY_VARIATIONS]


def insertion_options() -> list[ActionOption]:
    return [ActionOption(n, p) for n, p in INSERTION_VARIATIONS]


def options(choice: str, extents_m: Sequence[float] = (0.0, 0.0, 0.0)
            ) -> list[ActionOption]:
    if choice == "grip":
        return grip_options(extents_m)
    if choice == "carry":
        return carry_options()
    if choice == "insertion":
        return insertion_options()
    raise ValueError(f"unknown choice point {choice!r}")


def nominal_option(choice: str) -> ActionOption:
    return options(choice, (1.0, 1.0, 1.0))[0]
