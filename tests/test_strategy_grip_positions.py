"""Alternative grip positions are executed as chosen (Phase 6C item 06)."""

import pytest
from strategy_helpers import strategy_cell

from cnc_tending.strategy.options import grip_options
from cnc_tending.strategy.parameters import ActionOption
from cnc_tending.tending.cycle import SPECS, CycleEpisode, _run_stage


class Pick:
    name = "pick"

    def __init__(self, grip: str) -> None:
        self.grip = grip

    def choose(self, choice: str, offered: list[ActionOption],
               cell: object) -> ActionOption:
        if choice == "grip":
            return next(o for o in offered if o.name == self.grip)
        return offered[0]


def acquire(part: str, grip: str) -> tuple[object, CycleEpisode]:
    cell = strategy_cell(part, seed=6003, selector=Pick(grip))
    episode = CycleEpisode(part, 6003, (0.0, 0.0))
    for spec in SPECS[:3]:                    # initialise, acquire, verify grasp
        assert _run_stage(cell, spec, episode, terminate=False), episode.stages[-1]
    return cell, episode


def relative(cell: object) -> object:
    robot = cell.robot  # type: ignore[attr-defined]
    return robot.part_pose().position - robot.tcp_pose().position


@pytest.mark.parametrize(("part", "grip", "offset"), [
    ("billet", "offset+8mm", 0.008), ("billet", "offset-8mm", -0.008),
    ("irregular", "offset+8mm", 0.008)])
def test_offset_grip_is_physically_executed(part: str, grip: str,
                                            offset: float) -> None:
    cell, _ = acquire(part, grip)
    centred, _ = acquire(part, "centred")
    # In the world frame (the wrist is tilted 30 degrees), the part sits
    # ``offset`` further along the face (world y, perpendicular to the x
    # closing direction) relative to the hand than with the centred grip,
    # within the grasp settling of a millimetre.
    shift = relative(cell) - relative(centred)
    assert abs(-shift[1] - offset) < 0.0015
    assert abs(shift[0]) < 0.0015
    decision = cell.decisions[0]  # type: ignore[attr-defined]
    assert decision["chosen"]["name"] == grip
    assert "executed_context" in decision


def test_geometry_rejections_are_recorded_with_reasons() -> None:
    cell = strategy_cell("irregular", seed=6003)
    offered = {o.name for o in grip_options(cell.part_view())}
    assert "offset-16mm" not in offered and "offset+16mm" in offered
    cell.choose("grip")
    rejected = cell.decisions[0]["rejected"]
    assert "step" in rejected["offset-16mm"][0]


def test_retries_and_unloading_use_the_validated_grip() -> None:
    cell, _ = acquire("billet", "offset+8mm")
    assert cell.manipulator.grip.offset_m == 0.0  # type: ignore[attr-defined]


@pytest.mark.parametrize(("grip", "closing_x", "tilt"), [
    ("tilt-20", 1.0, 20.0), ("tilt-40", 1.0, 40.0), ("centred", 1.0, 30.0)])
def test_grip_orientation_is_physically_executed(grip: str, closing_x: float,
                                                 tilt: float) -> None:
    import math

    cell, _ = acquire("billet", grip)
    rotation = cell.robot.tcp_pose().rotation  # type: ignore[attr-defined]
    # Fingers close along world +x or -x; the approach axis leans by the tilt.
    assert rotation[0, 1] * closing_x > 0.99
    lean = math.degrees(math.acos(-float(rotation[2, 2])))
    assert abs(lean - tilt) < 1.0


def test_grips_without_a_loading_route_are_rejected_before_moving() -> None:
    # validation/2 (item 04b): mirrored closing and the 16 mm offset leave
    # the billet held so that no clear seat configuration exists.
    cell = strategy_cell("billet", seed=6003)
    cell.choose("grip")
    rejected = cell.decisions[0]["rejected"]
    for name in ("mirrored", "offset+16mm"):
        assert "no loading route" in rejected[name][0]


def test_turned_orientation_is_considered_and_rejected_with_reasons() -> None:
    cell = strategy_cell("irregular", seed=6003)
    cell.choose("grip")
    reason = cell.decisions[0]["rejected"]["turned-90"][0]
    assert "jaw gap" in reason and "80 mm across" in reason
