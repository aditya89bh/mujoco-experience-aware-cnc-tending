from pathlib import Path

from cnc_tending.phase8 import population, protocols
from cnc_tending.phase8.partitions import PARTITIONS_8

MATRIX = Path("experiments/phase8_population.json")


def test_collection_uses_population_seeds_only() -> None:
    protocols.check(MATRIX)
    _, episodes = population.load(MATRIX)
    assert len(episodes) == 195
    seeds = {e.configuration.seed for e in episodes}
    assert seeds <= set(PARTITIONS_8["8-population"])
    failures = [e for e in episodes if e.configuration.failures]
    assert len(failures) == 36
    assert {e.controller for e in failures} == {"tuned-v3", "memory-disabled-v3"}
    assert not any(e.configuration.part == "cylinder"
                   and e.configuration.failures[0][0] == "F02" for e in failures)
    collected = [e for e in episodes if e.controller.startswith("collect-")]
    assert all(not e.configuration.failures for e in collected)


def test_phase8_experiences_serialise_like_the_frozen_entries() -> None:
    from dataclasses import replace

    from cnc_tending.memory.v3 import store
    from cnc_tending.memory.v3.experience import StrategyExperience
    from cnc_tending.phase8.adaptive import frozen_store

    original = frozen_store()[0]
    frozen = original.to_entry()
    mine = population.entry_of(original)
    assert mine.payload == frozen.payload and mine.metrics == frozen.metrics
    assert mine.summary == frozen.summary
    assert [t for t in mine.tags if not t.startswith("partition")] == \
        [t for t in frozen.tags if not t.startswith("partition")]
    for partition, seed in (("8-population", 7300), ("8-evaluation", 8650)):
        e = replace(original, partition=partition, seed=seed)
        entry = population.entry_of(e)
        assert f"partition_8:{partition}" in entry.tags
        assert StrategyExperience.from_entry(entry) == e
        assert store.from_payload(population.payload_of(e)) == e


def test_supplementary_and_transfer_collections() -> None:
    from cnc_tending.phase8.partitions import PARTITIONS_8

    _, first = population.load(MATRIX)
    grip_path = Path("experiments/phase8_population_grip.json")
    protocols.check(grip_path)
    _, grip = population.load(grip_path)
    assert len(grip) == 63
    used = {e.configuration.seed for e in first}
    assert not used & {e.configuration.seed for e in grip}       # no repeat
    assert all(e.configuration.variation.yaw_deg == 0.0 for e in grip)
    assert any(e.configuration.variation.mass_kg is not None for e in grip)
    transfer_path = Path("experiments/phase8_transfer_population.json")
    protocols.check(transfer_path)
    _, transfer = population.load(transfer_path)
    assert len(transfer) == 120
    assert {e.configuration.layout for e in transfer} == {"cell-b"}
    assert {e.configuration.seed for e in transfer} <= set(
        PARTITIONS_8["8-transfer-population"])
