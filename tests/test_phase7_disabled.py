"""memory-disabled-v3 reproduces reactive-v3 (item 07).

memory-disabled-v3 is the memory selector with retrieval off. Its
choices must be reactive-v3's in every context, and its episodes must be
reactive-v3's episodes. The Phase 6C pilot also showed identical choices
and outcomes in all 30 configurations (docs/PHASE6C_PILOT.md).
"""

import itertools
import math
from typing import Any

from cnc_tending.evaluation.cells import build_cell
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.memory.v3.selector import MemorySelector
from cnc_tending.strategy.cell import StrategyCell
from cnc_tending.strategy.controllers import selector
from cnc_tending.strategy.options import options
from cnc_tending.strategy.parameters import ActionOption
from cnc_tending.strategy.variations import PhysicalVariation


class Context:
    def __init__(self, **values: Any) -> None:
        self.values = values

    def context(self) -> dict[str, Any]:
        return dict(self.values)


# Grip options need a live part; the selectors pick grips by name only,
# so named stand-ins (with any parameters) are offered, with and without
# the yaw-aligned grip.
_GRIP = [o.parameters for o in options("carry")]
OFFERED = [
    ("grip", [ActionOption(n, p) for n, p in zip(
        ("centred", "offset+8", "yaw-aligned"), _GRIP, strict=False)]),
    ("grip", [ActionOption(n, p) for n, p in zip(
        ("centred", "offset+8"), _GRIP, strict=False)]),
    ("carry", options("carry")),
    ("insertion", options("insertion")),
    ("carry", options("carry")[:3]),
]


def test_same_choice_as_reactive_v3_in_every_context() -> None:
    grid = itertools.product((0.0003, 0.0009, 0.0015, 0.003, math.nan),
                             (25.0, 39.0), (1, 2), (0.0, math.radians(3.0)))
    for slip, force, closures, tilt in grid:
        context = Context(shape="billet", lift_slip_m=slip, finger_force_n=force,
                          grasp_closures=closures, part_tilt_rad=tilt)
        for choice, offered in OFFERED:
            disabled = MemorySelector([], "disabled")
            reactive = selector("reactive-v3")
            assert disabled.choose(choice, offered, context).name == \
                reactive.choose(choice, offered, context).name  # type: ignore[arg-type]


def _episode(name: str) -> tuple[Any, ...]:
    if name == "reactive-v3":
        cell, handler = build_cell("memory-disabled-v3", "irregular", 0,
                                   PhysicalVariation.none())
        assert isinstance(cell, StrategyCell)
        cell.selector = selector("reactive-v3")
    else:
        cell, handler = build_cell(name, "irregular", 0, PhysicalVariation.none())
    failure = FailureScenarioConfig(FailureId("F09"), Severity("high"))
    episode, _ = run_injected_cycle(cell, "irregular", 0,
                                    FailureInjector([plan(failure, "irregular")]),
                                    handler)
    decisions = tuple((d["choice"], d["chosen"]["name"])
                      for d in cell.decisions)  # type: ignore[attr-defined]
    return (episode.success, episode.failed_stage, episode.cycle_time_s,
            len(episode.recovery_events), decisions)


def test_same_episode_as_reactive_v3() -> None:
    # Engineering seed 0 (not an evaluation seed), F09 high on the
    # irregular part: a short episode that exercises recovery.
    assert _episode("memory-disabled-v3") == _episode("reactive-v3")
