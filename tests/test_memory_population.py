"""Memory population protocol."""

import json
from pathlib import Path

import pytest
from memory_helpers import context

from cnc_tending.analysis.memory_benchmark import (
    MemoryEpisode,
    ingest,
    load_matrix,
    run_memory_episode,
)
from cnc_tending.failures.benchmark import FailureEpisodeSpec
from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.exploration import ExploratoryPolicy
from cnc_tending.memory.persistence import load_valid
from cnc_tending.recovery.reactive import ReactivePolicy, variant


def test_exploration_offers_the_reactive_actions_reproducibly() -> None:
    reactive = sorted(variant(p) for p in ReactivePolicy().propose(context()))
    orders = {tuple(variant(p) for p in ExploratoryPolicy(s).propose(context()))
              for s in range(20)}
    assert all(sorted(o) == reactive for o in orders) and len(orders) > 1
    assert all(o[-1] == "escalate()" for o in orders)
    assert [variant(p) for p in ExploratoryPolicy(3).propose(context())] == [
        variant(p) for p in ExploratoryPolicy(3).propose(context())]


def test_declared_matrix_uses_population_seeds_only(tmp_path: Path) -> None:
    matrix, items = load_matrix(Path("experiments/memory_population.json"))
    assert len(items) == 288 and {i.spec.controller for i in items} == {
        "reactive", "explore"}
    bad = json.loads(Path("experiments/memory_population.json").read_text())
    bad["sets"]["P"]["seed_parts"] = [[5001, "billet"]]          # evaluation seed
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        load_matrix(path)


def test_population_episode_records_and_ingests(tmp_path: Path) -> None:
    item = MemoryEpisode("P", FailureEpisodeSpec("F05", "medium", "billet", 1001,
                                                 controller="explore"),
                         "population-test", record=True)
    record = run_memory_episode(item, commit="test")
    assert record["recording_errors"] == [] and record["entries"]
    store_path = tmp_path / "population" / "p.sqlite"
    totals = ingest([record, record], store_path)
    assert totals["written"] == len(record["entries"])
    assert totals["duplicates"] == len(record["entries"]) and totals["errors"] == 0
    experiences, episodes, problems = load_valid(
        ExternalMemoryAdapter.open("sqlite", store_path, read_only=True))
    assert problems == [] and len(episodes) == 1
    assert all(e.provenance["partition"] == "population"
               and e.provenance["generation"] == "exploratory" for e in experiences)


def test_validation_matrix_is_declared_on_validation_seeds() -> None:
    from collections import Counter

    from cnc_tending.memory.provenance import Partition, partition_of_seed

    matrix, items = load_matrix(Path("experiments/memory_validation.json"))
    assert len(items) == 170
    assert {partition_of_seed(i.spec.seed) for i in items} == {Partition.VALIDATION}
    counts = Counter((i.set, i.spec.controller) for i in items)
    assert counts[("V_observed", "reactive")] == counts[("V_observed",
                                                          "hybrid-memory")] == 40
    assert {i.store for i in items if i.set == "V_empty"} == {
        "results/memory/empty.sqlite"}
