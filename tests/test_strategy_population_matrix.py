"""The population matrix (item 32) uses only 6c-population seeds, disjoint
from every development matrix, and stays within the declared budget."""

from pathlib import Path

from cnc_tending.analysis.strategy_compare import load_matrix
from cnc_tending.memory.v3.provenance import PARTITIONS_6C, RESERVED

EXPERIMENTS = Path("experiments")


def test_population_matrix_seeds_and_budget() -> None:
    _, items = load_matrix(EXPERIMENTS / "strategy_population_6c.json")
    seeds = {i.seed for i in items}
    assert seeds <= set(PARTITIONS_6C["6c-population"])
    assert not seeds & set(RESERVED)
    assert 100 <= len(items) <= 200
    assert len({i.configuration for i in items}) == 60
    by_choice = {(i.choice, i.option) for i in items}
    assert by_choice == {("carry", "brisk"), ("carry", "fast"), ("carry", "validated"),
                         ("insertion", "nominal"), ("insertion", "staged")}


def test_population_disjoint_from_development_runs() -> None:
    _, population = load_matrix(EXPERIMENTS / "strategy_population_6c.json")
    seeds = {i.seed for i in population}
    for path in EXPERIMENTS.glob("strategy_*_6c*.json"):
        if path.name == "strategy_population_6c.json":
            continue
        _, items = load_matrix(path)
        assert not seeds & {i.seed for i in items}, path.name


def test_pilot_matrix_on_fresh_pilot_seeds() -> None:
    _, items = load_matrix(EXPERIMENTS / "strategy_pilot_6c.json")
    seeds = {i.seed for i in items}
    assert seeds <= set(PARTITIONS_6C["6c-pilot"])
    assert 30 <= len({i.configuration for i in items}) <= 50
    assert {i.selector for i in items} == {
        "tuned-v3", "reactive-v3", "memory-structured-v3", "memory-hybrid-v3",
        "memory-disabled-v3"}
    assert {i.store for i in items} == {"results/strategy/store-population-1.sqlite"}
