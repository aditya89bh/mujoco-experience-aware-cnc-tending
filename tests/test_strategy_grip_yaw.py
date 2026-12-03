"""Grip turned to the measured part yaw (Phase 6C item 07b)."""

import math

from cnc_tending.analysis.strategy_compare import FixedSelector
from cnc_tending.strategy.cell import grip_rotations
from cnc_tending.strategy.options import grip_options
from cnc_tending.strategy.parameters import GripParameters
from cnc_tending.strategy.variations import PhysicalVariation, varied_cell


def cell_for(part: str, seed: int, yaw: float, option: str = "centred"):
    return varied_cell(part, seed, PhysicalVariation(yaw_deg=yaw),
                       FixedSelector("grip", option))


def test_offered_only_for_a_turned_part_that_is_not_round() -> None:
    assert "yaw-aligned" not in {o.name for o in grip_options(
        cell_for("billet", 6001, 0.0).part_view())}
    view = cell_for("irregular", 6083, 7.5).part_view()
    assert math.isclose(view.yaw_offset_deg, 7.5, abs_tol=0.3)
    aligned = {o.name: o for o in grip_options(view)}["yaw-aligned"]
    assert math.isclose(aligned.parameters.yaw_deg, view.yaw_offset_deg, abs_tol=0.01)
    assert cell_for("cylinder", 6091, -7.5).part_view().yaw_offset_deg == 0.0


def test_rotations_turn_about_the_vertical_only() -> None:
    base = grip_rotations(GripParameters())
    turned = grip_rotations(GripParameters(yaw_deg=10.0))
    for a, b in zip(base, turned, strict=True):
        assert math.isclose(a[2, 2], b[2, 2])           # same wrist tilt
        heading = math.degrees(math.remainder(
            math.atan2(b[1, 1], b[0, 1]) - math.atan2(a[1, 1], a[0, 1]), 2 * math.pi))
        assert math.isclose(heading, 10.0, abs_tol=1e-6)


def test_turned_irregular_part_is_grasped_when_the_grip_follows_its_yaw() -> None:
    # grip-compare-1, irregular 6083: every fixed-orientation grip failed
    # at close_and_verify ("finger width 71.4 mm, expected 79.3").
    cell = cell_for("irregular", 6083, 7.5, "yaw-aligned")
    results = cell.acquire()
    assert all(r.ok for r in results), [r.reason for r in results if not r.ok]
    assert cell.decisions[0]["chosen"]["name"] == "yaw-aligned"
