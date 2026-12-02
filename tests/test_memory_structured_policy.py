"""Structured-memory policy decisions (synthetic contexts)."""

import pytest
from memory_helpers import context
from test_memory_retrieval import REROUTE, stored

from cnc_tending.memory.structured_policy import StructuredMemoryPolicy
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.controller import controller
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.reactive import ReactivePolicy, variant

HIGH = Proposal(A.REPLAN, "", {"mode": "reroute", "raise_m": 0.1})


def variants(proposals) -> list[str]:  # type: ignore[no-untyped-def]
    return [variant(p) for p in proposals]


def test_same_action_space_as_reactive() -> None:
    reactive = ReactivePolicy().propose(context())
    remembered = [stored(HIGH, index=i) for i in range(3)]
    memory = StructuredMemoryPolicy(remembered).propose(context())
    assert sorted(variants(memory)) == sorted(variants(reactive))
    assert variants(memory)[0] == variant(HIGH)          # memory reorders only
    assert variants(reactive)[0] == variant(REROUTE)


def test_registered_as_a_separate_controller() -> None:
    policy = StructuredMemoryPolicy([])
    handler = controller("structured-memory", memory=policy)
    assert handler is not None and handler.coordinator.policy is policy
    with pytest.raises(ValueError):
        controller("structured-memory")


def test_translation_uses_the_current_proposal() -> None:
    from cnc_tending.memory.ranking import rank_actions, score_experiences
    from cnc_tending.memory.retrieval import query_from_context
    from cnc_tending.memory.translation import translate

    offered = list(ReactivePolicy().propose(context()))
    ranked = rank_actions(score_experiences(
        query_from_context(context(), offered), [stored(HIGH, index=i)
                                                 for i in range(3)], 0.5))
    proposal = translate(ranked[0], offered)
    assert proposal is not None and proposal.rationale.startswith("memory:")
    current = next(p for p in offered if variant(p) == variant(HIGH))
    assert proposal.parameters == current.parameters
    assert translate(ranked[0], [p for p in offered if p != current]) is None


def test_parameter_adaptation_within_validated_values() -> None:
    from cnc_tending.memory.ranking import rank_actions, score_experiences
    from cnc_tending.memory.retrieval import query_from_context
    from cnc_tending.memory.translation import adapt

    offered = list(ReactivePolicy().propose(context()))
    # one success at 10 cm: too little to recommend, enough evidence on the
    # 5 cm failure to prefer the other validated height
    memory = [stored(REROUTE, verified=False, index=i) for i in range(2)] + [
        stored(HIGH, index=5)]
    evidence = rank_actions(score_experiences(query_from_context(context(), offered),
                                              memory, 0.5))
    adapted, notes = adapt(offered, evidence, min_support=2)
    assert variants(adapted)[:2] == [variant(HIGH), variant(REROUTE)]
    assert sorted(variants(adapted)) == sorted(variants(offered))
    assert notes == ["replan(mode=reroute): replan(mode=reroute,raise_m=0.05) -> "
                     "replan(mode=reroute,raise_m=0.1)"]
    unchanged, none = adapt(offered, [], min_support=2)
    assert unchanged == offered and none == []


def test_fallback_is_reactive_and_recorded(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from cnc_tending.memory.configuration import MemoryConfig
    from cnc_tending.memory.policies import build_structured_policy

    missing = MemoryConfig(path=tmp_path / "absent.sqlite")
    policy = build_structured_policy(missing)
    assert policy.notes and policy.notes[0].startswith("memory unavailable")
    reactive = ReactivePolicy().propose(context())
    assert variants(policy.propose(context())) == variants(reactive)
    assert policy.fallbacks == ["memory is empty"]
    thin = StructuredMemoryPolicy([stored(HIGH, index=1)])
    assert variants(thin.propose(context())) == variants(reactive)
    assert thin.fallbacks[0].startswith("insufficient")


def test_decision_trace_is_complete_and_reproducible() -> None:
    import json

    from cnc_tending.recovery.execution import RecoveryEvent
    from cnc_tending.recovery.results import ActionResult, ActionStatus

    memory = [stored(HIGH, index=i) for i in range(3)]

    def traced() -> list[dict[str, object]]:
        policy = StructuredMemoryPolicy(memory)
        handler = controller("structured-memory", memory=policy)
        assert handler is not None
        proposed = list(policy.propose(context()))
        events = handler.coordinator.events
        events.append(RecoveryEvent("align_with_fixture", proposed[0],
                                    ("robot touches the world",)))
        done = ActionResult(proposed[1].action, "align_with_fixture",
                            ActionStatus.VERIFIED, "ok", start_s=1.0, end_s=2.0,
                            resume_stage="seat_workpiece")
        events.append(RecoveryEvent("align_with_fixture", proposed[1], result=done))
        return policy.decision_traces()

    trace = traced()[0]
    assert trace["confidence"] == "recommend" and trace["fallback"] == ""
    assert len(trace["candidates"]) == 3                       # type: ignore[arg-type]
    assert trace["proposed"][0] == variant(HIGH)               # type: ignore[index]
    assert trace["refused"] == [[variant(HIGH), ["robot touches the world"]]]
    assert trace["executed"] and trace["outcome"] == "verified"
    assert json.dumps(traced()) == json.dumps(traced())
