"""Hybrid retrieval and policy behaviour, including a real episode."""

from dataclasses import replace

from memory_helpers import context, observation
from test_memory_policy_integration import HIGH, fixture_memory, run
from test_memory_retrieval import REROUTE, stored

from cnc_tending.memory.hybrid import fused_scorer
from cnc_tending.memory.hybrid_policy import HybridMemoryPolicy
from cnc_tending.memory.ranking import ExperienceIndex
from cnc_tending.memory.recording import EpisodeRecorder, RecordingController
from cnc_tending.memory.retrieval import query_from_context
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.controller import controller
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.reactive import ReactivePolicy, variant

OFFER = [REROUTE, HIGH, Proposal(A.ESCALATE, "")]
REACTIVE = [variant(p) for p in ReactivePolicy().propose(context())]


def order(memory, ctx=None) -> list[str]:  # type: ignore[no-untyped-def]
    return [variant(p) for p in HybridMemoryPolicy(memory).propose(ctx or context())]


def test_physically_similar_but_differently_described() -> None:
    reworded = [replace(e, before=replace(e.before, failure_reason="approach "
                                          "stopped: contact with something"))
                for e in (stored(HIGH, index=i) for i in range(3))]
    assert order(reworded)[0] == variant(HIGH)


def test_similar_words_but_incompatible_context() -> None:
    other_stage = [stored(HIGH, stage="transport_to_machine", index=i)
                   for i in range(3)]
    assert order(other_stage) == REACTIVE


def test_conflicting_component_scores_resolve_deterministically() -> None:
    query = query_from_context(context(), OFFER)
    a = stored(HIGH, index=1, part_position_m=(0.43, -0.1, 0.83))
    b = replace(stored(HIGH, index=2), before=replace(
        stored(HIGH, index=2).before, failure_reason="completely different words"))
    index = ExperienceIndex([a, b])
    scorer = fused_scorer(index.experiences)
    first = scorer.score_experiences(query, index, 0.0)
    assert first == scorer.score_experiences(query, ExperienceIndex([b, a]), 0.0)


def test_empty_store_and_missing_features_fall_back() -> None:
    assert order([]) == REACTIVE
    cylinder_ctx = context(obs=observation(part_shape="cylinder"))
    cylinder = [stored(HIGH, shape="cylinder", index=i) for i in range(3)]
    assert order(cylinder, cylinder_ctx)[0] == variant(HIGH)   # yaw masked, still ok


def test_safety_rejection_and_valid_physical_recovery() -> None:
    recorder = EpisodeRecorder("ep-real", "reactive-v1", "cfg")
    run(RecordingController(ReactivePolicy(), recorder))
    first = next(e for e in recorder.experiences if e.after is not None)
    policy = HybridMemoryPolicy(fixture_memory(first))
    handler = controller("hybrid-memory", memory=policy)
    assert handler is not None
    episode, _ = run(handler)
    executed = [e for e in episode.recovery_events if e["result"]]
    assert executed[0]["variant"] == variant(HIGH)
    assert executed[0]["result"]["status"] == "verified"      # type: ignore[index]
    refused = [e for e in episode.recovery_events if e["rejected"]]
    trace = policy.decision_traces()
    assert sum(len(t["refused"]) for t in trace) == len(refused)  # type: ignore[arg-type,misc]
