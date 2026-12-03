"""Finger-pad contact geometry for a grip position (Phase 6C item 06).

The part is modelled exactly as it is built (``environment.builder``):

- billet: one box;
- irregular: an L of two boxes (a base of full x and half y, at -y/4, and
  a lobe of half x and full y, at +x/4), so its width across the y faces
  is the full depth only on the lobe side;
- cylinder: a vertical cylinder, which flat parallel pads touch along the
  two tangent lines at the ends of the diameter perpendicular to them.

For a grip whose fingers close along the world direction ``c`` and whose
pads (18 mm wide) are centred ``offset`` along the perpendicular
horizontal axis ``a``, the rigid pad on each side touches the material
that extends furthest toward it within the pad's span. ``pad_contacts``
returns, for each side, where that face is and how much of the pad's
span it supports, and the width the fingers will close to.

A grip position is geometrically feasible when (``feasible``):

- both pads touch faces that give the part's nominal width across the
  fingers (the width the grasp verification expects); a pad that would
  close on a recessed step is rejected;
- each pad is supported along at least half its width on a flat face, or,
  on a round part, the tangent line stays at least 3 mm inside the pad.

Only the part's model (shape and dimensions) and its observed pose are
used.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from cnc_tending.robot.kinematics import FloatArray

PAD_WIDTH_M = 0.018
PAD_MARGIN_M = 0.003
MIN_SUPPORT_FRACTION = 0.5
WIDTH_TOLERANCE_M = 0.001


@dataclass(frozen=True)
class Box:
    """Axis-aligned box in the part frame: centre and half-sizes (x, y)."""

    cx: float
    cy: float
    hx: float
    hy: float


def part_boxes(shape: str, dims: Sequence[float]) -> list[Box]:
    dx, dy, _ = (float(v) for v in dims)
    if shape == "irregular":
        return [Box(0.0, -dy / 4, dx / 2, dy / 4), Box(dx / 4, 0.0, dx / 4, dy / 2)]
    return [Box(0.0, 0.0, dx / 2, dy / 2)]


@dataclass(frozen=True)
class PadContact:
    face_m: float          # face position along the closing direction
    support_m: float       # length of the pad span supported by that face


@dataclass(frozen=True)
class GripGeometry:
    width_m: float
    plus: PadContact
    minus: PadContact
    nominal_width_m: float
    round_part: bool
    offset_m: float

    def feasible(self) -> tuple[bool, str]:
        if self.round_part:
            limit = PAD_WIDTH_M / 2 - PAD_MARGIN_M
            if abs(self.offset_m) > limit + 1e-9:
                return False, (f"tangent line {abs(self.offset_m) * 1e3:.0f} mm from "
                               f"the pad centre (limit {limit * 1e3:.0f} mm)")
            return True, "ok"
        if abs(self.width_m - self.nominal_width_m) > WIDTH_TOLERANCE_M:
            return False, (f"pads would close to {self.width_m * 1e3:.0f} mm on a "
                           f"step, not the {self.nominal_width_m * 1e3:.0f} mm faces")
        need = MIN_SUPPORT_FRACTION * PAD_WIDTH_M
        for side, contact in (("+", self.plus), ("-", self.minus)):
            if contact.support_m < need - 1e-9:
                return False, (f"pad {side} supported over "
                               f"{contact.support_m * 1e3:.0f} mm of "
                               f"{PAD_WIDTH_M * 1e3:.0f} mm")
        return True, "ok"


def _corners(box: Box, rotation2: FloatArray, centre2: FloatArray) -> FloatArray:
    local = np.array([(box.cx + sx * box.hx, box.cy + sy * box.hy)
                      for sx in (-1, 1) for sy in (-1, 1)])
    return np.asarray(local @ rotation2.T + centre2, dtype=float)


def _span_on(box: Box, rotation2: FloatArray, centre2: FloatArray,
             closing: FloatArray, axis: FloatArray, low: float, high: float
             ) -> tuple[float, float, float] | None:
    """Extent of ``box`` along ``closing`` restricted to the strip
    ``low <= axis . p <= high``, and the length of the strip it covers.
    Exact for axis-aligned relative orientation (the part yaw is a multiple
    of 90 degrees relative to the grip for every part in this cell);
    otherwise the box's bounding extent is used (conservative)."""
    corners = _corners(box, rotation2, centre2)
    along = corners @ axis
    across = corners @ closing
    lo, hi = max(low, float(np.min(along))), min(high, float(np.max(along)))
    if hi <= lo:
        return None
    return float(np.min(across)), float(np.max(across)), hi - lo


def grip_geometry(shape: str, dims: Sequence[float], part_xy: Sequence[float],
                  part_rotation: FloatArray, closing: FloatArray,
                  offset_m: float) -> GripGeometry:
    c = np.asarray(closing[:2], dtype=float)
    c = c / np.linalg.norm(c)
    a = np.array((-c[1], c[0]))
    # Sign convention shared with ``strategy.cell.offset_axis``: +y for
    # x-closing grasps, +x otherwise.
    if abs(c[0]) >= abs(c[1]):
        a = np.array((0.0, 1.0))
    else:
        a = np.array((1.0, 0.0))
    centre2 = np.asarray(part_xy[:2], dtype=float)
    rotation2 = np.asarray(part_rotation, dtype=float)[:2, :2]
    middle = float(centre2 @ a) + offset_m
    low, high = middle - PAD_WIDTH_M / 2, middle + PAD_WIDTH_M / 2
    if shape == "cylinder":
        radius = float(dims[0]) / 2
        mid = float(centre2 @ c)
        contact = PadContact(0.0, 0.0)
        return GripGeometry(2 * radius, PadContact(mid + radius, contact.support_m),
                            PadContact(mid - radius, contact.support_m), 2 * radius,
                            True, offset_m)
    boxes = part_boxes(shape, dims)
    spans = [s for b in boxes
             if (s := _span_on(b, rotation2, centre2, c, a, low, high)) is not None]
    full = [s for b in boxes
            if (s := _span_on(b, rotation2, centre2, c, a, -math.inf, math.inf))]
    nominal = max(s[1] for s in full) - min(s[0] for s in full)
    if not spans:
        return GripGeometry(0.0, PadContact(0.0, 0.0), PadContact(0.0, 0.0), nominal,
                            False, offset_m)
    top, bottom = max(s[1] for s in spans), min(s[0] for s in spans)
    plus = sum(s[2] for s in spans if abs(s[1] - top) < 1e-6)
    minus = sum(s[2] for s in spans if abs(s[0] - bottom) < 1e-6)
    return GripGeometry(top - bottom, PadContact(top, min(plus, PAD_WIDTH_M)),
                        PadContact(bottom, min(minus, PAD_WIDTH_M)), nominal, False,
                        offset_m)
