"""Structured-memory policy: synthetic memories and a real physical episode.

The handcrafted memories below are test fixtures: they reuse a real
recorded pre-action snapshot with chosen actions and outcomes, to check
how the policy reacts to positive, negative, conflicting, incompatible
and unsafe memories. They are not experimental data.
"""

from dataclasses import replace

from failure_helpers import armed
from memory_helpers import context
from test_memory_retrieval import REROUTE, stored

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.memory.action import represent
from cnc_tending.memory.experience import RecoveryExperience
from cnc_tending.memory.identity import ExperienceIdentity
from cnc_tending.memory.outcome import ActionLevel, ActionOutcome
from cnc_tending.memory.recording import EpisodeRecorder, RecordingController
from cnc_tending.memory.structured_policy import StructuredMemoryPolicy
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.controller import controller
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.reactive import ReactivePolicy, variant
from cnc_tending.tending.cycle import CycleEpisode, RecoveryHandler, run_cycle

HIGH = Proposal(A.REPLAN, "", {"mode": "reroute", "raise_m": 0.1})
UNSAFE = Proposal(A.REPLAN, "", {"mode": "reroute", "raise_m": 0.3})


def order(memory: list[RecoveryExperience]) -> list[str]:
    return [variant(p) for p in StructuredMemoryPolicy(memory).propose(context())]


REACTIVE = [variant(p) for p in ReactivePolicy().propose(context())]


def test_policy_reacts_to_kinds_of_memory() -> None:
    positive = [stored(HIGH, index=i) for i in range(3)]
    negative = [stored(REROUTE, verified=False, index=10 + i) for i in range(3)]
    conflicting = [stored(HIGH, verified=i % 2 == 0, index=20 + i)
                   for i in range(4)] + [
        stored(REROUTE, verified=i % 2 == 1, index=30 + i) for i in range(4)]
    incompatible = [stored(HIGH, shape="cylinder", index=40 + i) for i in range(3)]
    unsafe = [stored(UNSAFE, index=50 + i) for i in range(3)]
    assert order(positive)[0] == variant(HIGH)
    assert order(negative)[-2] == variant(REROUTE)       # demoted, before escalation
    assert order(negative)[-1] == "escalate()"
    for abstaining in ([], conflicting, incompatible, unsafe):
        assert order(abstaining) == REACTIVE


def run(handler: RecoveryHandler) -> tuple[CycleEpisode, object]:
    cell, injector, hooks = armed(FailureId.F08, Severity.HIGH)
    try:
        return run_cycle(cell, "billet", 0, stage_hooks=hooks, recovery=handler), cell
    finally:
        injector.finish()


def fixture_memory(real: RecoveryExperience) -> list[RecoveryExperience]:
    memories = []
    plan = [(HIGH, True)] * 3 + [(REROUTE, False)] * 3
    for i, (proposal, verified) in enumerate(plan):
        level = ActionLevel.VERIFIED if verified else ActionLevel.COMPLETED
        memories.append(replace(
            real, identity=ExperienceIdentity.create(f"fixture-{i}", 0, "fixture",
                                                     "cfg", real.before.time_s),
            action=represent(proposal),
            outcome=ActionOutcome(level, verified, "seat_workpiece" if verified else "",
                                  "fixture", 5.0)))
    return memories


def test_memory_changes_a_real_physical_decision_safely() -> None:
    recorder = EpisodeRecorder("ep-real", "reactive-v1", "cfg")
    reactive_episode, _ = run(RecordingController(ReactivePolicy(), recorder))
    first = next(e for e in recorder.experiences if e.after is not None)
    assert first.action.variant == variant(REROUTE)      # the reactive choice
    policy = StructuredMemoryPolicy(fixture_memory(first))
    handler = controller("structured-memory", memory=policy)
    assert handler is not None
    memory_episode, _ = run(handler)
    executed = [e for e in memory_episode.recovery_events if e["result"]]
    assert executed[0]["variant"] == variant(HIGH)       # memory's choice, executed
    trace = policy.decision_traces()[0]
    assert trace["confidence"] == "recommend" and trace["executed"] == variant(HIGH)
    assert trace["outcome"] in ("verified", "completed", "attempted")
    print("reactive:", reactive_episode.success, "memory:", memory_episode.success,
          trace["outcome"])
