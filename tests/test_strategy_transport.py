"""Transport comparison integrity (Phase 6C item 15)."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from cnc_tending.analysis.strategy_compare import Item, run_item
from cnc_tending.memory.v3.experience import category, local_outcome
from cnc_tending.strategy.variations import PhysicalVariation

RESULTS = Path("results/strategy/carry-compare-1.jsonl")


def stage(name: str, ok: bool = True) -> SimpleNamespace:
    return SimpleNamespace(stage=name, ok=ok, reason="ok" if ok else "failed",
                           steps=[])


def test_a_drop_is_a_carry_failure_and_an_unsafe_episode() -> None:
    names = ("acquire_workpiece", "verify_grasp", "prepare_machine",
             "transport_to_machine", "align_with_fixture")
    episode = SimpleNamespace(stages=[stage(n) for n in names], dropped=True,
                              success=False, unintended_contacts=[])
    assert local_outcome("carry", episode) == (False, "dropped part")
    assert category(episode) == "unsafe_stop"
    # The evaluator's verdict cannot turn a drop into a safe stop either.
    assert category(episode, {"category": "unsafe_stop"}) == "unsafe_stop"


@pytest.mark.skipif(not RESULTS.exists(), reason="carry-compare-1 not run here")
def test_a_recorded_carry_episode_reproduces_exactly() -> None:
    record = next(json.loads(line) for line in RESULTS.read_text().splitlines()
                  if '"carry-compare-1|carry|fast|billet|6147"' in line)
    item = Item("carry-compare-1", "carry", "fast", "billet", 6147,
                PhysicalVariation.from_dict(record["variation"]))
    again = run_item(item)
    assert again["success"] == record["success"]
    assert again["cycle_time_s"] == pytest.approx(record["cycle_time_s"], abs=1e-9)
    assert again["local"]["carry"] == record["local"]["carry"]
