"""Hybrid retrieval components, fusion and policy."""

import pytest
from memory_helpers import context
from test_memory_retrieval import REROUTE, stored

from cnc_tending.memory.hybrid import (
    HybridScorer,
    context_tags,
    structured_component,
    tag_component,
)
from cnc_tending.memory.ranking import ExperienceIndex
from cnc_tending.memory.retrieval import query_from_context
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.policy import Proposal

OFFER = [REROUTE, Proposal(A.ESCALATE, "")]


def test_components_and_upstream_tag_score() -> None:
    query = query_from_context(context(), OFFER)
    same = stored(index=1)
    index = ExperienceIndex([same])
    assert structured_component(query, same, index) == 1.0
    assert tag_component(query, same, index) == 1.0
    assert "condition:blocked_motion" in context_tags(same.before)


def test_scorer_filters_before_scoring() -> None:
    query = query_from_context(context(), OFFER)
    index = ExperienceIndex([stored(index=1), stored(shape="cylinder", index=2)])
    scorer = HybridScorer({"structured": structured_component, "tags": tag_component},
                          {"structured": 0.5, "tags": 0.5})
    scored = scorer.score_experiences(query, index, min_similarity=0.0)
    assert [s.experience.before.part_shape for s in scored] == ["billet"]
    with pytest.raises(ValueError):
        HybridScorer({"structured": structured_component}, {"tags": 1.0})
