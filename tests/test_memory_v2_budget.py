"""Exploration budgets and coverage-driven stopping."""

from cnc_tending.memory.v2.budget import Collector, ExplorationBudget
from cnc_tending.memory.v2.schedule import Planned

LOW, HIGH = "replan(mode=reroute,raise_m=0.05)", "replan(mode=reroute,raise_m=0.1)"


def fake(item: Planned) -> dict[str, object]:
    return {"forced": item.choice, "cycle_time_s": 100.0, "wall_time_s": 10.0}


def plan(n: int) -> list[Planned]:
    return [Planned("F08", "high", "billet", 3100 + i, choice)
            for i in range(n) for choice in (LOW, HIGH)]


def test_coverage_target_stops_collection() -> None:
    collector = Collector(ExplorationBudget(coverage_target=2))
    records = collector.collect(plan(5), fake)
    assert len(records) == 4 and collector.skipped["coverage_met"] == 6


def test_budgets_and_redundancy() -> None:
    assert len(Collector(ExplorationBudget(episodes=3)).collect(plan(5), fake)) == 3
    timed = Collector(ExplorationBudget(sim_time_s=250.0))
    assert len(timed.collect(plan(5), fake)) == 3
    option = Collector(ExplorationBudget(per_option=1))
    assert len(option.collect(plan(5), fake)) == 2
    twice = Collector(ExplorationBudget())
    items = plan(1)
    assert len(twice.collect(items + items, fake)) == 2
    assert twice.skipped["redundant"] == 2


def test_unforced_runs_do_not_count_as_coverage() -> None:
    collector = Collector(ExplorationBudget(coverage_target=1))
    records = collector.collect(plan(3), lambda item: {"forced": ""})
    assert len(records) == 6                     # no genuine decision was observed
