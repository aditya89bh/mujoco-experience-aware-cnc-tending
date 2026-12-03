"""Insertion approach directions, angles and waypoints (Phase 6C items 16-18)."""

import math

import numpy as np
from strategy_helpers import strategy_cell

from cnc_tending.strategy.options import INSERTION_VARIATIONS
from cnc_tending.strategy.parameters import InsertionParameters
from cnc_tending.tending.cnc import DOOR_VIA_Y

MENU = dict(INSERTION_VARIATIONS)


def test_menu_covers_direction_angle_and_waypoints() -> None:
    assert {"from-left", "from-right", "near-door", "high-entry",
            "low-entry"} <= set(MENU)                                   # item 16
    assert MENU["angled-10"].descent_angle_deg == 10                    # item 17
    assert MENU["angled-20"].descent_angle_deg == 20
    assert MENU["staged"].settle_s > 0 and MENU["staged"].align_height_m > 0  # 18
    assert InsertionParameters().entry_lateral_m == 0
    assert InsertionParameters().descent_angle_deg == 0
    assert InsertionParameters().settle_s == 0


def test_lateral_entry_moves_only_the_door_waypoint_and_only_when_loading() -> None:
    cell = strategy_cell()
    rotation = np.eye(3)
    nominal = cell.door_via(rotation).position
    above = cell.above_seat(rotation).position
    assert nominal[1] == DOOR_VIA_Y
    cell.insertion = MENU["from-right"]
    assert np.allclose(cell.door_via(rotation).position, nominal)   # not loading
    cell._loading = True
    shifted = cell.door_via(rotation).position
    assert math.isclose(shifted[0] - nominal[0], 0.04)
    assert np.allclose(shifted[1:], nominal[1:])
    assert np.allclose(cell.above_seat(rotation).position, above)  # seat unchanged


def test_low_alignment_lowers_straight_down_from_a_corrected_entry() -> None:
    from cnc_tending.manipulation.grasping import StageResult
    from cnc_tending.robot.kinematics import Pose

    cell = strategy_cell()
    calls: list[tuple[str, Pose, tuple[str, ...]]] = []

    class Robot:
        def move_linear(self, pose: Pose, label: str, supports=()):  # noqa: ANN001
            calls.append((label, pose, tuple(supports)))
            return StageResult(label, True, "ok", 0.0, 0.0, {})

    cell.robot = Robot()  # type: ignore[assignment]
    aligned = Pose(np.array((0.1, 0.2, 0.33)), np.eye(3))
    cell._align_then_lower(aligned, 0.40)
    (first, level, s1), (second, low, s2) = calls
    assert first == "insert_align" and s1 == ()
    assert np.allclose(level.position, (0.1, 0.2, 0.40))
    assert second == "insert_lower" and np.allclose(low.position, aligned.position)
    assert "vise_fixed_jaw" in s2
    assert [m["move"] for m in cell.insertion_moves] == ["insert_align",
                                                         "insert_lower"]
