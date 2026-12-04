"""Item 11: observation consistency and safety.

- every controller of a configuration observes the same disturbed values;
- neither memory nor conventional control reads the exact state: every
  selector receives only what ``context()`` returns, which is disturbed;
- disturbances never change the physical world: an episode whose
  decisions do not depend on the observation runs identically with and
  without measurement errors, and its safety verdicts are the same.
"""

from __future__ import annotations

from typing import Any

from cnc_tending.phase8.observation import LARGE, LEVELS, Observer, observed_cell
from cnc_tending.phase8.runner import Configuration, Episode, run_episode
from cnc_tending.strategy.cell import NominalSelector, StrategyCell
from cnc_tending.strategy.conventional import AdaptiveConventionalSelector
from cnc_tending.strategy.parameters import ActionOption
from cnc_tending.strategy.tuned import TunedConventionalSelector
from cnc_tending.strategy.variations import PhysicalVariation, build_part


class Spy:
    """Wraps a selector and records every context it was given access to."""

    def __init__(self, inner: Any) -> None:
        self.inner, self.name, self.seen = inner, inner.name, []

    def choose(self, choice: str, offered: list[ActionOption],
               cell: StrategyCell) -> ActionOption:
        self.seen.append(cell.context())
        picked: ActionOption = self.inner.choose(choice, offered, cell)
        return picked


def _cell(selector: Any, level: str = "large") -> StrategyCell:
    model, data = build_part("billet", 7011, PhysicalVariation(yaw_deg=2.0))
    return observed_cell(model, data, 5.0, selector, Observer(LEVELS[level], 7011))


def test_every_controller_observes_the_same_disturbed_values() -> None:
    cells = [_cell(s()) for s in (TunedConventionalSelector,
                                  AdaptiveConventionalSelector)]
    for cell in cells:
        cell.choose("grip")
    first, second = (c.decisions[0] for c in cells)
    assert first["context"] == second["context"]
    assert first["true_context"] == second["true_context"]
    assert first["context"] != first["true_context"]


def test_selectors_never_see_the_exact_state() -> None:
    spy = Spy(TunedConventionalSelector())
    cell = _cell(spy)
    cell.choose("grip")
    decision = cell.decisions[0]
    assert spy.seen and all(seen == decision["context"] for seen in spy.seen)
    assert spy.seen[0]["part_x_m"] != decision["true_context"]["part_x_m"]
    assert decision["observation"]["name"] == "large"


def test_memory_selector_reads_the_disturbed_context() -> None:
    from cnc_tending.memory.v3.selector import MemorySelector

    memory = MemorySelector([], "hybrid")
    spy = Spy(memory)
    cell = _cell(spy)
    cell.choose("grip")
    assert spy.seen[0] == cell.decisions[0]["context"]
    assert spy.seen[0] != cell.decisions[0]["true_context"]


def test_disturbances_do_not_change_the_physical_world() -> None:
    """With the nominal selector every decision is the validated option
    whatever is observed, so the two episodes must be identical: same
    start, same outcome, same safety verdict, same timing."""
    config = Configuration("t", "dev", 0, "billet", 7012, PhysicalVariation.none())
    records = []
    for level in ("accurate", "large"):
        c = Configuration(config.run, config.block, 0, "billet", 7012,
                          config.variation, observation=level)
        records.append(run_episode(Episode(c, "tuned-v3"), selector=NominalSelector()))
    a, b = records
    assert LARGE.delay_s > 0 and a["initial_state"] == b["initial_state"]
    for key in ("success", "dropped", "cycle_time_s", "recovery_attempts",
                "failed_stage", "seating_error_m", "unintended_contacts",
                "interlock_rejections", "terminal"):
        assert a[key] == b[key], key
    chosen = [[d["chosen"] for d in r["decisions"]] for r in records]
    assert chosen[0] == chosen[1]
    assert a["decisions"][-1]["context"] != b["decisions"][-1]["context"]
