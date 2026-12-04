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
