"""Feature contribution analysis on population-style data."""

import json
from dataclasses import replace
from pathlib import Path

from test_memory_policy_integration import HIGH
from test_memory_retrieval import stored

from cnc_tending.analysis.feature_contribution import analyse
from cnc_tending.memory.identity import ExperienceIdentity


def test_a_dominating_feature_is_identified() -> None:
    corpus = [replace(stored(HIGH, index=i, seating_error_m=0.01 * i),
                      identity=ExperienceIdentity.create(f"ep-{i}", 0, "r", "c", 1.0))
              for i in range(4)]
    report = analyse(corpus)
    assert report["pairs"] == 6
    top = next(iter(report["mean_distance_share"]))
    assert top == "fixture.seating_error_m"
    assert report["per_feature"]["fixture.seating_error_m"]["spread_over_scale"] > 1


def test_same_configuration_pairs_are_skipped() -> None:
    corpus = [replace(stored(HIGH, index=i),
                      identity=ExperienceIdentity.create(f"ep-{i}", 0, "r", "c", 1.0))
              for i in range(3)]
    same = {f"ep-{i}": "P|F08|high|billet|1001" for i in range(3)}
    assert analyse(corpus, same)["pairs"] == 0


def test_committed_population_analysis() -> None:
    report = json.loads(Path("docs/data/phase6b_feature_analysis.json").read_text())
    assert next(iter(report["mean_distance_share"])) == "fixture.seating_error_m"
