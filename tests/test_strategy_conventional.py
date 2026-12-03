"""Conventional selection from current measurements (Phase 6C item 21)."""

import math
from typing import Any

from cnc_tending.strategy.conventional import ConventionalSelector
from cnc_tending.strategy.options import options
from cnc_tending.strategy.parameters import NOMINAL, ActionOption


class Cell:
    """Only what a selector may read: the measured context."""

    def __init__(self, **measured: Any) -> None:
        self.measured = {"held": True, "lift_slip_m": 0.0006, "finger_force_n": 40.0,
                         "part_tilt_rad": 0.0, "grasp_closures": 1, **measured}

    def context(self) -> dict[str, Any]:
        return dict(self.measured)


def grips(*names: str) -> list[ActionOption]:
    return [ActionOption(n, NOMINAL["grip"]) for n in names]


def pick(selector: Any, choice: str, cell: Cell,
         offered: list[ActionOption] | None = None) -> str:
    return selector.choose(choice, offered or options(choice), cell).name


def test_grip_follows_the_measured_turn_and_otherwise_stays_centred() -> None:
    s = ConventionalSelector()
    assert pick(s, "grip", Cell(), grips("centred", "tilt-25", "yaw-aligned")) \
        == "yaw-aligned"
    assert pick(s, "grip", Cell(), grips("centred", "tilt-25")) == "centred"
    assert pick(s, "grip", Cell(), grips("tilt-25", "deep")) == "tilt-25"


def test_carry_speed_follows_the_lift_slip() -> None:
    s = ConventionalSelector()
    assert pick(s, "carry", Cell(lift_slip_m=0.0006)) == "brisk"
    assert pick(s, "carry", Cell(lift_slip_m=0.0015)) == "validated"
    assert pick(s, "carry", Cell(lift_slip_m=0.004)) == "careful"
    assert pick(s, "carry", Cell(lift_slip_m=math.nan)) == "validated"
    # Only what validation left: never a level that was not offered.
    offered = [o for o in options("carry") if o.name in ("validated", "careful")]
    assert pick(s, "carry", Cell(lift_slip_m=0.0006), offered) == "validated"


def test_staged_insertion_only_for_a_part_measurably_off_level() -> None:
    s = ConventionalSelector()
    assert pick(s, "insertion", Cell()) == "nominal"
    assert pick(s, "insertion", Cell(part_tilt_rad=math.radians(3))) == "staged"
