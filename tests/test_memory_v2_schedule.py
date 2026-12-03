"""Phase 6B partitions and paired exploration scheduling."""

import pytest

from cnc_tending.memory.provenance import SEED_RANGES
from cnc_tending.memory.provenance import Partition as P6
from cnc_tending.memory.v2.provenance import (
    PARTITIONS_6B,
    partition_of_seed,
    provenance,
    require,
)
from cnc_tending.memory.v2.schedule import Target, schedule

LOW, HIGH = "replan(mode=reroute,raise_m=0.05)", "replan(mode=reroute,raise_m=0.1)"


def test_partitions_are_disjoint_from_everything_earlier() -> None:
    old = [set(r) for r in SEED_RANGES.values()]
    new = [set(r) for r in PARTITIONS_6B.values()]
    for i, a in enumerate(new):
        assert all(not a & b for b in old)
        assert all(not a & b for b in new[i + 1:])
    assert not set().union(*new) & set(SEED_RANGES[P6.EVALUATION])
    assert partition_of_seed(3150) == "6b-population"
    assert partition_of_seed(2001) == "validation"
    with pytest.raises(ValueError):
        require(5001, "6b-population")


def test_provenance_keeps_store_isolation_and_adds_phase() -> None:
    tags = provenance(3150, "explore-alt-v1", "abc", "run", "paired", forced=LOW)
    assert tags["partition"] == "population" and tags["partition_6b"] == (
        "6b-population") and tags["forced"] == LOW


def test_schedule_is_paired_deterministic_and_budgeted() -> None:
    targets = [Target("F08", ("medium", "high"), ("billet", "irregular"),
                      (LOW, HIGH), configurations=3)]
    plan = schedule(targets, seed=7)
    assert plan == schedule(targets, seed=7) and plan != schedule(targets, seed=8)
    assert len(plan) == 12
    by_config: dict[str, set[str]] = {}
    for item in plan:
        by_config.setdefault(item.configuration, set()).add(item.choice)
        assert partition_of_seed(item.seed) == "6b-population"
    assert all(v == {LOW, HIGH} for v in by_config.values())        # paired
    assert len(schedule(targets, seed=7, budget=5)) == 5
    assert len(schedule(targets, seed=7, per_option_cap=2)) == 4
