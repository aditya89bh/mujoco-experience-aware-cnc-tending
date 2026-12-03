"""Recording the exact action performed (Phase 6C item 05)."""

import pytest
from strategy_helpers import strategy_cell

from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.contracts import EntryQuery
from cnc_tending.memory.v3.experience import KIND, StrategyExperience, experiences
from cnc_tending.memory.v3.provenance import (
    PARTITIONS_6C,
    RESERVED,
    all_ranges,
    partition_of_seed,
    require,
)
from cnc_tending.tending.cycle import run_cycle


def test_phase6c_partitions_are_disjoint_from_every_other_range() -> None:
    ranges = list(all_ranges().items())
    for i, (a, ra) in enumerate(ranges):
        for b, rb in ranges[i + 1:]:
            assert not set(ra) & set(rb), (a, b)
    for seeds in PARTITIONS_6C.values():
        assert not set(seeds) & set(RESERVED)
    with pytest.raises(ValueError):
        require(5000, "6c-development")
    with pytest.raises(ValueError):
        require(6250, "6c-development")
    assert partition_of_seed(6650) == "6c-pilot"


def test_an_episode_records_each_choice_with_its_execution_and_outcomes() -> None:
    cell = strategy_cell("billet", seed=6002)
    episode = run_cycle(cell, "billet", 6002)
    found = experiences(episode, cell.decisions, "ep-1", "cfg-1", 6002)
    assert [e.choice for e in found] == ["grip", "carry", "insertion"]
    grip, carry, insertion = found
    assert episode.success and all(e.local_success for e in found)
    # What was executed, not only what was named.
    assert grip.option.parameters.as_dict()["depth_m"] == 0.015
    assert grip.execution["finger_force_n"] > 10.0
    assert carry.execution["carry_s"] > 0.0 and carry.execution["max_slip_m"] < 0.005
    assert insertion.execution["seat_attempts"] == 1.0
    assert insertion.execution["seating_error_m"] < 0.002
    # Implementation versions travel with every record.
    for e in found:
        assert set(e.versions) == {"cell", "options", "parameters", "validation"}
        assert e.partition == "6c-development"
    # The controller-visible context never carries configured physics.
    for e in found:
        assert not {"mass_kg", "friction", "com"} & set(e.context)
    assert carry.context["held"] and "lift_slip_m" in carry.context

    store = ExternalMemoryAdapter.open("memory")
    for e in found:
        store.record(e.to_entry())
    back = [StrategyExperience.from_entry(x) for x in store.retrieve(EntryQuery(
        kind=KIND))]
    assert sorted(back, key=lambda e: e.choice) == sorted(found, key=lambda e: e.choice)
