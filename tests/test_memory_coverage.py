"""Corpus coverage and evidence-independence accounting."""

import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

from test_memory_policy_integration import HIGH
from test_memory_retrieval import REROUTE, stored

from cnc_tending.analysis.memory_coverage import (
    configuration,
    coverage,
    situation,
    unseen,
)
from cnc_tending.memory.identity import ExperienceIdentity
from cnc_tending.memory.outcome import rejected


def attempt(episode: str, index: int, proposal, ok: bool):  # type: ignore[no-untyped-def]
    base = stored(proposal, verified=ok, index=index)
    return replace(base, identity=ExperienceIdentity.create(episode, index, "r", "c",
                                                            1.0))


def test_independence_is_counted_by_configuration() -> None:
    corpus = [attempt("ep-a", 0, REROUTE, False), attempt("ep-a", 1, REROUTE, True),
              attempt("ep-b", 0, REROUTE, True), attempt("ep-c", 0, HIGH, True)]
    config_of = {"ep-a": "P|F08|high|billet|1001", "ep-b": "P|F08|high|billet|1001",
                 "ep-c": "P|F08|medium|billet|1001"}
    report = coverage(corpus, config_of=config_of)
    name = situation(corpus[0])
    low = report["per_situation"][name]["variants"]["replan(mode=reroute,raise_m=0.05)"]
    assert (low["attempts"], low["episodes"], low["configurations"]) == (3, 2, 1)
    assert (low["successes"], low["failures"]) == (2, 1)
    assert name in report["flags"]["conflicting"]
    assert name in report["flags"]["insufficient_independent"]   # 1 config each
    assert report["independent_configurations"] == 2


def test_flags_and_unseen_situations() -> None:
    single = [attempt(f"ep-{i}", 0, REROUTE, True) for i in range(3)]
    refused = replace(single[0], identity=ExperienceIdentity.create(
        "ep-x", 0, "r", "c", 1.0), outcome=rejected(("budget",)), after=None)
    report = coverage([*single, refused])
    name = situation(single[0])
    assert report["flags"]["single_action"] == [name]
    assert report["per_situation"][name]["refused_proposals"] == 1
    decided = Counter({name: 2, "clamp|insufficient_clamp|billet": 3})
    assert unseen(report, decided) == {"clamp|insufficient_clamp|billet": 3}
    assert configuration("P|explore|F01|low|billet|1001") == "P|F01|low|billet|1001"


def test_committed_population_report_is_consistent() -> None:
    report = json.loads(Path("docs/data/phase6b_coverage_population1.json").read_text())
    assert report["experiences"] == 363 and report["episodes"] == 160
    assert report["independent_configurations"] == 80        # twins halve evidence
