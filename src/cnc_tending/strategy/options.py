"""Alternative options for each choice point (Phase 6C item 03).

Each choice point offers the validated nominal option plus variations of
one parameter at a time, so every option is interpretable and its effect
attributable. Options are generated from controller-visible observations
only (the part's model, i.e. shape and dimensions, and its observed pose)
and options that the part's geometry rules out are not offered:

- a grip position must give both finger pads proper contact with the
  faces the grasp verification expects (``strategy.contact``): on the
  irregular part only positions toward its full-depth lobe qualify, on
  the cylinder only positions that keep the tangent line on the pads;
- a grip depth must leave at least 5 mm of part below the fingertips.

Whether an offered option can actually be executed from the current
state (reachability, collisions, interlocks) is checked separately by
``strategy.validation``.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from cnc_tending.robot.kinematics import FloatArray
from cnc_tending.strategy.contact import GripGeometry, grip_geometry
from cnc_tending.strategy.parameters import (
    ActionOption,
    CarryParameters,
    GripParameters,
    InsertionParameters,
)

OPTIONS_VERSION = "options/6"
MIN_BELOW_PADS_M = 0.005

GRIP = GripParameters()
CARRY = CarryParameters()
INSERTION = InsertionParameters()

# One-parameter variations of the validated grip.
GRIP_VARIATIONS: tuple[tuple[str, GripParameters], ...] = (
    ("centred", GRIP),
    ("offset-4mm", replace(GRIP, offset_m=-0.004)),
    ("offset+4mm", replace(GRIP, offset_m=0.004)),
    ("offset-8mm", replace(GRIP, offset_m=-0.008)),
    ("offset+8mm", replace(GRIP, offset_m=0.008)),
    ("offset-16mm", replace(GRIP, offset_m=-0.016)),
    ("offset+16mm", replace(GRIP, offset_m=0.016)),
    ("shallow", replace(GRIP, depth_m=0.010)),
    ("deep", replace(GRIP, depth_m=0.022)),
    ("tilt-20", replace(GRIP, tilt_deg=20.0)),
    ("tilt-25", replace(GRIP, tilt_deg=25.0)),
    ("tilt-35", replace(GRIP, tilt_deg=35.0)),
    ("tilt-40", replace(GRIP, tilt_deg=40.0)),
    ("mirrored", replace(GRIP, closing=-1)),
)
# Orientations considered and never offered in this cell, with the
# physical reason (item 07). The vise clamps along world y, so the
# fingers must close along x to leave the jaw faces free at seating, and
# the wrist leans toward the door about world x, which keeps the pads
# flat only on faces whose normal is x.
TURNED_90_REASONS = (
    "fingers closing along y would occupy the vise jaw gap at seating",
    "a wrist leaning toward the door about x tilts pads closing along y off "
    "the faces",
)
GRIPPER_OPEN_M = 0.08
OPENING_MARGIN_M = 0.005
# Carrying limits (item 11), each tied to a validated or measured limit:
# - careful: half the validated limits, the recovery carry after a slip
#   (``recovery.transport.CAREFUL_LIMITS``);
# - validated: the Phase 3 held-transfer limits (``HELD_LIMITS``);
# - brisk, fast: inside the envelope measured in the item 01 probe, where
#   0.30 m/s with 1.5 m/s^2 made every part slip beyond the 5 mm limit;
#   both stay well inside the free-arm limits (0.5 m/s, 2 m/s^2).
CAREFUL = CarryParameters(CARRY.speed_m_s / 2, CARRY.acceleration_m_s2 / 2)
CARRY_VARIATIONS: tuple[tuple[str, CarryParameters], ...] = (
    ("validated", CARRY),
    ("careful", CAREFUL),
    ("brisk", CarryParameters(0.20, 0.75)),
    ("fast", CarryParameters(0.25, 1.0)),
    ("brisk-gentle", CarryParameters(0.20, 0.40)),
    ("fast-gentle", CarryParameters(0.25, 0.50)),
)
# Acceleration (item 12). The shared planner times every segment with a
# symmetric minimum-jerk profile, so deceleration always equals
# acceleration (peak speed ~ 1/T, peak acceleration ~ 1/T^2). The gentle
# variants keep the faster cruise speed on long moves but halve the peak
# acceleration and deceleration, which load the grasp at the start and
# end of every move; an asymmetric profile would be a new planner
# capability and is not introduced.
# Insertion (items 16-18): one-parameter variations of the validated
# loading route (door waypoint -> above the seat -> vertical descent).
# - approach direction (item 16): the door waypoint shifted 4 cm along x,
#   so the part enters on a diagonal; or nearer the door; or higher or
#   lower above the seat;
# - insertion angle (item 17): the final descent tilted 10 or 20 degrees
#   from vertical, arriving from the open (movable-jaw) side; the part
#   itself stays level, as seating requires;
# - waypoints (item 18): alignment 3 cm above the seat instead of at the
#   entry height; a staged descent that stops there, lets the part settle,
#   re-measures it in the hand and re-plans the last move; or a slower
#   final descent.
INSERTION_VARIATIONS: tuple[tuple[str, InsertionParameters], ...] = (
    ("nominal", INSERTION),
    ("high-entry", replace(INSERTION, approach_height_m=0.14)),
    ("low-entry", replace(INSERTION, approach_height_m=0.07)),
    ("near-door", replace(INSERTION, door_via_y_m=-0.38)),
    ("from-left", replace(INSERTION, entry_lateral_m=-0.04)),
    ("from-right", replace(INSERTION, entry_lateral_m=0.04)),
    ("angled-10", replace(INSERTION, descent_angle_deg=10.0)),
    ("angled-20", replace(INSERTION, descent_angle_deg=20.0)),
    ("low-align", replace(INSERTION, align_height_m=0.03)),
    ("staged", replace(INSERTION, align_height_m=0.03, settle_s=0.3)),
    ("slow-descent", replace(INSERTION, descent_speed_m_s=0.05)),
)


@dataclass(frozen=True)
class PartView:
    """What option generation may use: the part's model and observed pose."""

    shape: str
    dims_m: tuple[float, float, float]
    xy_m: tuple[float, float]
    rotation: FloatArray
    extents_m: tuple[float, float, float]
    # Measured turn of the part from its designed orientation about the
    # vertical, reduced by the part's symmetry (0 for the cylinder).
    yaw_offset_deg: float = 0.0


# Below this measured turn the faces are already square to the fingers
# (the width check allows 4 mm; a 70 mm face turned 1 degree adds 1.2 mm).
YAW_ALIGN_MIN_DEG = 1.0


def grip_options(part: PartView) -> list[ActionOption]:
    out = []
    for name, grip in GRIP_VARIATIONS:
        if grip.depth_m > part.extents_m[2] - MIN_BELOW_PADS_M + 1e-9:
            continue
        if grip.offset_m and not _offset_feasible(part, grip.offset_m):
            continue
        out.append(ActionOption(name, grip))
    if abs(part.yaw_offset_deg) >= YAW_ALIGN_MIN_DEG:
        # Orientation from the current measurement: close across the faces
        # of the part as it lies (the turn the v2 grasp retry computes).
        out.append(ActionOption("yaw-aligned", replace(
            GRIP, yaw_deg=round(part.yaw_offset_deg, 2))))
    return out


def grip_rejections(part: PartView) -> dict[str, str]:
    """Why each generated grip that is not offered was ruled out: positions
    by contact geometry, the 90-degree-turned orientation by the cell's
    clamping direction and the wrist lean (and, when it applies, the
    gripper opening)."""
    reasons = list(TURNED_90_REASONS)
    across = float(part.dims_m[0] if part.shape == "irregular" else part.dims_m[1])
    if part.shape != "cylinder" and across > GRIPPER_OPEN_M - OPENING_MARGIN_M:
        reasons.append(f"part {across * 1e3:.0f} mm across the fingers")
    out = {"turned-90": "; ".join(reasons)}
    for name, grip in GRIP_VARIATIONS:
        if grip.offset_m:
            ok, reason = _geometry(part, grip.offset_m).feasible()
            if not ok:
                out[name] = reason
    return out


def _geometry(part: PartView, offset_m: float) -> GripGeometry:
    # Both mirrored x-closing grasps see the same faces.
    return grip_geometry(part.shape, part.dims_m, part.xy_m, part.rotation,
                         np.array((1.0, 0.0, 0.0)), offset_m)


def _offset_feasible(part: PartView, offset_m: float) -> bool:
    return _geometry(part, offset_m).feasible()[0]


def carry_options() -> list[ActionOption]:
    return [ActionOption(n, p) for n, p in CARRY_VARIATIONS]


def insertion_options() -> list[ActionOption]:
    return [ActionOption(n, p) for n, p in INSERTION_VARIATIONS]


def options(choice: str, part: PartView | None = None) -> list[ActionOption]:
    if choice == "grip":
        if part is None:
            raise ValueError("grip options need the part's model and pose")
        return grip_options(part)
    if choice == "carry":
        return carry_options()
    if choice == "insertion":
        return insertion_options()
    raise ValueError(f"unknown choice point {choice!r}")


def nominal_option(choice: str) -> ActionOption:
    if choice == "grip":
        return ActionOption(*GRIP_VARIATIONS[0])
    return options(choice)[0]
