"""Phase 7 runner (items 17-25). Development seed 0 only: no evaluation
configuration is used to test or debug the runner."""

from __future__ import annotations

from typing import Any

import pytest

from cnc_tending.evaluation.cells import build_cell, make_selector
from cnc_tending.evaluation.controllers import CONTROLLERS
from cnc_tending.evaluation.matrix import Configuration, Episode
from cnc_tending.evaluation.runner import TimedSelector, injector, run_episode
from cnc_tending.strategy.cell import StrategyCell
from cnc_tending.strategy.variations import PhysicalVariation

NOMINAL = PhysicalVariation.none()
# F09 high on the irregular part ends early: a short episode with recovery
SHORT = Configuration("test", "T", 0, "irregular", 0, NOMINAL, "F09", "high")
NORMAL = Configuration("test", "T", 1, "billet", 0, NOMINAL)


@pytest.fixture(scope="module")
def short_records() -> dict[str, dict[str, Any]]:
    return {name: run_episode(Episode(SHORT, name))
            for name in ("fixed", "memory-hybrid-v3")}


def test_every_controller_builds_its_own_cell() -> None:
    for name, s in CONTROLLERS.items():
        cell, handler = build_cell(name, "billet", 0, NOMINAL)
        assert isinstance(cell, StrategyCell) == (s.cell == "strategy")
        assert (handler is None) == (s.recovery == "fixed")
        if isinstance(cell, StrategyCell):
            assert cell.selector.name == make_selector(name).name  # type: ignore[union-attr]
            cell.stop_monitor()


def test_injector_follows_the_configuration() -> None:
    assert injector(NORMAL).plans == []
    assert len(injector(SHORT).plans) == 1


def test_timed_selector_passes_through() -> None:
    inner = make_selector("tuned-v3")
    timed = TimedSelector(inner)
    assert timed.name == inner.name and timed.explanations == []  # type: ignore[union-attr]


def test_episode_record(short_records: dict[str, dict[str, Any]]) -> None:
    fixed, hybrid = short_records["fixed"], short_records["memory-hybrid-v3"]
    for r in (fixed, hybrid):
        assert r["exception"] == "" and r["configuration"] == SHORT.id
        assert r["failure"]["verdict"] and set(r["local"]) == {"grip", "carry",
                                                               "insertion"}
    assert fixed["recovery_attempts"] == 0 and fixed["decisions"] == []
    assert hybrid["decisions"] and len(hybrid["selector_calls_s"]) == len(
        hybrid["decisions"]) == len(hybrid["memory"])
