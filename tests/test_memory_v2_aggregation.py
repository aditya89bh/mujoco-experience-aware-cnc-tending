"""Contextual action-outcome aggregation over independent units."""

from dataclasses import replace

from test_memory_retrieval import REROUTE, stored

from cnc_tending.memory.experience import EpisodeRecord
from cnc_tending.memory.identity import ExperienceIdentity
from cnc_tending.memory.outcome import EpisodeLevel, EpisodeOutcome
from cnc_tending.memory.v2.aggregation import Neighbour, aggregate, episode_map

LOW = "replan(mode=reroute,raise_m=0.05)"


def attempt(episode: str, config: str, ok: bool, index: int = 0):  # type: ignore[no-untyped-def]
    base = stored(REROUTE, verified=ok)
    return replace(base, identity=ExperienceIdentity.create(episode, index, "r", "c",
                                                            1.0 + index),
                   provenance={"configuration": config})


def episode(name: str, category: str) -> EpisodeRecord:
    level = {"completed": EpisodeLevel.MANUFACTURING_COMPLETED,
             "safe_stop": EpisodeLevel.SAFE_ESCALATION,
             "unsafe_stop": EpisodeLevel.UNSAFE_TERMINATION}[category]
    return EpisodeRecord(EpisodeOutcome(name, level, category, 1, 60.0))


def test_twins_count_once_and_rates_are_unit_means() -> None:
    near = [Neighbour(attempt("e1", "A", True), 0.9),
            Neighbour(attempt("e2", "A", True), 0.8),     # twin of the same config
            Neighbour(attempt("e3", "B", False), 0.6)]
    episodes = episode_map([episode("e1", "completed"), episode("e2", "completed"),
                            episode("e3", "unsafe_stop")])
    stats = aggregate(near, episodes)[LOW]
    assert (stats.units, stats.attempts) == (2, 3)
    assert abs(stats.weight - 1.5) < 1e-9
    assert abs(stats.successes - 0.9) < 1e-9 and abs(stats.failures - 0.6) < 1e-9
    assert abs(stats.completed - 0.6) < 1e-9 and abs(stats.unsafe - 0.4) < 1e-9
    assert (stats.unsafe_units, stats.success_units, stats.failure_units) == (1, 1, 1)


def test_escalations_and_refusals_are_not_aggregated() -> None:
    from cnc_tending.memory.outcome import rejected

    refused = replace(attempt("e1", "A", True), after=None,
                      outcome=rejected(("budget",)))
    assert aggregate([Neighbour(refused, 1.0)], {}) == {}
