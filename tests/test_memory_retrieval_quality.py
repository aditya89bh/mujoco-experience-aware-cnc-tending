"""Retrieval correctness and latency on handcrafted experiences."""

import random
import time

from memory_helpers import context
from test_memory_retrieval import REROUTE, stored

from cnc_tending.memory.confidence import Confidence, assess
from cnc_tending.memory.ranking import ExperienceIndex, rank_actions, score_experiences
from cnc_tending.memory.retrieval import query_from_context
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.policy import Proposal

HIGH = Proposal(A.REPLAN, "", {"mode": "reroute", "raise_m": 0.1})
OFFER = [REROUTE, HIGH, Proposal(A.ESCALATE, "")]


def query():  # type: ignore[no-untyped-def]
    return query_from_context(context(), OFFER)


def test_relevant_experience_ranks_above_less_similar() -> None:
    near = stored(HIGH, index=1, part_position_m=(0.425, -0.1, 0.83))
    far = stored(HIGH, index=2, part_position_m=(0.55, -0.1, 0.83))
    scored = score_experiences(query(), [far, near], min_similarity=0.0)
    assert [s.experience for s in scored] == [near, far]
    assert scored[0].similarity > scored[1].similarity


def test_irrelevant_experiences_are_rejected() -> None:
    other_stage = stored(HIGH, stage="transport_to_machine", index=3)
    unoffered = stored(Proposal(A.RETRY_CLAMP, ""), index=4)
    assert score_experiences(query(), [other_stage, unoffered], 0.0) == []


def test_negative_evidence_changes_the_recommendation() -> None:
    memory = [stored(REROUTE, verified=False, index=i) for i in range(3)] + [
        stored(HIGH, index=10 + i) for i in range(3)]
    verdict = assess(rank_actions(score_experiences(query(), memory, 0.5)), 2)
    assert verdict.confidence is Confidence.RECOMMEND
    assert verdict.recommended is not None and verdict.recommended.action.action == \
        HIGH.action.value and "0.1" in verdict.recommended.variant
    assert [e.variant for e in verdict.discouraged] == [
        "replan(mode=reroute,raise_m=0.05)"]


def test_ranking_is_deterministic_under_reordering() -> None:
    memory = [stored(HIGH if i % 3 else REROUTE, verified=i % 2 == 0, index=i)
              for i in range(12)]
    reference = rank_actions(score_experiences(query(), memory, 0.3))
    for seed in range(5):
        shuffled = memory[:]
        random.Random(seed).shuffle(shuffled)
        assert rank_actions(score_experiences(query(), shuffled, 0.3)) == reference


def test_latency_with_a_thousand_experiences() -> None:
    memory = [stored(HIGH if i % 2 else REROUTE, verified=i % 3 == 0, index=i,
                     part_position_m=(0.40 + 0.0001 * i, -0.1, 0.83))
              for i in range(1000)]
    index = ExperienceIndex(memory)
    q = query()
    start = time.perf_counter()
    for _ in range(10):
        assess(rank_actions(score_experiences(q, index, 0.5)), 2)
    per_decision = (time.perf_counter() - start) / 10
    assert per_decision < 0.5, per_decision   # generous bound; measured 0.024 s
