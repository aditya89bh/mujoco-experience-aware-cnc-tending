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


def test_text_representation_is_deterministic_and_label_free() -> None:
    from memory_helpers import observation

    from cnc_tending.memory.semantic import describe_context, describe_experience
    from cnc_tending.memory.snapshot import snapshot

    experience = stored(index=7)
    text = describe_experience(experience)
    assert text == describe_experience(stored(index=7))
    assert "condition blocked motion" in text and "action replan mode reroute" in text
    assert "outcome verified; task resumed" in text
    for hidden in ("fault", "exp-", "ep-", "population", "F08", "obstacle"):
        assert hidden not in text, hidden
    # numbers are bucketed: a 1 N change in grip does not change the text
    a = describe_context(snapshot(context(obs=observation(finger_forces_n=(20, 19)))))
    b = describe_context(snapshot(context(obs=observation(finger_forces_n=(20, 18)))))
    assert a == b and "grip firm" in a


def test_lexical_retrieval() -> None:
    from memory_helpers import observation

    from cnc_tending.failures.symptoms import SymptomKind
    from cnc_tending.memory.hybrid import lexical_component, lexical_index
    from cnc_tending.memory.semantic import LEXICAL_VERSION, LexicalIndex

    same = stored(index=1)
    other = stored(index=2, stage="align_with_fixture",
                   finger_forces_n=(0.0, 0.0), part_supports=("input_tray",))
    index = ExperienceIndex([same, other])
    lexical = lexical_index(index.experiences)
    component = lexical_component(lexical)
    query = query_from_context(context(), OFFER)
    assert component(query, same, index) > 0.99
    assert component(query, same, index) > component(query, other, index)
    slipping = query_from_context(context(kinds=(SymptomKind.IN_HAND_SLIP,),
                                          obs=observation()), OFFER)
    assert component(slipping, same, index) < component(query, same, index)
    tiny = LexicalIndex({"a": "grip firm", "b": "grip weak"})
    assert tiny.similarity("grip firm", "a") > tiny.similarity("grip firm", "b")
    assert LEXICAL_VERSION.startswith("lexical")


def test_fusion_never_lets_text_override_physics() -> None:

    from cnc_tending.memory.hybrid import FUSION_WEIGHTS_V1, fused_scorer

    query = query_from_context(context(), OFFER)
    near = stored(index=1)
    # same words (stage, condition, symptoms, grip, vise ...) but the part is
    # 30 cm away: physically a different situation
    far = stored(index=2, part_position_m=(0.72, -0.1, 0.83),
                 tcp_position_m=(0.72, -0.1, 0.9))
    index = ExperienceIndex([near, far])
    scorer = fused_scorer(index.experiences)
    lexical = scorer.scores(query, far, index)["lexical"]
    assert lexical > 0.9                                   # reads the same
    scored = scorer.score_experiences(query, index, min_similarity=0.0)
    assert [s.experience for s in scored] == [near]        # but is not admitted
    assert sum(FUSION_WEIGHTS_V1.values()) == 1.0


def test_hybrid_policy_is_registered_and_traced(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from cnc_tending.memory.configuration import MemoryConfig
    from cnc_tending.memory.hybrid_policy import HybridMemoryPolicy
    from cnc_tending.memory.policies import build_policy
    from cnc_tending.recovery.controller import controller
    from cnc_tending.recovery.reactive import ReactivePolicy, variant

    high = Proposal(A.REPLAN, "", {"mode": "reroute", "raise_m": 0.1})
    policy = HybridMemoryPolicy([stored(high, index=i) for i in range(3)])
    handler = controller("hybrid-memory", memory=policy)
    assert handler is not None and handler.coordinator.policy is policy
    proposals = policy.propose(context())
    assert variant(proposals[0]) == variant(high)
    assert sorted(map(variant, proposals)) == sorted(
        map(variant, ReactivePolicy().propose(context())))
    assert policy.decision_traces()[0]["confidence"] == "recommend"
    built = build_policy(MemoryConfig(path=tmp_path / "none.sqlite",
                                      policy="hybrid-memory"))
    assert isinstance(built, HybridMemoryPolicy) and built.notes
