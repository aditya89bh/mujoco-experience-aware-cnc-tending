"""Expected finger width across a turned part (Phase 6C fix)."""

import math

import numpy as np

from cnc_tending.manipulation.grasping import width_across
from cnc_tending.strategy.variations import PhysicalVariation, build_part
from cnc_tending.tending.cycle import new_cell


def closing_at(yaw_deg: float) -> np.ndarray:
    a = math.radians(yaw_deg)
    return np.array((math.cos(a), -math.sin(a), 0.0))


def test_axis_aligned_closing_is_unchanged() -> None:
    for shape, dims in (("billet", (0.07, 0.07, 0.07)),
                        ("cylinder", (0.06, 0.06, 0.08)),
                        ("irregular", (0.08, 0.07, 0.06))):
        for axis in np.eye(3):
            assert math.isclose(width_across(shape, dims, axis),
                                float(np.abs(axis) @ np.asarray(dims)))


def test_turned_cylinder_is_still_its_diameter_but_a_box_is_not() -> None:
    assert math.isclose(width_across("cylinder", (0.06, 0.06, 0.08), closing_at(8)),
                        0.06)
    assert width_across("billet", (0.07, 0.07, 0.07), closing_at(8)) > 0.078


def test_a_turned_cylinder_is_grasped_and_verified() -> None:
    # Before the fix: "finger width 59.4 mm, expected 67.5" (grip-compare-1).
    model, data = build_part("cylinder", 6091, PhysicalVariation(yaw_deg=-7.5))
    cell = new_cell(model, data)
    results = cell.acquire()
    assert all(r.ok for r in results), [r.reason for r in results if not r.ok]
