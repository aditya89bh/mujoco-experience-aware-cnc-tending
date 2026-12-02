"""Seed partitions, provenance and cross-partition isolation."""

from dataclasses import replace

import pytest
from test_memory_experience import experience

from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.identity import episode_id
from cnc_tending.memory.provenance import (
    SEED_RANGES,
    Partition,
    partition_of_seed,
    provenance,
    require,
)
from cnc_tending.memory.stores import ContaminationError, IsolatedStore

USED_BEFORE_PHASE_6 = (11, 23, 37, 101, 102, 103, 104, 201, 202, 203, 204, 205, 206,
                       301, 302, 303, 304, 305)


def test_partitions_are_disjoint_and_cover_history() -> None:
    seen: set[int] = set()
    for seeds in SEED_RANGES.values():
        assert not seen & set(seeds)
        seen |= set(seeds)
    assert partition_of_seed(0) is Partition.DEVELOPMENT
    for seed in USED_BEFORE_PHASE_6:
        assert partition_of_seed(seed) in (Partition.DEVELOPMENT, Partition.RETIRED)
    with pytest.raises(ValueError):
        partition_of_seed(4000)


def test_evaluation_episodes_cannot_enter_a_population_store() -> None:
    store = IsolatedStore(ExternalMemoryAdapter.open("memory"), "population")
    for seed in (1001, 2001, 5001):
        record = replace(experience(), provenance=provenance(
            seed, "reactive-v1", "abc123", "run-1")).to_entry()
        if partition_of_seed(seed) is Partition.POPULATION:
            store.record(record)
        else:
            with pytest.raises(ContaminationError):
                store.record(record)
    with pytest.raises(ValueError):
        require(5001, Partition.POPULATION)
    assert require(1500, Partition.POPULATION) is Partition.POPULATION


def test_episode_identifiers_never_repeat_across_runs() -> None:
    assert episode_id("population-1", "F05|1001") != episode_id("validation-1",
                                                                 "F05|1001")
