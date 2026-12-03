"""Retrieval calibration against paired ground truth."""

from dataclasses import asdict, replace

import pytest
from test_memory_retrieval import REROUTE, stored

from cnc_tending.memory.identity import ExperienceIdentity
from cnc_tending.memory.v2.calibration import (
    V1,
    Decision,
    RetrievalConfig,
    Retriever,
    candidates,
    decisions,
    evaluate,
    fit_scales,
    select,
    source_of_seed,
)
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.policy import Proposal

HIGH = Proposal(A.REPLAN, "", {"mode": "reroute", "raise_m": 0.1})
LOW_V = "replan(mode=reroute,raise_m=0.05)"
HIGH_V = "replan(mode=reroute,raise_m=0.1)"


def unit_attempt(proposal: Proposal, ok: bool, n: int):  # type: ignore[no-untyped-def]
    base = stored(proposal, verified=ok)
    return replace(base, identity=ExperienceIdentity.create(f"ep-{n}", 0, "r", "c",
                                                            1.0),
                   provenance={"configuration": f"cfg-{n}"})


def corpus():  # type: ignore[no-untyped-def]
    return ([unit_attempt(REROUTE, False, n) for n in range(3)]
            + [unit_attempt(HIGH, True, n) for n in range(3, 6)])


def test_support_is_counted_in_independent_units() -> None:
    twins = [replace(unit_attempt(REROUTE, True, 0),
                     identity=ExperienceIdentity.create(f"ep-{n}", 0, "r", "c", 1.0))
             for n in range(4)]                     # one configuration, 4 episodes
    estimate = Retriever(twins, RetrievalConfig("t")).estimate(twins[0].before, LOW_V)
    assert estimate.support == 1
    v1 = Retriever(twins, V1).estimate(twins[0].before, LOW_V)
    assert v1.support == 1      # the harness counts units for every representation


def test_evaluation_scores_and_counts_helped_decisions() -> None:
    data = corpus()
    decision = Decision("F08|high|billet|3501", "align_with_fixture", "billet",
                        data[0].before, LOW_V, local={LOW_V: False, HIGH_V: True},
                        episode={LOW_V: False, HIGH_V: True})
    result = evaluate(RetrievalConfig("v2"), data, [decision])
    assert result["coverage"] == 1.0 and result["pairwise_accuracy"] == 1.0
    assert result["brier"] < 0.25
    assert result["decision_outcomes"]["helped"] == 1
    assert select([result])["config"] == "v2"
    harmful = {**result, "decision_outcomes": {**result["decision_outcomes"],
                                               "harmed": 1}}
    assert select([harmful])["config"] is None


def test_scales_only_from_development_or_tuning() -> None:
    snaps = [(e.before, "tuning") for e in corpus()]
    scales = fit_scales(snaps * 2)
    assert all(s > 0 for s in scales.values())
    with pytest.raises(ValueError):
        fit_scales([(corpus()[0].before, "held_out")])
    assert source_of_seed(3550) == "tuning" and source_of_seed(3650) == "held_out"
    with pytest.raises(ValueError):
        source_of_seed(3750)
    assert [c.name for c in candidates(scales)] == ["v1", "v2-physical", "v2-fitted"]


def test_decisions_need_identical_pre_decision_state() -> None:
    data = corpus()

    def branch(forced: str, state: str, ok: bool):  # type: ignore[no-untyped-def]
        attempt = next(e for e in data if e.action.variant == forced)
        entry = asdict(attempt.to_entry())
        return {"configuration": "c1", "choice_offered": True, "forced": forced,
                "decision_state": state, "decision_stage": "align_with_fixture",
                "planned": {"part": "billet"}, "success": ok, "entries": [entry],
                "exploration": [{"offered": [LOW_V, HIGH_V, "escalate()"]}]}
    found = decisions([branch(LOW_V, "s", False), branch(HIGH_V, "s", True)])
    assert len(found) == 1 and found[0].default == LOW_V
    assert found[0].episode == {LOW_V: False, HIGH_V: True}
    assert not decisions([branch(LOW_V, "s", False), branch(HIGH_V, "t", True)])


def test_calibration_splits_are_disjoint_halves_of_the_partition() -> None:
    import json
    from pathlib import Path

    from cnc_tending.analysis.population_v2 import load_matrix
    from cnc_tending.memory.v2.provenance import CALIBRATION_SPLITS, PARTITIONS_6B

    tuning, held = (set(CALIBRATION_SPLITS[k]) for k in ("tuning", "held_out"))
    assert not tuning & held
    assert tuning | held == set(PARTITIONS_6B["6b-calibration"])
    seeds = {}
    for split in ("tuning", "held_out"):
        path = Path(f"experiments/memory_calibration_6b_{split}.json")
        assert json.loads(path.read_text())["split"] == split
        seeds[split] = {i.seed for i in load_matrix(path)[1]}
        assert seeds[split] <= set(CALIBRATION_SPLITS[split])
    assert not seeds["tuning"] & seeds["held_out"]


def test_threshold_selection_prefers_gain_then_conservative() -> None:
    from cnc_tending.memory.v2.calibration import select_thresholds, threshold_grid

    grid = threshold_grid(RetrievalConfig("v2"))
    assert len(grid) == 45 and {c.min_support for c in grid} == {1, 2, 3}

    def result(helped: int, harmed: int) -> dict:  # type: ignore[type-arg]
        return {"brier": 0.2, "coverage": 0.5, "decision_outcomes": {
            "helped": helped, "harmed": harmed, "unchanged": 0, "acted": 0}}
    flat = [result(0, 0) for _ in grid]
    chosen = select_thresholds(grid, flat)
    assert (chosen["min_similarity"], chosen["min_support"], chosen["margin"]) == (
        0.7, 3, 0.2)                     # no gain: most conservative, not least
    better = [result(1, 0) if c.min_similarity == 0.4 else result(2, 1) for c in grid]
    assert select_thresholds(grid, better)["min_similarity"] == 0.4
