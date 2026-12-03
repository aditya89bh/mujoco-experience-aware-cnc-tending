"""Every selector chooses from the same actions (Phase 6C item 23).

The cell, not the selector, generates and validates the options from the
current state, so a memory selector can never reach an action the
conventional one cannot, and the other way round. Only the pick differs.
"""

from dataclasses import replace

import pytest

from cnc_tending.strategy.cell import NominalSelector, StrategyCell
from cnc_tending.strategy.conventional import (
    AdaptiveConventionalSelector,
    ConventionalSelector,
)
from cnc_tending.strategy.parameters import ActionOption
from cnc_tending.strategy.variations import PhysicalVariation, sample, varied_cell


class Recording:
    """Stands in for a memory selector: records what it was offered and
    picks the last option."""

    name = "recording"

    def __init__(self) -> None:
        self.offered: dict[str, list[str]] = {}

    def choose(self, choice: str, offered: list[ActionOption],
               cell: StrategyCell) -> ActionOption:
        self.offered[choice] = [o.name for o in offered]
        return offered[-1]


class Rogue:
    name = "rogue"

    def choose(self, choice: str, offered: list[ActionOption],
               cell: StrategyCell) -> ActionOption:
        return ActionOption("made-up", offered[0].parameters)


def grip_decision(selector: object) -> dict:
    # Sampled mass, friction and centre of mass, turned 2 degrees: the
    # fixed-orientation grips and the yaw-aligned grip are all valid.
    variation = replace(sample(6011, (0.07, 0.07, 0.07)), yaw_deg=2.0)
    cell = varied_cell("billet", 6011, variation, selector)  # type: ignore[arg-type]
    cell.choose("grip")
    return cell.decisions[0]


def test_all_selectors_are_offered_identical_validated_grips() -> None:
    recording = Recording()
    decisions = [grip_decision(s) for s in (NominalSelector(), ConventionalSelector(),
                                            AdaptiveConventionalSelector(), recording)]
    for key in ("offered", "valid", "rejected", "context"):
        assert all(d[key] == decisions[0][key] for d in decisions), key
    assert recording.offered["grip"] == decisions[0]["valid"]
    assert len(decisions[0]["valid"]) >= 2      # a real choice exists
    assert "yaw-aligned" in decisions[0]["valid"]


def test_a_selector_cannot_pick_an_action_outside_the_validated_set() -> None:
    cell = varied_cell("billet", 6001, PhysicalVariation.none(), Rogue())
    with pytest.raises(ValueError, match="not offered"):
        cell.choose("grip")
